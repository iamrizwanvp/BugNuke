"""Reviewed net INR decisions for a single draft order submission."""

from typing import Literal
from uuid import UUID, uuid5

from pydantic import Field, field_validator

from .identity import Input


def money(paise):
    return f"₹{paise // 100:,}.{paise % 100:02}"


class OrderPolicy(Input):
    role: str = Field(min_length=1, max_length=100)
    threshold_paise: int = Field(strict=True, ge=1, le=999999999999)
    equality: Literal["Released", "Pending", "Unknown"]
    reserve_on_release: bool = Field(False, strict=True)
    no_posting: bool = Field(False, strict=True)

    @field_validator("role")
    @classmethod
    def check_role(cls, value):
        if not value.strip():
            raise ValueError("Specify the submitting role.")
        return " ".join(value.split())

    def clause(self):
        text = (
            f"{self.role} submits a draft INR order. Compare net before tax to "
            f"{money(self.threshold_paise)}. Below: Released. Above: Pending. "
            f"Equal: {self.equality}."
        )
        if self.reserve_on_release:
            text += (
                " Reserve the quantity only on release. On-hand stock stays unchanged."
            )
        if self.no_posting:
            text += " Submission creates no journal entry."
        return text

    def status(self, net):
        if net == self.threshold_paise:
            return self.equality
        return "Pending" if net > self.threshold_paise else "Released"


def scenarios(project_id, rule, peers, module):
    policy = OrderPolicy(**rule["order_policy"])
    limit = policy.threshold_paise
    delta = min(10000, limit)
    ref = {k: rule[k] for k in ("id", "revision")}
    source = f"Requirement {ref['id']} v{ref['revision']}"
    rows = []
    for label, net, tax in [
        ("Below threshold", limit - 1, 0),
        ("At threshold", limit, 0),
        ("Above threshold", limit + 1, 0),
        ("Tax crosses threshold", limit - delta, delta * 2),
    ]:
        status = policy.status(net)
        conflicts = []
        for other in peers:
            if (
                other["id"] == rule["id"]
                or other["workflow_ref"] != rule["workflow_ref"]
            ):
                continue
            candidate = OrderPolicy(**other["order_policy"])
            if candidate.role.casefold() != policy.role.casefold():
                continue
            if candidate.status(net) not in (status, "Unknown"):
                conflicts.append(
                    f"{other['title']} v{other['revision']} ({other['id']})"
                )
        question = ""
        if status == "Unknown":
            question = "At the exact threshold, is the order Released or Pending?"
        elif conflicts:
            question = "Which rule applies? Conflicts with " + ", ".join(conflicts)
        row = {
            "label": label,
            "net": money(net),
            "tax": money(tax),
            "question": question,
        }
        rows.append(row)
        if question:
            continue
        given = f"Draft INR order with net {money(net)} and tax {money(tax)}."
        expected = f"Order status is {status}."
        if policy.reserve_on_release:
            given += " Order 3 units with 10 on hand and none reserved."
            reserved = 3 if status == "Released" else 0
            expected += f" On hand: 10. Reserved: {reserved}."
        if policy.no_posting:
            expected += " No journal entry was created."
        action = "Submit once and reopen the same order."
        row["status"] = status
        row["case"] = {
            "id": str(uuid5(UUID(str(project_id)), source + "/" + label)),
            "title": f"{label} · {rule['title']}"[:160].rstrip(),
            "actor": policy.role,
            "engine": "Web UI",
            "given": given,
            "when": action,
            "then": expected,
            "source": source,
            "rule": policy.clause(),
            "steps": [{"actor": policy.role, "action": action, "expected": expected}],
            "question": "",
            "approved": False,
            "category": "Boundary",
            "business_module": module,
            "requirement_ref": ref,
            "workflow_ref": rule["workflow_ref"],
        }
    return rows
