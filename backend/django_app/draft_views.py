"""Generate unsaved test suggestions within the project's BUGNUKE policy."""

import json
import re
from datetime import timedelta
from uuid import UUID, uuid4

from cryptography.fernet import InvalidToken
from django.db import connection
from django.db.models import Sum
from django.utils import timezone

from backend import ai_generation as drafting, browser_drafts
from backend.ai_contracts import AgentPolicy, AIRequest, ModelConfig
from backend.ai_orchestrator import AIOrchestrator, AIUnavailable
from backend.catalog import Reference
from backend.errors import HTTPException
from backend.provider_adapters import HTTPProviderAdapter
from backend.secrets import cipher

from . import authoring_history
from .catalog_queries import resolve_revision
from .identity_views import endpoint, project_transaction
from .models import (
    AIAgentPolicy,
    AIProviderConfig,
    AIUsageEvent,
    BrowserExploration,
    CaseRevision,
    CatalogRevision,
    MemoryRevision,
    ProjectEnvironment,
)


def feature_terms(text):
    return set(re.findall(r"[^\W_]+", text.casefold())) - {
        "a", "the", "to", "of", "and", "for", "in", "on", "with", "test", "workflow"
    }


def project_knowledge(project_id, data):
    from backend.project_knowledge import relevant_knowledge
    from backend.memory import view
    heads = MemoryRevision.objects.filter(project_id=project_id).order_by("id", "-revision").distinct("id")
    return relevant_knowledge([view(row) for row in heads], environment=data.environment,
        role=data.role, module=data.business_module or "", feature=data.feature, tenant=data.tenant)


def reviewed_rules(project_id, data):
    rules = []
    if data.requirement:
        requirement = resolve_revision(
            project_id, data.requirement, "requirement", True
        )
        if requirement.get("order_policy"):
            raise HTTPException(422, "Use Order decisions for this structured requirement.")
        rules.append(
            {
                "rule": requirement["content"],
                "source": f"Requirement {requirement['id']} v{requirement['revision']}",
                "requirement_ref": data.requirement.model_dump(mode="json"),
            }
        )
    heads = (
        MemoryRevision.objects.filter(project_id=project_id)
        .order_by("id", "-revision")
        .distinct("id")
        .values("id", "revision", "definition")
    )
    # Filter after selecting heads, so a superseded confirmation cannot resurface.
    terms = feature_terms(data.feature)
    confirmed = [
        row
        for row in heads
        if row["definition"].get("state") == "confirmed"
        and row["definition"].get("category") == "business_rule"
        and row["definition"].get("tenant", "") == data.tenant
        and (not row["definition"].get("environment") or row["definition"]["environment"] == data.environment)
        and (not row["definition"].get("role") or row["definition"]["role"].casefold() == data.role.casefold())
        and (not row["definition"].get("module") or not data.business_module or
             row["definition"]["module"].casefold() == data.business_module.casefold())
        and (
            not data.requirement
            or all(
                row["definition"]["source"][k] == v
                for k, v in rules[0]["requirement_ref"].items()
            )
        )
    ]

    def score(row):
        item = row["definition"]
        return len(terms & feature_terms(item["title"] + " " + item["content"]))

    # Memory linked to a structured decision must use the same calculation path.
    structured = {str(i) for i in CatalogRevision.objects.filter(
        project_id=project_id, kind="requirement", definition__has_key="order_policy"
    ).values_list("id", flat=True)} if confirmed else set()
    confirmed = [r for r in confirmed if r["definition"]["source"]["id"] not in structured]
    for row in sorted(confirmed, key=score, reverse=True)[:5]:
        if not score(row):
            break
        item = row["definition"]
        rules.append(
            {
                "rule": item["content"],
                "source": f"Project memory {row['id']} v{row['revision']}",
                "memory_ref": {"id": str(row["id"]), "revision": row["revision"]},
                "requirement_ref": {k: item["source"][k] for k in ("id", "revision")},
            }
        )
    return rules


