import unittest
from backend.project_knowledge import relevant_knowledge


class KnowledgeTests(unittest.TestCase):
    def test_scope_and_review_state(self):
        base = dict(id="one", title="Create invoice", content="Sales invoice flow", category="workflow",
                    state="confirmed", module="Sales", environment="QA", role="Salesperson", revision=2)
        rows = [base, {**base, "id":"two", "state":"proposed"},
                {**base, "id":"three", "state":"superseded"},
                {**base, "id":"four", "environment":"Staging"},
                {**base, "id":"five", "role":"Accountant"},
                {**base, "id":"six", "module":"Purchasing"},
                {**base, "id":"seven", "category":"business_rule"}]
        result = relevant_knowledge(rows, environment="QA", role="Salesperson", module="Sales", feature="Invoice")
        self.assertEqual(result, [base])
        self.assertEqual(result[0]["revision"], 2)

    def test_unrelated_context_excluded(self):
        row = dict(id="one", title="Payroll", content="Pay staff", category="workflow", state="confirmed")
        self.assertEqual(relevant_knowledge([row], environment="QA", role="User", module="", feature="Invoice"), [])


if __name__ == "__main__":
    unittest.main()
