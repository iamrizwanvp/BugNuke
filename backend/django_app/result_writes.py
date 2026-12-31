"""Record results, linked observations and retest claims in one transaction."""

import secrets
from datetime import datetime, timedelta, timezone
from functools import partial

from django.db import connection

from backend.catalog import validate_case_references
from backend.errors import HTTPException
from backend.identity import digest, require_role
from backend.memory import observation
from backend.results import case_view, run_view, steps

from .catalog_queries import resolve_revision
from .identity_views import project_transaction
from .models import (
    AuditEvent,
    CaseRevision,
    DefectRevision,
    ManualResult,
    MemoryRevision,
    ProjectEnvironment,
    RetestPreview,
)

RESULT_ROLES = ("maintainer", "reviewer", "author")


def environment_revision(project_id, name):
    return (
        ProjectEnvironment.objects.filter(project_id=project_id, name=name)
        .order_by("-revision")
        .values_list("revision", flat=True)
        .first()
    )


def preview(project_id, run_id, data, principal):
    with project_transaction(principal, *RESULT_ROLES):
        run = ManualResult.objects.filter(project_id=project_id, id=run_id).first()
        if run is None:
            raise HTTPException(404, "Source run unavailable.")
        revisions = CaseRevision.objects.filter(project_id=project_id, case_id=run.case_id)
        previous = revisions.get(revision=run.revision)
        head = revisions.order_by("-revision").first()
        chosen = head if data.mode == "verify_fix" else previous
        if not chosen.definition["approved"]:
            raise HTTPException(409, "Approve the selected case revision before retesting.")
        validate_case_references(chosen.definition, partial(resolve_revision, project_id))
        if data.defect_id:
            defect = (
                DefectRevision.objects.filter(project_id=project_id, id=data.defect_id)
                .order_by("-revision")
                .values_list("definition", flat=True)
                .first()
            )
            if not defect or defect["source_run_id"] != str(run_id):
                raise HTTPException(422, "Choose a defect linked to this source run.")
        manifest = {
            "source_run_id": str(run_id),
            "mode": data.mode,
            "case_id": str(run.case_id),
            "revision": chosen.revision,
            "environment": data.environment,
            "build": data.build.strip(),
            "environment_revision": environment_revision(project_id, data.environment),
            "defect_id": str(data.defect_id) if data.defect_id else None,
            "case_head": head.revision,
        }
        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(minutes=10)
        RetestPreview.objects.create(
            token_hash=digest(token),
            project_id=project_id,
            user_id=principal["user_id"],
            manifest=manifest,
            expires_at=expires,
        )
    return {
        "token": token,
        "expires_at": expires,
        "manifest": manifest,
        "previous_case": case_view(previous),
        "selected_case": case_view(chosen),
    }


def consume(project_id, token, run_id, user_id, result=None):
    preview = (
        RetestPreview.objects.select_for_update()
        .filter(project_id=project_id, token_hash=digest(token), user_id=user_id)
        .first()
    )
    if preview is None:
        raise HTTPException(409, "Preview unavailable. Create a new preview.")
    if preview.committed_run and preview.committed_run != run_id:
        raise HTTPException(409, "This preview already created a result.")
    manifest = preview.manifest
    if result is not None and any(
        str(getattr(result, key)) != str(manifest[key])
        for key in ("case_id", "revision", "environment", "build")
    ):
        raise HTTPException(409, "The observation differs from its preview.")
    if preview.committed_run == run_id:
        return manifest
    if preview.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(409, "Preview expired. Review a new preview.")
    if manifest["mode"] == "verify_fix":
        head = (
            CaseRevision.objects.filter(project_id=project_id, case_id=manifest["case_id"])
            .order_by("-revision")
            .values_list("revision", flat=True)
            .first()
        )
        if head != manifest["case_head"]:
            raise HTTPException(409, "The case changed. Review a new preview.")
    if (
        environment_revision(project_id, manifest["environment"])
        != manifest["environment_revision"]
    ):
        raise HTTPException(409, "Environment settings changed. Review a new preview.")
    preview.committed_run = run_id
    preview.save(update_fields=["committed_run"])
    return manifest


def start(project_id, run_id, data, principal):
    with project_transaction(principal, *RESULT_ROLES):
        if ManualResult.objects.filter(project_id=project_id, id=data.run_id).exists():
            raise HTTPException(409, "This result is already recorded.")
        manifest = consume(project_id, data.preview_token, data.run_id, principal["user_id"])
        if manifest["source_run_id"] != str(run_id):
            raise HTTPException(409, "The preview belongs to another source run.")
    return {"run_id": data.run_id}


def record_run(project_id, run_id, result, principal):
    require_role(principal, *RESULT_ROLES)
    values = result.model_dump(exclude={"preview_token", "checks"})
    outcomes = [check.model_dump() for check in result.checks] if result.checks else None
    user_id = principal["user_id"]
    with project_transaction(principal, *RESULT_ROLES):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                ["run:" + str(project_id) + str(run_id)],
            )
        previous = ManualResult.objects.filter(project_id=project_id, id=run_id).first()
        if previous:
            if previous.checks != outcomes or any(
                getattr(previous, key) != value for key, value in values.items()
            ):
                raise HTTPException(409, "This run ID already has a different result.")
            if previous.context.get("mode"):
                if not RetestPreview.objects.filter(
                    project_id=project_id,
                    token_hash=digest(result.preview_token or ""),
                    committed_run=run_id,
                    user_id=user_id,
                ).exists():
                    raise HTTPException(409, "Replay the original retest preview.")
            elif result.preview_token:
                raise HTTPException(409, "This result was recorded without a retest preview.")

        source = (
            CaseRevision.objects.filter(
                project_id=project_id, case_id=result.case_id, revision=result.revision
            )
            .values_list("definition", flat=True)
            .first()
        )
        if previous:
            previous.definition = source
            return run_view(previous)
        if not source or not source["approved"]:
            raise HTTPException(409, "Select an approved case revision before recording a run.")
        if outcomes is not None:
            if len(outcomes) != len(steps(source)) or result.passed != all(
                check["passed"] for check in outcomes
            ):
                raise HTTPException(
                    422, "Record one outcome per pinned step and a matching overall result."
                )
        elif source.get("steps"):
            raise HTTPException(422, "Record an outcome for each pinned step.")

        context = (
            consume(project_id, result.preview_token, run_id, user_id, result)
            if result.preview_token
            else {"environment_revision": environment_revision(project_id, result.environment)}
        )
        from .memory_writes import pinned
        context["project_knowledge"] = pinned(project_id, source, result.environment)
        row = ManualResult.objects.create(
            project_id=project_id, id=run_id, checks=outcomes, context=context, **values
        )
        row.definition = source
        recorded = run_view(row)
        AuditEvent.objects.create(project_id=project_id, user_id=user_id, action="run.recorded")
        item_id, definition = observation(project_id, recorded)
        MemoryRevision.objects.create(
            project_id=project_id, id=item_id, revision=1, definition=definition
        )
        return recorded
