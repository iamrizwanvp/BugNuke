# Phase 6C · AI-assisted case creation

## Generate a draft

1. Configure an environment under **Settings**. Describe the application and add your own test roles. The role is a label in the proposed test, never an authorization grant.
2. In **AI providers and policies**, save the provider and model. If you specify capabilities, include `text_generation`. Choose that configuration as the primary provider for **BUGNUKE** and save the policy. The ARTEMIS policy is independent.
3. Open **Test repository → Generate with AI**. Enter the feature, select or type a role, and describe the scenarios to cover. Optionally pick an approved requirement from the project catalog.
4. Check the steps, expected result and cited source. Deselect suggestions you do not want. **Save selected drafts** adds only selected cases to the repository.
5. Open **Edit draft** to correct the steps, add custom columns or resolve a question. A reviewer or maintainer confirms the outcome against its source before approval.

The generator does not open the target application, invoke MCP tools, execute tests, approve changes or promote project memory. Browser exploration is a separate milestone.

## Context and usage

The Gemini **Test connection** button checks whether the provider lists the model. A listed model can still reject generation for a specific key. Verify generation with a small draft request before rolling out a policy. To change the active model, save the new provider and model, select it as the primary provider in the BUGNUKE policy and save the policy.

The authenticated POST route `/api/v1/projects/{project_id}/ai/case-drafts` requires a current environment revision and an author, reviewer or maintainer. The backend supplies the description, project type, environment label, selected role, feature, module, instructions, optional pinned requirement and up to five current confirmed memory rules ranked by feature words. Do not paste secrets into these free-text fields. Account emails, passwords, target URLs and provider credentials are excluded from the structured prompt inputs.

Sources are numbered in the request. The server resolves numbers back to specific revisions and rejects unknown citations. Missing support creates an open question. The preview is transient. Saving uses the existing versioned case endpoint. Requests which receive a completion consume usage even when the generated case format is invalid or the preview is discarded.

A zero monthly policy budget means unlimited. The project admits one generation at a time. Budget admission compares recorded BUGNUKE usage for the current UTC month with a conservative input estimate and the maximum requested output. Recorded units use returned token counts when provided and otherwise use estimates. These are usage units, not a billing guarantee.

Use the provider's default base URL when possible. For custom generation endpoints the server operator can set `BUGNUKE_AI_ENDPOINTS` to a comma-separated list of exact HTTPS API bases, including any version suffix. OpenAI-compatible bases get `/chat/completions` appended. Only loopback HTTP is permitted. Local-only policy requires a loopback Ollama endpoint on the backend host or within its container. This project does not forward requests to an arbitrary workstation.

## Verify on a disposable installation

Run `python scripts/phase6_authoring_acceptance.py --disposable-port <local-port>` from the checkout with Playwright Chromium installed. To exercise a real Gemini request, add `--gemini-key-file <private-file>` and optionally `--model <name>`. This opt-in check creates synthetic accounts, stores the encrypted provider credential in the disposable database and consumes provider quota. Use a private local connection, such as a loopback SSH tunnel. Remove the disposable database and volumes after testing.

The HTTP integration tests in `backend/tests/test_case_generation.py` use a mocked provider transport and require a disposable migrated PostgreSQL database with `BUGNUKE_TEST_DB=1`.
