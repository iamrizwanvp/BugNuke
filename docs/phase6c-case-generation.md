# Phase 6C · AI-assisted case creation

## Generate a draft

1. Configure an environment under **Settings**. Describe the application and add your own test roles. The role is a label in the proposed test, never an authorization grant.
2. In **AI providers and policies**, select a provider. With a saved credential, the model list loads automatically. For a new key, enter it and choose **Load models**. Filter long lists by model ID, choose a model and click **Save provider**. If you specify capabilities, include `text_generation`. Select the saved model as the primary provider for **BUGNUKE** and save the policy. The ARTEMIS policy is independent.
3. Open **Test repository → Generate with AI**. Choose a starting point below. The project and environment appear above the choices.
4. Review the scope, imported cases or exploration results. Check the brief and uncheck irrelevant rules. Add a focus such as “Check values just below, exactly at and just above the limit.” Select **Generate drafts**.
5. Check each action, proposed outcome and source. **Sources and model usage** shows each batch's model, policy and usage. **Add more scenarios** appends another set of cases. Specify the missing condition. Earlier choices stay intact. **Edit instructions** returns to the brief. A retained session stays available in history.
6. Check possible duplicates before including them. **Save selected drafts** adds only the checked cases to the repository. Open a draft to correct steps, add custom columns or resolve a question. A reviewer or maintainer confirms the outcome against its source before approval.

## Choose a starting point

| Method | What to provide | What happens |
| --- | --- | --- |
| **Describe a test** | A workflow, roles and a platform | **Review scope** prepares the workflow for generation. |
| **Import cases** | Search by title, ID or category. Filter by module or suite and select current cases. | **Review import** shows the actions, role and platform sent for each case. Generation creates separate drafts with source revision references. If a case changed, refresh and select it again. |
| **Requirements** | Select an approved catalog requirement, paste acceptance criteria or [attach a document](phase6e-repository.md#use-a-requirements-excerpt). | Check the excerpt before **Review scope**. |
| **Explore URL** | Describe what to inspect at an approved application path. A maintainer selects a [paired runner](phase6d-browser-exploration.md). | **Explore and review** opens Chromium on the workstation. Review the pages and add corrections before generation. |

Use **Instructions** to save private, reusable guidance for this project. Import a Markdown file or write guidance, then save it. Enabled items apply to new sessions until switched off. A retained session keeps its own copy, so changing a saved instruction leaves past sessions intact. **Test options** lets you set a feature, module or category. Leave module and category blank on import to keep the original labels.

In the review, expand a scenario, then expand a case to inspect preconditions, steps and expected results. A priority is an AI suggestion. When a reviewed rule is missing, the draft keeps a question open. Saving a draft leaves automation and approval to separate actions.

## Context and usage

**Load models** and **Test connection** read provider catalogs without generating content. Gemini results include models advertising `generateContent`. Other catalogs can include models intended for different tasks. A listed model can still reject generation for a specific key. Verify generation with a small draft request before rolling out a policy.

Model lookup uses the signed-in maintainer's project and the selected provider endpoint. The browser can refer to a saved credential by ID and revision, but never receives its value. To use a different endpoint, select **Use a new API key**. When a compatible provider does not publish a catalog, choose **Enter a model ID manually**. Switching providers clears the previous input and selection. Saving a new model leaves existing agent policies unchanged.

The project POST route `/api/v1/projects/{project_id}/ai/draft-context` lists candidate rules for authors, reviewers and maintainers without calling a provider. It includes the optional approved requirement and at most five current confirmed memory rules that share whole words with the feature. Pinning a requirement restricts those matches to its revision. If the terms differ, link the approved requirement directly.

`/api/v1/projects/{project_id}/ai/case-drafts` requires the same roles and a current environment revision. It rechecks the selected source identifiers and page indices against server data. Invalid selections require a fresh scope review. The prompt includes the description, project type, environment label, selected role, feature, module, instructions, focus and selected evidence. Do not paste secrets into these free-text fields. Account emails, passwords, target URLs and provider credentials are excluded from the structured inputs.

The server maps numbered citations to specific revisions. Unknown numbers invalidate the batch. A missing citation or a quote that fails to match a whole rule or complete sentence clears the outcome and step expectations and leaves a question. Rules over 600 characters require an extra check of the surrounding text. A matching quote establishes its origin. A person still needs to decide whether the rule actually covers the scenario.

For new workflows the model proposes coverage first. The server drafts the plan in groups of four and combines the results. Imports process each selected case. Model context, output capacity and project budget still apply. Review for gaps and omissions.

Each follow-up sends the original brief, selected rules, new focus and up to 20 recent proposal titles. The browser compares returned titles and Given/When/Then text for the same role and module against loaded cases and earlier drafts. Likely overlaps start unchecked. Identical scenarios with the same steps, source and question are skipped within this session. Paraphrases can escape detection. [Private history](phase6e-repository.md) can retain suggestions for later review. Saving uses the existing versioned case endpoint. A completion consumes usage even if its format is invalid or the preview is discarded.

## What the review protects

For a rule that requires approval **above 5,000**, generate cases for 4,999, 5,000 and 5,001. Ask what happens at and below the limit. Do not infer automatic approval from silence. Have the reviewer confirm the currency, rounding and tax basis. For 5,001, check the status after reopening the same order. Record the outcome only after running the case.

This workflow borrows the review before generation from [BrowserStack Agentic Testing](https://www.browserstack.com/docs/low-code-automation/test-recording/browserstack-ai/agentic-testing) and follow-up prompts and selective saving from [BrowserStack Ask AI](https://www.browserstack.com/docs/test-management/browserstack-ai/ai-generated-test-cases/generate-test-cases-with-ask-ai). BrowserStack documents impact analysis of existing cases before generation. BUGNUKE currently flags overlaps locally after generation and keeps existing revisions intact. This workflow uses the configured BUGNUKE provider and runner. It does not connect to BrowserStack.

A zero monthly policy budget means unlimited. The project admits one generation at a time. Budget admission compares recorded BUGNUKE usage for the current UTC month with a conservative input estimate and the maximum requested output. Recorded units use returned token counts when provided and otherwise use estimates. These are usage units, not a billing guarantee.

Use the provider's default base URL when possible. For custom generation endpoints the server operator can set `BUGNUKE_AI_ENDPOINTS` to a comma-separated list of exact HTTPS API bases, including any version suffix. OpenAI-compatible bases get `/chat/completions` appended. Only loopback HTTP is permitted. Local-only policy requires a loopback Ollama endpoint on the backend host or within its container. This project does not forward requests to an arbitrary workstation.

## Verify on a disposable installation

Run `python scripts/phase6_authoring_acceptance.py --disposable-port <local-port>` from the checkout with Playwright Chromium installed. To exercise a real Gemini request, add `--gemini-key-file <private-file>` and optionally `--model <name>`. This opt-in check creates synthetic accounts, stores the encrypted provider credential in the disposable database and consumes provider quota. Use a private local connection, such as a loopback SSH tunnel. Remove the disposable database and volumes after testing.

The HTTP integration tests in `backend/tests/test_case_generation.py` use a mocked provider transport and require a disposable migrated PostgreSQL database with `BUGNUKE_TEST_DB=1`.