def configured_models(project_id, policy, max_output):
    configs, adapters = [], {}
    for identifier in [policy.provider_config_id, *policy.fallback_config_ids]:
        try:
            config_id = UUID(str(identifier))
            row = (
                AIProviderConfig.objects.filter(project_id=project_id, id=config_id)
                .order_by("-revision")
                .first()
            )
            if not row or (not row.credential and row.provider != "ollama"):
                continue
            url = drafting.completion_url(
                row.provider,
                row.model,
                row.definition.get("endpoint"),
                policy.data_sharing == "local_only",
            )
            config = ModelConfig(
                adapter_id=str(config_id),
                provider=row.provider,
                model=row.model,
                max_output_tokens=max_output,
                capabilities=row.definition.get("capabilities") or ["text_generation"],
            )
            key = (
                cipher().decrypt(bytes(row.credential)).decode()
                if row.credential
                else ""
            )
        except (InvalidToken, ValueError):
            continue
        # Use the full configuration as key, including separate credentials for identical models.
        configs.append(config)
        adapters[config.adapter_id] = HTTPProviderAdapter(
            config, url, key, drafting.send_json
        )
    if not configs:
        raise HTTPException(
            409,
            "Check the BUGNUKE agent policy, credentials and approved provider endpoint in Settings.",
        )
    return AgentPolicy(
        name="bugnuke",
        primary=configs[0],
        fallbacks=tuple(configs[1:]),
        monthly_budget_units=policy.monthly_budget_units,
    ), adapters


def complete(project_id, policy, prompt, count):
    max_output = 512 + count * 650
    agent, adapters = configured_models(project_id, policy, max_output)
    request = AIRequest(
        task_id="case-drafts",
        prompt=prompt,
        estimated_input_units=len(prompt.encode()) + 64,
        estimated_output_units=max_output,
    )

    def used(_):
        start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        totals = AIUsageEvent.objects.filter(
            project_id=project_id, agent="bugnuke", created_at__gte=start
        ).aggregate(
            inputs=Sum("input_units", default=0), outputs=Sum("output_units", default=0)
        )
        return totals["inputs"] + totals["outputs"]

    def record(_, result):
        AIUsageEvent.objects.create(
            project_id=project_id,
            id=uuid4(),
            agent="bugnuke",
            provider=result.provider.value,
            model=result.model,
            input_units=result.input_units,
            output_units=result.output_units,
        )

    orchestrator = AIOrchestrator(
        {},
        persisted_units=used,
        usage_recorder=record,
        resolve_adapter=lambda config: adapters[config.adapter_id],
    )
    try:
        return orchestrator.complete(agent, request)
    except AIUnavailable as exc:
        if "budget" in str(exc):
            raise HTTPException(
                409,
                "Monthly AI budget insufficient. Request fewer cases or review the BUGNUKE budget.",
            ) from None
        raise HTTPException(502, str(exc)) from None


def lock_generation(project_id):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0))",
            [f"ai:bugnuke:{project_id}"],
        )
        if not cursor.fetchone()[0]:
            raise HTTPException(
                409,
                "Another generation is running for this project. Try again shortly.",
            )


def import_labels(project, case):
    """Keep the repository grouping, without transferring its approvals or links."""
    def linked(kind, ref):
        return resolve_revision(project, Reference(**ref), kind) if ref else {}

    module = case.get("business_module")
    if not module:
        rule = linked("requirement", case.get("requirement_ref"))
        workflow = linked("workflow", case.get("workflow_ref") or rule.get("workflow_ref"))
        ref = case.get("module_ref") or rule.get("module_ref") or workflow.get("module_ref")
        module = linked("module", ref).get("title")
    columns = {col["name"].strip().lower(): col["value"].strip()[:160]
               for col in (case.get("custom_columns") or [])}
    labels = {
        "business_module": module or columns.get("module") or columns.get("feature"),
        "category": case.get("category") or columns.get("category"),
    }
    return {key: value for key, value in labels.items() if value}


def repository_cases(project, data):
    """Resolve the exact revisions at both preview and generation. Never copy approvals or fixtures."""
    refs = data.case_refs or []
    if not refs:
        return []
    rows = CaseRevision.objects.filter(
        project_id=project, case_id__in=[ref.id for ref in refs]
    ).order_by("case_id", "-revision").distinct("case_id")
    current = {row.case_id: row for row in rows}
    items = []
    for number, ref in enumerate(refs, 1):
        row = current.get(ref.id)
        if not row or row.revision != ref.revision:
            raise HTTPException(409, "A selected case changed or is unavailable. Refresh and select it again.")
        case = row.definition
        items.append({
            "number": number,
            **{k: case[k] for k in ("title", "actor", "engine", "given", "when")},
            **import_labels(project, case),
            "actions": [step["action"] for step in (case.get("steps") or [])],
        })
    return items


@endpoint(["POST"], drafting.DraftRequest, project=True)
def draft_context(request, response, user, principal, data, project_id):
    """Preview server-owned sources without contacting the model or spending units."""
    with project_transaction(principal, "author", "reviewer", "maintainer") as scoped:
        context = {"rules": reviewed_rules(scoped, data), "knowledge": project_knowledge(scoped, data)}
        if data.case_refs:
            context["imports"] = repository_cases(scoped, data)
        return context


