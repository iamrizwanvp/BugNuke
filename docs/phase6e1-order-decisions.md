# Phase 6E.1 · Order approvals

Use a server workspace. The browser-only demo has no project catalog.

1. In **Project catalog**, create and approve a module, then a workflow linked to it. Existing approved entries also work.
2. Create a **requirement**, choose **Use an order approval decision table** and link the workflow. Supply a title, submitting role, net INR threshold and policy source with revision. The table replaces the free-text rule. One table applies to one project, workflow revision and role. Use this pilot only for draft orders released below the threshold and held as Pending above it.
3. Set the outcome at equality. Leave it unresolved if the source is silent. Select the reservation and journal effects only when explicitly supported by that source. A reviewer or maintainer must approve the exact rule revision.
4. Open **Test repository → Order decisions**. Choose the requirement and **Review boundaries**. The server calculates results in integer paise without sending data to a model. It considers current approved tables for the same role and workflow revision. It does not interpret prose, infer exceptions or select the newest of conflicting rules.
5. Resolve a blocked row in the catalog. Check the competing sources with the owner and approve a corrected requirement revision. Unaffected rows remain available. A superseded workflow or module requires an updated link.
6. **Save drafts** adds missing rows with stable project, requirement revision and scenario identities. The repository keeps older cases. The server checks the rule again before saving or approving. Use **Edit draft** to review the locked expectations and approve the case. Change the source table to change an expectation.
7. **Compare observed status** is a temporary manual comparison. An unavailable observation is inconclusive. Use **Record result** on the approved case for a durable test including all effects. This preview neither operates an ERP nor records an automated run.

## Pilot checks

For a clerk and a threshold of ₹50,000, use two isolated projects. Set equality to Released in A and Pending in B. Check the net values ₹49,999.99, ₹50,000, ₹50,000.01 and ₹49,900 with ₹200 tax. Only the second status should differ. When confirmed, the quantity fixture uses ten on hand and three ordered. Released reserves three and Pending reserves zero.

On an isolated migrated test database with BUGNUKE_TEST_DB=1, run:

    python -m unittest discover -s backend/tests -p test_order_rules.py

Build the frontend and serve the workspace on a disposable loopback port. The following visible Playwright check creates synthetic records. Replace 18171 with that port.

    python scripts/order_decisions_acceptance.py --disposable-port 18171

The browser check supplies a deliberately wrong observation at equality. It also checks an inconclusive observation, draft approval and reload. The database tests cover eight decisions, stale revisions, conflicts, omitted effects, unsupported edits and project isolation.
