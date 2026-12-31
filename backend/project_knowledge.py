"""Select reviewed navigation context without turning observations into assertions."""
import re


def relevant_knowledge(entries, *, environment, role, module, feature, tenant=""):
    terms = set(re.findall(r"\w+", feature.casefold()))
    selected = []
    for entry in entries:
        if entry.get("state") != "confirmed" or entry.get("category") not in {"workflow", "application_structure"}:
            continue
        if entry.get("tenant", "") != tenant:
            continue
        if entry.get("environment") and entry["environment"] != environment:
            continue
        if entry.get("role") and entry["role"].casefold() != role.casefold():
            continue
        if entry.get("module") and module and entry["module"].casefold() != module.casefold():
            continue
        words = set(re.findall(r"\w+", (entry["title"] + " " + entry["content"] + " " + entry.get("module", "")).casefold()))
        score = len(terms & words)
        if not score and not (module and entry.get("module", "").casefold() == module.casefold()):
            continue
        selected.append((score, entry))
    return [entry for _, entry in sorted(selected, key=lambda row: (-row[0], row[1]["id"]))]


def pin_knowledge(refs, resolve, *, tenant="", environment=None, role=None, module=None):
    """Resolve exact revisions and reject stale dependencies before a new run."""
    from backend.errors import HTTPException
    selected = []
    for ref in refs:
        row = resolve(ref["id"])
        if not row or row["revision"] != ref["revision"] or row.get("state") != "confirmed":
            raise HTTPException(409, "Project memory changed. Review the affected case and its memory references.")
        if row.get("tenant", "") != tenant:
            raise HTTPException(409, "Memory belongs to a different tenant scope.")
        for name, value in (("environment", environment), ("role", role), ("module", module)):
            if value is not None and row.get(name) and row[name].casefold() != value.casefold():
                raise HTTPException(409, "Memory scope does not match this case or execution.")
        selected.append(row)
    return selected


def replay_matches(expected, actual):
    """Navigation evidence only. Never infer business correctness from replay."""
    if not expected or len(expected) != len(actual):
        return False
    for before, after in zip(expected, actual):
        if not before.get("path") or before["path"] != after.get("path") or before.get("role", "") != after.get("role", ""):
            return False
        if not set(before.get("controls", [])).issubset(after.get("controls", [])):
            return False
        if before.get("followed") != after.get("followed"):
            return False
    return True
