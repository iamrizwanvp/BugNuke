"""Resolve active project rules again at save, including concurrent approvals."""

from django.db import connection

from backend.catalog import view
from backend.errors import HTTPException
from backend.order_rules import scenarios

from .identity_views import endpoint, project_transaction
from .models import CatalogRevision


def lock_rules(project_id):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            ["order-rules:" + str(project_id)],
        )


def current(project_id, ref, kind):
    row = (
        CatalogRevision.objects.filter(project_id=project_id, id=ref["id"], kind=kind)
        .order_by("-revision")
        .first()
    )
    if (
        not row
        or str(row.revision) != str(ref["revision"])
        or not row.definition["approved"]
    ):
        raise HTTPException(409, f"Select the current approved {kind} revision.")
    return view(row)


def decisions(project_id, ref):
    rule = current(project_id, ref, "requirement")
    if not rule.get("order_policy"):
        raise HTTPException(422, "Choose an approved order decision table.")
    workflow = current(project_id, rule["workflow_ref"], "workflow")
    module = current(project_id, workflow["module_ref"], "module")
    heads = (
        CatalogRevision.objects.filter(project_id=project_id, kind="requirement")
        .order_by("id", "-revision")
        .distinct("id")
    )
    peers = [
        view(r)
        for r in heads
        if r.definition["approved"] and r.definition.get("order_policy")
    ]
    return scenarios(project_id, rule, peers, module["title"].strip())


@endpoint(["GET"], project=True)
def preview(request, response, user, principal, data, project_id, item_id):
    with project_transaction(principal):
        return decisions(
            project_id, {"id": item_id, "revision": request.query.get("revision")}
        )


def check_decision(project_id, case_id, definition, previous):
    refs = [
        case["requirement_ref"]
        for case in (previous, definition)
        if case and case.get("requirement_ref")
    ]
    for ref in refs:
        if not CatalogRevision.objects.filter(
            project_id=project_id,
            id=ref["id"],
            revision=ref["revision"],
            definition__has_key="order_policy",
        ).exists():
            continue
        lock_rules(project_id)
        for row in decisions(project_id, ref):
            case = row.get("case")
            if case and case["id"] == str(case_id):
                expected = {
                    k: v for k, v in case.items() if k not in ("id", "approved")
                }
                if all(definition.get(k) == v for k, v in expected.items()) and not (
                    definition.keys() - case.keys()
                ):
                    return
        raise HTTPException(
            409,
            "The rule changed or the case differs from the table. Review the order decisions again.",
        )