def apply_review(review, rules, pages):
    if review is None:
        return rules, pages
    sources = {rule["source"]: rule for rule in rules}
    if (
        len(set(review.sources)) != len(review.sources)
        or not set(review.sources).issubset(sources)
        or sorted(set(review.pages)) != review.pages
        or any(i >= len(pages) for i in review.pages)
    ):
        raise HTTPException(409, "Sources changed. Go back and review the scope again.")
    chosen = []
    for i in review.pages:
        page = pages[i].copy()
        if i + 1 not in review.pages:
            page.pop("followed", None)
        chosen.append(page)
    return [sources[source] for source in review.sources], chosen


def generate_coverage(scoped, policy, data, profile, rules, pages, imports):
    results, cases = [], []
    plan = []

    def structured(prompt, count, parse, correction):
        # Only retry invalid structured output. Provider, access and policy failures
        # propagate immediately. Both calls are charged and included in the preview.
        results.append(complete(scoped, policy, prompt, count))
        try:
            return parse(results[-1].text)
        except HTTPException as exc:
            if not data.exploration_id or exc.status_code != 502:
                raise
        retry = prompt.replace("\n", " " + correction + "\n", 1)
        results.append(complete(scoped, policy, retry, count))
        return parse(results[-1].text)

    if not imports and not data.count:
        prompt = drafting.make_prompt(data, profile, rules, pages, planning=True)
        plan = structured(prompt, 5, drafting.plan_titles,
                          "The previous format failed validation. Return only a scenarios array of short strings inside a JSON object. Keep each under 100 characters.")
    # Keep each response small enough for the provider. Process every group.
    total = len(imports or plan) or data.count
    for offset in range(0, total, 4):
        size = min(4, total - offset)
        group = plan[offset:offset + size]
        originals = [{**item, "number": i} for i, item in
                     enumerate((imports or [])[offset:offset + size], 1)]
        part = data.model_copy(update={"count": size, "case_refs": (data.case_refs or [])[offset:offset + size]})
        prompt = drafting.make_prompt(part, profile, rules, pages, originals, scenarios=group)
        def parse_batch(text):
            batch = drafting.parse_drafts(text, part, rules, originals)
            if group and len(batch) != size:
                raise HTTPException(502, "The provider skipped planned cases. Retry generation.")
            return batch

        batch = structured(prompt, size * 2 if data.exploration_id else size, parse_batch,
                           "The previous response failed validation. Follow the exact JSON shape. Use only selected actors, short titles, integer ids and one case per planned title.")
        cases.extend(batch)
    if data.additional_roles and not data.session_id and not data.exploration_id:
        roles = [data.role, *data.additional_roles]

        def covers_handoffs(case):
            actors = iter(step["actor"] for step in case["steps"])
            return all(role in actors for role in roles)

        if not any(covers_handoffs(case) for case in cases):
            raise HTTPException(502, "No draft covered all selected roles in order. Clarify the handoffs and retry.")
    return cases, results


def review_payload(row, checkpoint):
    return {
        "coverage_review": checkpoint["plan"],
        "brief": checkpoint["brief"],
        "expires_at": row.expires_at.isoformat(),
    }


@endpoint(["GET"], project=True)
def pending(request, response, user, principal, data, project_id):
    with project_transaction(principal, "maintainer") as project:
        rows = BrowserExploration.objects.filter(
            project_id=project, user_id=principal["user_id"], state="complete",
            expires_at__gt=timezone.now(), data__resume=True,
        ).order_by("-expires_at")
        return [review_payload(row, json.loads(cipher().decrypt(row.data["checkpoint"].encode())))
                for row in rows]


