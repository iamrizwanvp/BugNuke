"""Persist discovery evidence and verify navigation using authenticated runner observations."""
from uuid import uuid5, UUID
from django.utils import timezone
from backend import memory
from backend.errors import HTTPException
from backend.project_knowledge import replay_matches
from . import memory_writes
from .models import AuditEvent


def evidence(row):
    return [{**page, "path": path, "role": page.get("role", row.data["draft"]["role"])}
            for path, page in zip(row.data.get("paths", []), row.data["pages"])]


def completed(row):
    if row.state != "complete":
        return
    replay = row.data.get("replay_memory")
    if replay:
        memory_writes.lock(row.project_id, UUID(replay["id"]))
        current = memory_writes.head(row.project_id, replay["id"])
        if not current or current.revision != replay["revision"] or current.definition["state"] != "confirmed":
            row.data["verification_result"] = "stale"
            return
        matched = replay_matches(current.definition["evidence"]["pages"], evidence(row))
        verification = {"state": "replay_verified" if matched else "failed", "scope": "navigation",
            "session_id": str(row.id), "runner_id": str(row.runner_id),
            "verified_revision": current.revision, "recorded_at": timezone.now().isoformat(),
            "pages": evidence(row)}
        memory_writes.insert(row.project_id, current.id, current.revision + 1,
            {**current.definition, "verification": verification,
             "state": "confirmed" if matched else "outdated",
             **({} if matched else {"reason": "Navigation replay differed from reviewed evidence."})})
        row.data["verification_result"] = verification["state"]
        AuditEvent.objects.create(project_id=row.project_id, user_id=row.user_id, action="memory.replay_completed")
        return
    pages = evidence(row)
    if not pages:
        return
    identifier = uuid5(memory.namespace, "discovery:" + str(row.project_id) + ":" + str(row.id))
    memory_writes.lock(row.project_id, identifier)
    if memory_writes.head(row.project_id, identifier):
        return
    draft = row.data["draft"]
    memory_writes.insert(row.project_id, identifier, 1, {
        "title": draft["feature"], "category": "workflow", "state": "proposed",
        "content": "Observed navigation only. Review the route and confirm business expectations separately.",
        "module": draft.get("business_module") or "", "environment": draft["environment"],
        "role": "" if row.data.get("multi_role") else draft["role"], "tenant": draft.get("tenant", ""),
        "steps": ["Open " + (p["path"] or "observed page") + " as " + p["role"] for p in pages],
        "source": {"kind": "exploration", "id": str(row.id), "revision": 1},
        "verification": {"state": "unverified"},
        "evidence": {"pages": pages, "runner_id": str(row.runner_id), "recorded_at": timezone.now().isoformat(),
            "environment_revision": draft["environment_revision"], "origin": row.data["application_origin"],
            "draft": draft},
    })
    row.data["memory_proposal_id"] = str(identifier)
    AuditEvent.objects.create(project_id=row.project_id, user_id=row.user_id, action="memory.discovered")


def prepare_replay(project, ref, draft):
    current = memory_writes.head(project, ref.id)
    if not current or current.revision != ref.revision or current.definition["state"] != "confirmed":
        raise HTTPException(409, "Select current confirmed workflow memory.")
    item = current.definition
    if not item.get("evidence", {}).get("pages") or item.get("category") != "workflow":
        raise HTTPException(409, "Replay requires recorded exploration evidence.")
    if any(item.get(k, "") != getattr(draft, k) for k in ("environment", "tenant")):
        raise HTTPException(409, "Replay scope must match the recorded environment and tenant.")
    if item.get("role") and item["role"] != draft.role:
        raise HTTPException(409, "Replay role must match the reviewed workflow.")
    roles = list(dict.fromkeys(p["role"] for p in item["evidence"]["pages"]))
    if roles != [draft.role, *draft.additional_roles]:
        raise HTTPException(409, "Replay the recorded roles in their original order.")
    if item["evidence"]["environment_revision"] != draft.environment_revision:
        raise HTTPException(409, "Environment changed. Discover and review a successor workflow.")
    return item["evidence"]["pages"]


def replay(project_id, item_id, data, principal):
    from .identity_views import project_transaction
    from . import exploration
    from backend.ai_generation import DraftRequest
    with project_transaction(principal, "maintainer"):
        current = memory_writes.head(project_id, item_id)
        if not current or current.revision != data.revision:
            raise HTTPException(409, "Reload the memory revision.")
        item = current.definition
        recorded = item.get("evidence", {}).get("draft")
        if not recorded:
            raise HTTPException(409, "This workflow has no recorded navigation evidence.")
        roles = list(dict.fromkeys(p["role"] for p in item["evidence"]["pages"]))
        draft = DraftRequest(creation_method="explore", engine="Web UI", instructions="Replay reviewed navigation", additional_roles=roles[1:],
            **{k:v for k,v in recorded.items() if k != "digest"})
        request = exploration.Start(draft=draft, runner_id=data.runner_id, account_id=data.account_id, additional_accounts=data.additional_accounts,
            replay_memory={"id": item_id, "revision": data.revision}, live_preview=True)
        return exploration.start(project_id, principal, request)
