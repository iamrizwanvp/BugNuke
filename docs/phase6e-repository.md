# Phase 6E · Organize, resume and retest

For INR approval boundaries, use [Order decisions](phase6e1-order-decisions.md) with an approved requirement.

## Pick cases for a release

1. Open **Test repository**. Set **Business module** to a product area such as Dispatch, then **Category** to Boundary. Choose a platform or leave **All** active. On a phone, tap the sliders next to the search field for filters.
2. Select specific approved cases or choose **Select approved** to include every matching approved case, including collapsed groups. Change the filters to add cases from another area. **View selected** shows the complete selection across filters.
3. Choose **Save as suite**, name the selection and choose **Save suite**. This creates a draft suite in **Project catalog** with up to 500 exact case revisions. Its approval is a separate reviewer action. Individual approved cases remain available for manual checks.
4. Later, reopen **Saved suites** and select the suite. Opening a suite replaces the current selection with its approved cases. An older revision is labelled **Historical** and read-only. A newer draft cannot change the expected result of a pinned check.
5. Choose **Retest selected**. Enter the build, observations and outcomes. **Save and continue** records one result and moves to the next case. Check the build each time. A failed save leaves the form open. Closing the queue preserves recorded results. Reopen the suite and pick outstanding cases to continue. This workflow records manual results. Use the existing run and defect retest actions to link a fix to its original run.

**Copy as new draft** starts a separate case with its own ID. Review the copied steps, data, role, linked requirement and expected result. Approval, previous results and the automation link do not carry over.

Use **Create case** or **Generate with AI** to set custom module and category labels. Each revision retains its labels. Existing cases use available catalog module links at the referenced revisions, then custom Module or Feature columns. A Category column also works. Unclassified cases stay visible under **Unassigned** or **Uncategorized**. A label groups cases without changing a formal catalog link.

## Resume AI work

Open **Generate with AI** in the original project and environment. Choose **History** and select a feature in **Your sessions** to recover generated batches and the brief. The app marks saved cases and suggests unsaved, nonduplicate cases again. Check the selection before saving. Opening a session makes no generation request. **Add more scenarios** rechecks the current role, environment, sources, policy, version and available budget. **Edit instructions** starts a new scope.

History is enabled by default in the UI. Turn it off before generating to use a temporary preview. Server API callers opt in with `keep_session`. A private history entry is created only after a valid generation. It retains the brief, imported text, source identifiers, feedback and suggestions encrypted with the workspace key. It excludes the browser session, raw page snapshots and configured credentials. Suggestions may mention observed labels. Only the author can reopen the history while holding authoring access. Delete the entry from **Your sessions** to remove it. Saved cases and metered usage remain. A session can hold 50 batches of up to five suggestions each.

## Use a requirements excerpt

Choose **Requirements**. Attach a text PDF (up to 100 pages), DOCX, UTF-8 Markdown or plain text file up to 5 MB, or paste an excerpt of up to 12,000 characters. Text extraction runs in the browser. For Jira or Confluence, paste the relevant acceptance criteria. The app does not fetch links. Read and redact the text before continuing. The selected provider receives the excerpt during generation. The excerpt can suggest coverage and questions. To establish an expected result, link an approved catalog requirement or select confirmed project rules and verify their applicability. For a scan or locked document, paste readable text instead.

**Explore URL** follows the [runner setup](phase6d-browser-exploration.md). Runner activity shows filtered labels during polling. The visible browser runs on the paired workstation. Resuming a generation does not restore a logged-in browser.

## Verify on disposable data

Apply migration `0017_authoring_instructions`, build the frontend and use a fresh local database. Run `python scripts/phase6_authoring_acceptance.py --disposable-port <port>` for classification, selection, copying, pinned revisions and manual checks. Use the [local provider fixture](phase6d-browser-exploration.md#reproduce-acceptance) and `scripts/phase6d_acceptance.py` for all four creation methods, private instructions, document import, visible exploration, session resumption, follow-up, saving and deletion. Both scripts create synthetic accounts and use headed Chromium.
