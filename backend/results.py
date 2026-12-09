"""Render old and new manual results using the immutable case revision."""

results_query = """SELECT m.*, c.definition FROM manual_result m
                 JOIN case_revision c USING(project_id,case_id,revision)"""


def case_view(row):
    return {**row.definition, "id": str(row.case_id), "revision": row.revision}


def steps(definition):
    return definition.get("steps") or [
        {
            "actor": definition["actor"],
            "action": definition["when"],
            "expected": definition["then"],
        }
    ]


def run_view(row):
    case = case_view(row)
    outcomes = row.checks or [{"observed": row.observed, "passed": row.passed}]
    checks = [
        {
            "name": step["action"],
            "expected": step["expected"],
            "actual": result["observed"],
            "passed": result["passed"],
        }
        for step, result in zip(steps(case), outcomes)
    ]
    return {
        "id": "MAN-" + str(row.id),
        "name": case["title"],
        "engine": case["engine"],
        "environment": row.environment,
        "build": row.build,
        "time": row.recorded_at.isoformat(),
        "businessCase": case,
        "checks": checks,
        "context": row.context,
    }
