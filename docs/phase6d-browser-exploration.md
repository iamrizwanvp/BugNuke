# Phase 6D · Browser-assisted drafts

A maintainer can ask BUGNUKE to inspect a test application before drafting Web UI cases. The normal [Phase 6C](phase6c-case-generation.md) flow remains available without a runner.

## Start a visible explorer

1. Configure a QA, Sandbox or Staging environment with synthetic test data. Use HTTPS for both the application and the BUGNUKE server. Loopback HTTP works for local development. A plain remote HTTP pairing cannot be used for this feature.
2. Save the BUGNUKE agent policy with a text model and the allowed MCP tools `browser_snapshot,browser_navigate`. Add `browser_login` only if the runner should receive a selected test account. Choose a trusted, paired workstation with a visible desktop.
3. From the checkout on that computer, install the explorer dependencies. Pass the state directory from pairing, the exact application origin, the starting path and each permitted read-only page. Omit the login path for public pages.

```powershell
python -m pip install -r runner/requirements-explore.txt
python -m playwright install chromium
python -m runner.explore --state-dir C:\QA\runner-state --origin https://qa.example.com --path / --path /orders --login-path /login
```

4. In **Test repository → Generate with AI**, choose **Describe a test** for a Web UI workflow or **Explore URL** for a batch. Maintainers can turn off **Explore with Playwright** to draft tests without a runner. For exploration, confirm the application URL, describe the workflow, choose the workstation and select **Without sign-in** for public pages (default) or **With sign-in** for a saved account. Switching back to public access clears the selected logins. Both options require an online explorer. If none is available, **Generate exploration summary** checks again and keeps your inputs. The URL must use the configured origin and an approved path without a query or fragment. The account fixes the role to its configured label. Use **Add test account** to save a role, username or email and password for this project environment. Pick the first account and check the others in workflow order. Under **Instructions**, import and save rules.md to guide new sessions. Toggle it off to omit it. Click **Generate exploration summary**. Watch progress and the filtered Chromium preview in **Live session**. Update the runner alongside the server to enable the preview. Stop cancels subsequent decisions. An action or model request already started can finish and consume quota.
5. Expand **Review & edit exploration results** to check the URL, pages and controls. Edit the overview and review the matching rules. Uncheck pages and rules that do not belong in the draft request. Navigation may already have sent the objective, selected instructions, matching reviewed rules and filtered page labels to the planning model. Excluding a page only affects drafting. Add corrections or a focus and choose **Generate test cases** before the displayed expiry time. If the session expires, use **Edit brief** and explore again.
6. If **Generation paused** appears, expand **View proposed steps**. Give the role and missing instruction for each question. Only exclude an item when it is outside the intended scope and record the reason. If you do not know the answer, leave it pending. When private history is enabled, reopen **History → Resume questions** within 30 minutes. Answers still being typed are local to the form. **Resume generation** applies the submitted answers to that plan without another model request or login.
7. Check **Step evidence** and **Sources and model usage**. Compare proposed steps with the selected pages and each outcome with its reviewed source. Manual routes need confirmation. Missing outcomes remain blank. **Add more scenarios** uses text only after browser drafting. Explore again to check new controls. Save only the drafts you want. No test runs, case approvals or memory confirmations happen automatically.

## What the checks establish

The server makes a checklist from the brief, document excerpt, edited focus and selected rules. The model proposes step mappings. The server checks their roles, labels, control types and references against selected observations. For example, a heading that reads **Closed invoice** cannot close an invoice. A download button cannot also serve as a print button. When there is one matching button for a requested operation, the server can add the missing step to the main journey. Missing evidence, restricted access checks and missing numeric inputs for creation prompt questions. A malformed model plan can be retried once within the existing budget.

These are conservative language and evidence checks. They cannot establish full coverage of arbitrary natural language or prove business behavior. Review task order, amounts, exceptions and the identity of the record passed between roles. A manual instruction is a proposal. Only test execution and inspection of the results can verify it. Check the cited sentence in full, especially where one rule describes several steps.

## Scope and limits

The paired process uses the MCP SDK in memory and launches a fresh, visible Chromium context. Each role starts at the approved entry point with fresh cookies. Each path can be visited once per role. The runner keeps approved links seen earlier by that role available at dead ends. Explicitly named pages take precedence in simple affirmative briefs. The model can stop or choose a link index. It cannot supply selectors, URLs, scripts or form actions. Navigation and drafting share the BUGNUKE model policy, fallbacks and monthly budget. Each navigation decision may consume a model call. Update the runner alongside the server for control types and previously seen links. Older runners supply less evidence and may prompt more questions.

For an invoice workflow, select Sales, Accounting and Admin in order. Ask for one scenario that carries the same invoice identifier and amount from printing and closing the sale through report reconciliation and audit review. The draft can specify these actions. Exploration itself only inspects approved pages and cannot submit a sale or verify ledger changes.

Allow only trusted synthetic sites and safe GET routes. Static assets can load under `/assets/` and `/static/`. Other application requests, websockets, service workers and unapproved redirects are blocked. Simple same-origin username or email and password forms must POST to the configured login path and return a success page or redirect directly to the approved base. SSO, MFA, complex JavaScript routing, cross-origin assets and separate API login endpoints need further integration. A visible label or a successful HTTP response cannot establish business permissions.

The workstation receives the selected test credential once at claim time. Keep the runner identity private. Never select an untrusted runner. The model gets filtered, length-limited heading, button, field and link labels. Form values, cookies, page URLs and screenshots are excluded. Names or sensitive words can still appear in headings. Use synthetic data and a suitable data-sharing policy.

The preview skips login and filters text, images and fields. Filtering cannot guarantee that all sensitive content is hidden. Only use synthetic data. The latest preview frame is encrypted in the session, visible to its initiating maintainer and excluded from draft history.

PostgreSQL scopes sessions by project and initiating user. The three-minute exploration timeout resets on progress. Completed draft explorations allow 15 minutes for page review. Pending questions keep an encrypted plan for 30 minutes and discard the last preview frame. Sessions are removed on use, cancellation or the next start after expiry. Revisions, current maintainer access and runner credentials are rechecked. Changes to the brief, selected sources or applicable memory require a fresh review. If the explorer is offline, check the state directory, TLS and active project pairing.

## Reproduce acceptance

Use only a disposable, migrated compose stack bound to loopback with a new database and data volume. The following commands use a deterministic local model fixture inside the workspace container and real visible browsers on the workstation. Use the same compose project for both Docker commands.

```powershell
docker compose cp scripts/phase6d_acceptance.py workspace:/tmp/provider.py
docker compose exec -d workspace python /tmp/provider.py --serve-fixture-model
python scripts/phase6d_acceptance.py --disposable-port 18168
```

For a real provider check, omit the Docker fixture commands and pass `--gemini-key-file <private-file>` and optionally `--model <model-id>` to the script. This consumes quota. The script creates a synthetic project account and pairs a temporary runner. It checks responsive widths, signs into a local test portal, observes the Orders page, verifies that unapproved links were skipped, saves an unapproved draft and checks its title after reload. Remove only the disposable instance and its volumes afterward.
