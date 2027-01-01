"""Regression cases for incomplete and misleading browser proposals."""

import unittest

from backend.ai_generation import DraftRequest
from backend.browser_drafts import Answer, prepare, resolve


def action(task, target, label, *checks, actor="Seller", value=""):
    return dict(actor=actor, task=task, target=target, label=label, checks=list(checks), value=value)


def propose(text, pages, steps, roles=(), rule=""):
    brief = DraftRequest(role="Seller", environment="QA", environment_revision=1,
                         feature="Sales", engine="Web UI", instructions=text,
                         creation_method="explore", additional_roles=list(roles))
    rules = [{"source": "Requirement 1", "rule": rule}] if rule else []
    cases = [dict(title="Sales workflow", scenario="Sales", priority="High", category="Sales", steps=steps)]
    plan = prepare(brief, rules, pages, cases)
    return brief, rules, plan


class BrowserEvidenceTests(unittest.TestCase):
    def test_combined_citation_cannot_hide_a_missing_close(self):
        pages = [dict(controls=["Closed invoice", "Download invoice", "Print invoice"],
                      buttons=["Download invoice", "Print invoice"])]
        brief, rules, plan = propose("Close invoice, download and print invoice.", pages, [
            action("Download invoice", 2, "Download invoice", 1, 2)])
        self.assertEqual([g["checks"] for g in plan["gaps"]], [[1]])
        answer = Answer(index=0, actor="Seller", decision="manual", detail="Check the closing procedure.")
        cases, coverage = resolve(plan, [answer], brief, rules)
        self.assertEqual([s["checks"] for s in coverage["steps"]], [[1], [2], [3]])
        self.assertEqual([s["status"] for s in coverage["steps"]], ["manual", "observed", "observed"])
        self.assertIn("Print invoice", cases[0]["steps"][2]["action"])
        self.assertTrue(cases[0]["question"])

    def test_wrong_actor_object_or_unrelated_heading_is_not_evidence(self):
        for text, task, label, owner in [
            ("Create sale", "Create sale", "Create sale", "Accountant"),
            ("Create sale", "Create sale", "Create customer", "Seller"),
            ("Inspect orders", "Inspect orders", "Customers", "Seller"),
            ("Do not create sale", "Create sale", "Create sale", "Seller"),
        ]:
            with self.subTest(task=task, label=label, owner=owner):
                _, _, plan = propose(text, [dict(role=owner, controls=[label], buttons=[label])],
                                     [action(task, 1, label, 1)])
                self.assertTrue(plan["gaps"])
                self.assertFalse(any(s.get("action") for s in plan["cases"][0]["steps"]))

    def test_amount_requires_a_matching_input_before_creation(self):
        page = dict(controls=["Sales", "Service amount", "Create sale"],
                    buttons=["Create sale"], fields=["Service amount"])
        create = lambda: action("Create sale", 3, "Create sale", 1)
        text = "Create service sale for 100."
        _, _, plan = propose(text, [page], [create()])
        self.assertIn("100", plan["gaps"][0]["goal"])
        self.assertIn("gap", plan["cases"][0]["steps"][0])
        _, _, plan = propose(text, [page], [
            action("Enter amount", 2, "Service amount", 1, value="100"), create()])
        self.assertFalse(plan["gaps"])
        self.assertIn("100", plan["cases"][0]["steps"][0]["action"])
        _, _, plan = propose(text, [page], [
            action("Enter amount", 2, "Service amount", 1, value="10"), create()])
        self.assertTrue(plan["gaps"])

    def test_permissions_stay_unverified_for_each_role(self):
        actors = ["Seller", "Accountant", "Admin"]
        pages = [dict(controls=["Orders"], role=r) for r in actors]
        steps = [action("Inspect orders", i, "Orders", i, actor=r) for i, r in enumerate(actors, 1)]
        brief, rules, plan = propose("Each role inspects orders.", pages, steps, actors[1:],
                                     "Each role can access only its own workspace.")
        self.assertEqual([g["actor"] for g in plan["gaps"]], actors)
        answers = [Answer(index=i, actor=r, decision="manual", detail="Check access manually.")
                   for i, r in enumerate(actors)]
        cases, coverage = resolve(plan, answers, brief, rules)
        self.assertEqual([c["actor"] for c in cases if c["category"] == "Permissions"], actors)
        self.assertTrue(all(c["question"] and not c["approved"] and not c["then"] for c in cases))
        self.assertEqual([s["checks"] for s in coverage["steps"]], [[i] for i in range(1, 7)])

    def test_workspace_heading_cannot_replace_route_or_authorize_access(self):
        pages = [
            dict(controls=["Seller workspace"], followed="Sales"),
            dict(controls=["Sales", "Service amount", "Create sale"], buttons=["Create sale"],
                 followed="Invoices"),
            dict(controls=["Invoices", "Closed invoice", "Print invoice"], buttons=["Print invoice"]),
        ]
        _, _, plan = propose("Explore Sales and Invoices pages.", pages, [
            action("Navigate to Sales workspace", 1, "Seller workspace", 1, 2, 6),
            action("Navigate to Sales page", 2, "Sales", 1),
            action("Enter service amount 100", 4, "Service amount", 3),
            action("Create sale", 5, "Create sale", 3),
            action("Close invoice", 8, "Closed invoice", 4),
        ], rule="Seller creates a service sale for 100, closes the invoice and prints the invoice. Check access.")
        steps = plan["cases"][0]["steps"]
        self.assertEqual([s["checks"] for s in steps], [[1], [3], [3], [2], [4], [5]])
        self.assertIn("Open “Sales”", steps[0]["action"])
        self.assertIn("Open “Invoices”", steps[3]["action"])
        self.assertEqual([g["checks"] for g in plan["gaps"]], [[3], [4], [6]])

    def test_brief_and_rule_do_not_create_two_sales(self):
        pages = [dict(controls=["Create sale"], buttons=["Create sale"])]
        _, _, plan = propose("Create sale.", pages, [action("Create sale", 1, "Create sale", 1)],
                             rule="Seller creates a sale.")
        self.assertEqual([s["checks"] for s in plan["cases"][0]["steps"]], [[1, 2]])
