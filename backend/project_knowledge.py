"""Select reviewed navigation context without turning observations into assertions."""
import re


def relevant_knowledge(entries, *, environment, role, module, feature):
    terms = set(re.findall(r"\w+", feature.casefold()))
    selected = []
    for entry in entries:
        if entry.get("state") != "confirmed" or entry.get("category") not in {"workflow", "application_structure"}:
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