def browser_review(row, data, rules, pages, knowledge, generate):
    # Bind answers to these exact inputs. Old answers cannot approve a new plan.
    brief = data.model_dump(mode="json", exclude_none=True, exclude={"review": {"resolution"}})
    if not data.review:
        brief["review"] = drafting.ScopeReview(
            sources=[r["source"] for r in rules], pages=list(range(len(pages)))
        ).model_dump(exclude_none=True)
    snapshot = {"brief": brief, "rules": rules,
                "memory": [[str(m["id"]), m["revision"]] for m in knowledge]}
    resolution = data.review.resolution if data.review else None
    if row.data.get("checkpoint"):
        saved = json.loads(cipher().decrypt(row.data["checkpoint"].encode()))
        if any(saved[k] != v for k, v in snapshot.items()):
            raise HTTPException(409, "Scope or project memory changed. Review a new exploration.")
        if not resolution:
            return review_payload(row, saved)
        if resolution.plan_id != saved["plan"]["plan_id"]:
            raise HTTPException(409, "These questions belong to a different exploration.")
        plan, usage = saved["plan"], saved["usage"]
    else:
        if resolution:
            raise HTTPException(409, "There are no pending questions for this exploration.")
        proposals, usage = generate()
        # A maintainer may have revoked the runner or cancelled during provider I/O.
        from .exploration import check_draft_access
        check_draft_access(row)
        plan = browser_drafts.prepare(data, rules, pages, proposals)
        if plan["gaps"]:
            saved = {**snapshot, "plan": plan, "usage": usage}
            row.data["checkpoint"] = cipher().encrypt(json.dumps(saved).encode()).decode()
            row.data["resume"] = data.keep_session
            row.data.pop("frame", None)
            row.expires_at = timezone.now() + timedelta(minutes=30)
            updated = BrowserExploration.objects.filter(id=row.id, state="complete").update(
                data=row.data, expires_at=row.expires_at)
            if not updated:
                raise HTTPException(409, "This exploration was cancelled.")
            return review_payload(row, saved)
    cases, coverage = browser_drafts.resolve(plan, resolution.answers if resolution else [], data, rules)
    return {"cases": cases, "coverage": coverage, **usage}


@endpoint(["POST"], drafting.DraftRequest, project=True)
def generate(request, response, user, principal, data, project_id):
    with project_transaction(principal, "author", "reviewer", "maintainer") as scoped:
        target = (
            ProjectEnvironment.objects.filter(project_id=scoped, name=data.environment)
            .order_by("-revision")
            .first()
        )
        if not target or target.revision != data.environment_revision:
            raise HTTPException(
                409, "Reload the project and check this environment in Settings."
            )
        policy = (
            AIAgentPolicy.objects.filter(project_id=scoped, agent="bugnuke")
            .order_by("-revision")
            .first()
        )
        if not policy:
            raise HTTPException(
                409,
                "Select a primary provider and save a BUGNUKE agent policy in Settings.",
            )
        lock_generation(scoped)
        imports = repository_cases(scoped, data)
        pages = []
        navigation_units = 0
        row = None
        if data.exploration_id:
            from .exploration import consume, for_drafting

            row = for_drafting(scoped, principal, data, policy)
            pages = row.data["pages"]
            navigation_units = row.data.get("navigation_units", 0)
        rules, pages = apply_review(data.review, reviewed_rules(scoped, data), pages)
        if row and not pages:
            raise HTTPException(422, "Select at least one observed page.")
        session = authoring_history.prepare(scoped, principal, data, rules, policy)
        browser_followup = bool(session and session[1]["batches"] and "coverage" in session[1]["batches"][0])
        try:
            profile = {**target.profile, "project_knowledge": project_knowledge(scoped, data)}
            def run():
                cases, results = generate_coverage(scoped, policy, data, profile, rules, pages, imports)
                return cases, {
                    "provider": results[-1].provider.value, "model": results[-1].model,
                    "input_units": sum(r.input_units for r in results),
                    "output_units": sum(r.output_units for r in results),
                }

            if row:
                preview = browser_review(row, data, rules, pages, profile["project_knowledge"], run)
                if "coverage_review" in preview:
                    return preview
            else:
                cases, usage = run()
                preview = {"cases": cases, **usage}
                if browser_followup or data.creation_method == "explore" or (
                    data.creation_method == "objective" and data.review and data.review.previous_titles
                ):
                    for case in cases:
                        check = "Which steps and controls have you confirmed in the application?"
                        question = f'{check} {case["question"]}'.strip()
                        case["question"] = question if len(question) <= 600 else check
                        case["custom_columns"].append({"name": "Evidence", "value": "Text only"})
            for case in preview["cases"]:
                case["tenant"] = data.tenant
                case["memory_refs"] = [{"id": m["id"], "revision": m["revision"]} for m in profile["project_knowledge"]]
                case["memory_refs"].extend(r["memory_ref"] for r in rules if r.get("memory_ref") and r["source"] == case.get("source"))
        except HTTPException as exc:
            # Commit usage even if the provider returned invalid drafts.
            failure = exc
        else:
            if row:
                consume(row)
            preview.update({
                "policy_revision": policy.revision,
                "rule_count": len(rules),
                "knowledge": profile["project_knowledge"],
                "observations": pages,
                "navigation_units": navigation_units,
            })
            if session:
                preview["session"] = authoring_history.append(session, preview, data.review)
            return preview
    raise failure
