# BugNuke phased implementation

Each phase follows **code → test → verify → commit → push**. Start with its acceptance condition, implement the workflow, run the relevant tests, fix observed failures, and verify the result. A completed commit is pushed to the feature branch and its remote SHA checked. A phase closes only when its acceptance conditions have passed. Record environment limits as pending work.

## Phase 6E.2 · Create tests with AI

Acceptance starts in **Test repository → Generate with AI**. A user can describe one test, select current project cases, supply requirements or explore an approved URL. Each path reaches the same scope and draft review. A user can check the evidence, select drafts and reopen a private session. Imports preserve source revisions. A stale selection must stop before a provider call. Unconfirmed outcomes remain questions.

Apply migration `0017_authoring_instructions`. The [authoring guide](phase6c-case-generation.md#choose-a-starting-point) covers the four choices. The [disposable checks](phase6e-repository.md#verify-on-disposable-data) use headed Chromium, a paired runner, a synthetic orders application and a local model fixture. These checks exercise the workflow, including a missing rule at the exact order limit. They do not measure a production model’s accuracy.

## Current baseline

The repository is iamrizwanvp/BugNuke. Work continues on feat/vision-dashboard, based on main. Next.js, FastAPI, PostgreSQL, Alembic and the local manual-case workflow exist. The glass dashboard is responsive. The application now has cookie authentication and project roles. Automated engines and live AI remain upcoming.

The backend already preserves case revisions and records observations against approved expectations. This is an early vertical slice of Phase 3. It does not complete the project isolation or runner gates.

## Current phase 1A · Foundation verification

- [x] Preserve the existing frontend and PostgreSQL revision workflow.
- [x] Expose process liveness independently of dependency readiness.
- [x] Fail readiness when the database is unavailable, migrations are missing or the frontend is unbuilt.
- [x] Add an HTTP regression test for draft, approval, manual observation, stale edits and historical expectations.
- [x] Retain the concurrent duplicate submission regression test.
- [x] Define GitHub verification for frontend build/types, repeated migrations and backend tests.
- [x] Run local verification and record results below.
- [x] Push the phase commit and verify its remote SHA.
- [x] Observe the GitHub Actions result.

## Phase 1B · Deployment foundation

The current cycle verifies Compose on a disposable GitHub Linux runner. The production Linux server still needs its own qualification.

- [x] Mount artifact storage separately from PostgreSQL.
- [x] Run the application as a non-root user with a writable private mount.
- [x] Detect an unwritable artifact directory and insufficient free space.
- [x] Add a container verification job that persists a case, result and file, recreates containers and checks the retained bytes and revision.
- [x] Check that a database outage fails readiness while liveness succeeds, then verify recovery.
- [x] Observe the container job succeeding on GitHub.
- [ ] Record production storage sizing, backup destination, RPO/RTO and deployed-host results.

Redis and Celery integration is assigned to Phase 4A alongside the background dispatch that uses them. The current manual-case path consumes PostgreSQL and filesystem storage. This changes the delivery order of those infrastructure components from the source foundation checklist.

## Remaining phases and dependencies

The following acceptance conditions come from the reviewed architecture. Source refers to the original implementation plan. Existing prototypes supply starting code for a phase, while completion requires the full acceptance condition.


Each row is a separately reviewable delivery phase. Acceptance is an observable test on a disposable fixture or named host. A phase can start once its listed predecessors pass. “Source” identifies the corresponding phase(s) of the uploaded plan. Letters divide large phases so that each can be demonstrated on its own.

| Phase | Source | Requires | Deliverable and acceptance test |
|---|---|---|---|
| 0 · Repository and decisions | 0 | This architecture review | Complete the Phase 0 tasks below. Reviewers can trace every V1 gate to a phase, owner and required fixture. Record approved ADRs and open pilot decisions. |
| 1 · Foundation | 1 | 0 | Start Next.js, FastAPI, PostgreSQL and Redis with a persistent filesystem mount using one documented command. Verify liveness/readiness, lint, types, contracts and clean migrations. Recreate the app containers and confirm the database and a fixture file persist. |
| 2 · Identity and project access | 2 | 1 | Create two organizations and two projects in one organization. Test all three isolation boundaries with API and runtime DB roles, including pooled connection reuse. Rotate/revoke a session. Configure an environment without a secret appearing in responses, logs or audit. |
| 3A · Requirements and permanent cases | 3 | 2 | Create module/workflow, requirement revision, case with steps, suite, dataset and reviewed automation binding. Edit each relevant head. Restart backend and verify old revisions and links remain available. |
| 3B · Memory and review | 3 | 3A | Observe → propose → approve → supersede a sourced fact. Reject a rival proposal. Verify historical provenance, default search visibility and cross-project denial with AI and vector search disabled. |
| 3C · Manual history, defects and retests | 3, 11 | 3A | With AI disabled, create a case by hand, follow it in the ERP browser, record actual results and a manual failure, attach evidence, link a defect, change an expectation under review, preview both retests and commit each. Three distinct runs remain. A stale preview fails, a passing fix leaves closure to a reviewer, and the case page exposes lineage. Replay a completion and verify it produces exactly one structured observation, visible after restart with AI disabled. |
| 4A · Linux runner and durable dispatch | 5 | 3C | A Linux runner behind NAT pairs once and executes a synthetic no-op fixture. Kill it mid-lease, restart control-plane processes, clear disposable Redis, replay duplicate and out-of-order events. Verify one accepted terminal outcome, fenced old attempts, no replay of uncertain writes, cancel, timeout and revocation. |
| 4B · Bundles and evidence | 5 | 4A | Fetch a reviewed bundle by digest, reject tampering, upload a fixture artifact, interrupt an upload and retry it using the same session. Validate checksum, authorization on upload and download, bounded spool and an explicit missing-evidence state. Simulate a full disk and a crash between rename and database commit. Recover without exposing partial files or rerunning the test. Expire evidence and retain result metadata. |
| 5 · API | 8 | 4B | Import an OpenAPI fixture, enter a documented operation manually and run a v2.1 HTTP Postman collection from local files. Ingest the redacted JSON report. Distinguish an unreachable fixture, a documented negative response, a missing assertion and a failed business assertion. From the Sales module run an approved create/read/update/read-back scenario plus an invalid quantity case using HTTPX/pytest on a disposable API. Detect an incorrect total even on a successful HTTP response. Assert the rejected update leaves the order unchanged, verify cleanup and redaction, and retest through case history. |
| 6 · Client-side Playwright and module dashboard | 6 | 4B | On an actual tester workstation, pair the desktop runner and start an approved module suite from its dashboard. Observe the local browser before the first click. Check a passing case, a failed assertion and a blocked launch. Verify attribution of actor, steps, screenshots, clip and outcomes. Start from a second device and prove it cannot claim the first run. Exercise offline/locked preflight, dashboard reconnect, evidence upload retry and rerun lineage. No UI browser process starts on the hosting server. |
| 7A · Linux Android emulator | 7 | 4B | With no phone connected, reserve a virtual device on the KVM worker, install the pinned APK and execute an approved Appium case. Verify competing claims are rejected and interrupted cleanup quarantines the instance until reset. Test an APK with a minimum above the current emulator, an APK with only a newer target and an exact-version request. Verify correct selection or a clear blocker, reuse of the same cached base across two builds, disposable data cleanup, and a disk-full preflight that preserves leased images. A host without verified acceleration declines emulator jobs. Record the capability and result. Emulator execution is required for V1 Android coverage. |
| 7B · Optional physical Android device | 7 | 4B | When a phone is available, qualify the USB adapter. A Linux runner discovers a physical USB device, reserves it, installs the pinned APK and runs an approved Appium test. A competing claim fails. Disconnect during cleanup, verify quarantine, then recover. Inspect result, device/runtime metadata and evidence. |
| 8 · JMeter | 9 | 4B | A small approved smoke plan runs against the allowlisted QA fixture. Deny missing approval, unexpected target and excess load. Exercise an abort threshold. Inspect JTL, HTML, logs, generator metrics and comparison eligibility. |
| 9A · Optional LLM gateway | 4 | 2 | With all providers disabled, ordinary QA remains usable. Route to a local model without a cloud key. Exercise each adapter with contract fixtures, quota/timeout failures, redaction and forbidden fallback. Record provider/model and budget decision. Live cloud tests use explicitly configured credentials. |
| 9B · Assisted QA workflows | 10 | 9A, 3B, 3C, 5, 6 | From one confirmed workflow, generate normal, negative and role-based draft cases with sources. With only a URL, demonstrate that unknown business rules become questions. Edit and approve one case and reject another. Run the approved case manually, then draft, review and separately approve its Playwright script for a visible run. From that history, investigate a fixture failure with evidence and uncertainty, propose a defect/memory change and preview a retest. Deny unapproved execution, assertion changes and memory promotion. Preserve an auditable manual path. Seed prior coverage, generate again, cite the source IDs, reuse the matching case and suggest one uncovered scenario. Demonstrate a comparable pass-to-fail change, an inconclusive infrastructure error and a changed-policy comparison; only the first is flagged as a possible regression. |
| 9C · ERP permission generator | 3, 10 | 9B | Against a synthetic ERP fixture, import/discover two modules and generate a suite from one approved policy without hand-writing cases. Demonstrate grant, deny, revoke and an inherited baseline. Detect a seeded extra right and a missing right, flag an unknown expectation, block an unavailable setup action for a regular account, verify cleanup on failure, and regenerate without duplicate cases. Retrieve the original expectation and compact clip on the result. Change one permission rule and verify that its linked cases are proposed for regression with the reason and source attached. |
| 9D · Global ERP and QA skills | 3, 10 | 9B | Publish an additional ERP skill and QA technique without modifying the planner. Discover both in two projects, combine them for one case, and verify each project uses only its own rules. Disable a skill in one project and verify the other still uses it. Publish a successor and reproduce a historical case from its pinned version. On synthetic accounting, warehouse, HRM and CRM workflows, verify relevant skill selection. Generate opposite expected outcomes for the same fractional input under two approved unit policies. Demonstrate a rounding boundary, an unknown sign convention raised as a question, source/version traceability and repeat generation without duplicate cases. |
| 9E · Empty-project UI study and module generation | 3, 6, 10 | 6, 9D | Start from zero cases on a synthetic Sales module with an independently prepared inventory of controls, state transitions and expected outcomes. Account for every fixture item across the supported roles and states. Exercise list, detail, create/edit, save/cancel, row actions, dialog paths, invalid input, computed totals and a submitted-order workflow. Seed a Save button that closes the form but loses a change; require the generated case to detect the loss after reopening. Require a case or explained gap for every item. An unvisited screen, blocked action or click without a checked outcome must never count as verified. Validate UI-only runner actions, reconcile the coverage counts and regenerate after a control changes without duplicating existing cases. |
| 9F · Multi-actor cases and evidence review | 3, 6, 10 | 9C, 9E | Seed an approved two-role workflow and a suite covering only the creator. Generate the missing reviewer and report checks. Run on an isolated fixture, verify each visible identity and document reference, and detect a seeded duplicate report row. Block before mutation when the reviewer account is missing. Verify that visual observations link to the correct actor, step and timestamp, that an unreadable frame yields uncertainty, and that AI being disabled preserves the UI assertion verdict. |
| 9H · Mobile preview and authoring | 7, 10 | 7A, 9D | With no phone connected, launch the APK on the emulator inside Mobile Tests, open its preview before execution and recover a stale display without duplicating a test action. Demonstrate manual authoring, AI drafting, a guided interaction with an explicit assertion and reuse of an ERP case on Android. Replay the guided case after reset, retain per-step screenshots, and deny interactive input during automation. Have AI draft an ERP case from observed emulator screens and a confirmed business rule. Review the steps and expected result, approve the revision, reset the emulator and run that revision automatically. Verify the result links to its screenshot evidence. Repeat on a physical phone when that optional target is selected. |
| 9G · Linked-component ERP scenarios | 3, 5–8 | 5, 6, 7A, 9F | Configure linked staging components, import equivalent file/pasted specs and a pinned URL snapshot, and verify manual fallback with no spec. Seed a blank ERP name, an API-only user, a stale mobile-only entry and an intentional role-based omission. Run comparisons against the same fixture, classify each against its rule, verify a delayed update within the sync window passes, and show blocked evidence when a device is offline unexpectedly. With Auto selected, AI disabled and no standalone API configured, start one web run on a no-spec ERP fixture, compare a user-detail response with the rendered name, verify a cached view without a response reports an unverified network comparison, and confirm the action was sent once. Confirm single-mode jobs stay isolated and a rerun retains all prior component results. |
| 10A · Reporting, retention and recovery | 11 | 3B, 5, 6, 7A, 8 | Reconcile coverage and outcome counts against fixtures for all four engines. Export project history with a checksum manifest. Exercise retention/purge on disposable data. Restore the database and files to a clean deployment at the agreed recovery point; inspect an old case and reproduce a retained failure. |
| 10B · Linux deployment and ERP release gate | 11, §14 | 9G, 9H, 10A | Run the complete release witness below in the deployed topology. Verify access isolation, measured pilot capacity and recovery objectives. Record versions, platform, results, evidence links, owner and date for every gate. |


## Configuration and scope decisions

The four testing engines are Web UI, API, Android and JMeter. Test settings, evidence retention and reports are project configurable. ERP UI tests run visibly on the initiating tester’s computer. Qualify Genymotion for embedded Android preview and Appium before making it the default. Physical phones are optional. Direct ERP database checks and native iOS are deferred.

## Phase verification record

Record the commands, observed result, commit and remaining verification for each delivered phase here.

### Phase 1A local result · 9 December 2026

Frontend production build and TypeScript checks passed. Five unittest cases passed, including HTTP case approval, historical expectations, conflicting submissions and health failure responses. A clean database returned migration_required before upgrade. Applying the migration twice succeeded. A downgrade to base followed by upgrade restored a ready, empty workspace.

Verification used Python 3.12, Node 24 and temporary PostgreSQL 19 binaries. GitHub verification and Compose target PostgreSQL 18. GitHub verification passed; container startup remains pending. Docker is unavailable in this workspace, so container startup and data-volume recreation remain Phase 1B checks.

Commands run from the repository root were frontend npm run build and npm run typecheck, alembic upgrade head twice, BUGNUKE_TEST_DB=1 python -m unittest discover -s backend/tests -v, alembic downgrade base and alembic upgrade head. The disposable test database was stopped after verification.

### Phase 1A GitHub verification

Implementation commit 27a98b0488c1b4cf9902b5def577db731f8e6128 was pushed and its remote SHA verified. The Verify BugNuke workflow succeeded against PostgreSQL 18 on GitHub. [Verification run](https://github.com/iamrizwanvp/BugNuke/actions/runs/48227354972)

Phase 1A is complete. Phase 1B deployment checks remain open. GitHub emitted a warning that the action major versions use the deprecated Node 20 action runtime and were executed under Node 24. The application build and tests passed. Review action upgrades in the next maintenance change.

### Phase 1B verification · 9 December 2026

Implementation commit 38846068716a60856c213bd32ea495a4b3511b99 passed both foundation and containers jobs. [GitHub verification](https://github.com/iamrizwanvp/BugNuke/actions/runs/48228144750)

Seven backend tests passed locally against a disposable PostgreSQL database. In GitHub, Compose built the actual application image and PostgreSQL 18 service, reached readiness, and executed scripts/verify_compose.py. The script wrote a case, a manual result and an artifact as the application's non-root user. It force-recreated both services, verified the exact historical result and artifact hash, stopped PostgreSQL, observed live=200 and ready=503, restarted PostgreSQL, and verified recovery with the result retained. Disposable CI volumes were removed afterward.

Phase 1B container verification is complete. The deployment host, capacity measurements, backup destination and recovery objectives remain pilot-specific open items. Redis/Celery delivery moved to Phase 4A as recorded above.

## Phase 2 · Identity and project access cycle

- [x] Register and sign in with hashed passwords and revocable cookie sessions.
- [x] Add project selection, project creation and delegated viewer/author/reviewer/maintainer roles.
- [x] Enforce approved-case rules and project scope on the server.
- [x] Scope historical cases, results, audit and environment revisions with transaction-local PostgreSQL row security.
- [x] Test two organizations and three projects, role changes, CSRF, session rotation and logout.
- [x] Encrypt environment credentials and verify responses, validation errors and audit omit the plaintext.
- [x] Upgrade existing single-project cases and results without changing their approved expectations.
- [x] Observe authenticated container recreation and credential-key persistence checks on GitHub.

The local foundation and API suite now contains nine tests. The migration verification seeds the old schema and checks historical results after the first account claims them. The deployment still binds loopback. Named-server TLS, database-login privilege separation and backup/restore qualification remain pilot deployment work. The application currently drops to its unprivileged database role for each transaction. Account recovery and expiring invite links are later identity enhancements.

### Phase 2 verification · 9 December 2026

Commit 8719f3105e289462ced1e336f6b41bd67f6879eb passed the foundation and container jobs. [GitHub verification](https://github.com/iamrizwanvp/BugNuke/actions/runs/48229810282)

The upgrade fixture retained a pre-authentication case and manual result in the first account’s project. Nine backend tests passed, covering organization/project boundaries, row security with pooled connections, role changes, session rotation/logout, CSRF and credential redaction. The container job retained an authenticated session, approved case result, artifact and encrypted credential after service recreation and verified database outage/recovery. Frontend build and TypeScript checks passed. The sign-in and settings UI compiled; a dedicated visual/browser walkthrough remains open.

## Phase 3A · Versioned test catalogue cycle

- [x] Add immutable modules, workflows, requirements, datasets, suites and reviewed automation revisions.
- [x] Link exact approved catalogue revisions to a business case and enforce engine compatibility.
- [x] Retain source on the private artifact volume with a checksum.
- [x] Expose case revision history and an approved suite preview with pinned inputs.
- [x] Add the catalogue editor and linked requirement selection to the frontend.
- [x] Verify that requirement edits preserve the old suite selection, and deny missing or cross-project references.
- [x] Observe the phase checks succeeding on GitHub.

The source catalogue is intended for reviewed inputs. Execution, runner compatibility and upload lifecycle verification remain with Phase 4. Existing manually entered rule/source cases continue to load and run.

### Phase 3A verification · 9 December 2026

Commit 20649c2ecfa35cde4dc6f97bcdb7ba1b00222fcb passed both jobs. [GitHub verification](https://github.com/iamrizwanvp/BugNuke/actions/runs/48230742729)

Ten backend tests and the migration fixture passed. The catalogue test created module/workflow/requirement/data/asset revisions, pinned an approved case in a suite, edited the requirement head and retrieved the old requirement through the unchanged preview. Wrong-engine and cross-project links were rejected. The frontend production build and type checks passed.

## Phase 3B · Project memory and review cycle

- [x] Store sourced proposals, confirmations, rejections and superseded entries as immutable revisions.
- [x] Require reviewer/maintainer permission to confirm a proposal.
- [x] Default search to current confirmed entries and keep observed results explicitly labelled.
- [x] Backfill earlier manual results as observations and record each new observation atomically with its run.
- [x] Verify that duplicate run completion creates one observation and a competing successor cannot replace a changed predecessor.
- [x] Add the project memory review/search/history interface.
- [x] Observe the phase checks succeeding on GitHub.

The local suite contains eleven backend tests. Memory works with AI disabled. Automated retrieval by the planner will use the reviewed sources when the AI workflow phases are implemented.

### Phase 3B verification · 9 December 2026

Commit 9f7ff6027c3a97e39e2273e9d3e06f15e752171b passed both jobs. [GitHub verification](https://github.com/iamrizwanvp/BugNuke/actions/runs/48231558172)

Eleven backend tests and the upgrade fixture passed. Tests exercised confirmation, duplicate review, atomic supersession, a competing predecessor conflict, rejection, historical revision retrieval, default confirmed-only search, observation deduplication and cross-project denial. Existing run observations were retained during migration. The frontend built and type-checked successfully.

## Phase 3C · Manual history, evidence and defect cycle

- [x] Add ordered actor/action/expected steps and require a recorded outcome for every step.
- [x] Keep failed results immutable while attaching bounded private screenshot/video evidence.
- [x] Draft and review a defect from a failure, retaining every decision revision.
- [x] Preview original-revision reproduction and current-approved-revision fix verification.
- [x] Pin environment settings, build and optional defect, reject stale previews and reserve a single manual run at start.
- [x] Allow an already started manual retest to finish after the preview window.
- [x] Require a linked passing fix result before verification and a separate reviewer action for closure.
- [x] Verify duplicate completion, three distinct historical runs and cross-project evidence denial locally.
- [x] Observe container recreation retaining all three runs, defect history and uploaded evidence on GitHub.
- [ ] Walk through the authored case and actual ERP manually in a named pilot environment.

Twelve backend tests and the legacy upgrade fixture passed locally. Frontend production build and type checks passed. The container fixture now exercises linked retests and evidence persistence. The editor/result/defect interfaces are implemented; a dedicated visual walkthrough remains pending. This phase supports human-recorded outcomes and attachments. Automatic recording, runner evidence sessions and retention remain later phases.

### Phase 3C verification · 9 December 2026

Commit f7d90aa8f3c7775a8cc4d6ac660e3b9b364e6a7a passed both jobs. [GitHub verification](https://github.com/iamrizwanvp/BugNuke/actions/runs/48233377827)

Twelve backend tests, the legacy upgrade fixture, frontend build and TypeScript checks passed. The actual Compose fixture retained a failure, original-revision reproduction, current-revision passing fix, reviewed defect history and uploaded screenshot through container recreation. The original failure stayed unchanged. A named ERP pilot and dedicated visual walkthrough remain open; no live ERP test has been claimed.

## Phase 4A delivery loops

The runner phase is divided into independently testable loops. 4A remains open until all three pass:

| Loop | Observable acceptance |
|---|---|
| 4A.1 · Enrollment | Maintainer issues an expiring single-use project token. The Linux CLI pairs once, saves a private identity, reconnects after server recreation and is denied after revocation. Wrong project, protocol, role and reused/expired code are rejected. |
| 4A.2 · Dispatch and fencing | Durable PostgreSQL job/attempt manifests, outbox, Redis/Celery wakeups, runner claim/renew/events/completion and synthetic no-op execution. Duplicate/out-of-order messages, cancellation, timeout and revocation have one accepted terminal decision. |
| 4A.3 · Failure recovery | Kill the CLI during a lease, restart control-plane processes and clear disposable Redis. Fence stale attempts, recover replay-safe fixture work and retain uncertain writes without automatic replay. |

### Phase 4A.1 local verification

Fourteen backend tests and the legacy migration fixture passed. The frontend production build and type checks passed. Enrollment UI is in Settings. The standard-library Linux client uses outbound HTTP(S), rejects remote plaintext and redirects, stores its identity under a 0700 directory in a 0600 file, and does not print credentials. Pairing codes expire after five minutes and runner credentials after ninety days. Metadata and audit omit token hashes and credentials. Revocation is serialized against authenticated runner operations. Tests cover role/scope denial, single-use codes, duplicate installation identity, protocol/capability rejection, reconnect, expiry, file permissions and revocation.

The Compose witness now runs the real CLI, recreates services, reconnects from the retained local identity and checks denial after revocation. GitHub verification passed as recorded below. Enrollment does not dispatch tests or grant access to ERP secrets. Credential rotation and Linux service packaging remain follow-ups; revoke an installation and enroll a fresh identity when replacing it.

### Phase 4A.1 GitHub verification · 9 December 2026

Commit 1c4ffd54577669ba957349d562b20c1d807d6208 passed both jobs. [GitHub verification](https://github.com/iamrizwanvp/BugNuke/actions/runs/48233979023)

Fourteen tests, the legacy upgrade fixture, frontend build and type checks passed. The container job paired the shipped standard-library Linux CLI over HTTP, reconnected from its retained private identity after service recreation, revoked the runner and confirmed the next CLI handshake received HTTP 401. The earlier case/result/defect/evidence and database recovery witnesses continued to pass. This verifies enrollment in the disposable Linux CI environment. Durable dispatch, lease fencing and uncertain-write recovery remain 4A.2/4A.3; actual engine execution remains later scope. See [runner protocol gates](runner-protocol.md).

### Phase 4A.2 admission slice · 9 December 2026

Added project-scoped durable synthetic job admission through PUT `/api/v1/projects/{project}/execution/jobs/{uuid}`, GET collection (latest 100), and POST `/{uuid}/cancel`. The request pins an approved case revision, reviewed catalog links, environment revision, build and an enrolled runner advertising fixture_noop. The immutable request identity rejects changed replays. Cancellation remains cancelled when submission is replayed. Bearer runner credentials cannot author jobs. The stored case remains unchanged after a later expectation edit.

The legacy upgrade fixture and fifteen backend tests passed locally, including admission/replay/conflict/cancellation and project isolation. No frontend changes were made. This is an API admission slice, not completion of Phase 4A.2. Claims, leases, outbox/Redis/Celery reconciliation, execution and recovery gates remain open. Responses explicitly report execution_enabled=false; queued requests are not executed. GitHub checks will run on push.

### Phase 4A.2 lease protocol slice · 9 December 2026

Added bearer-authenticated fixture claims, renewal and completion under `/api/v1/projects/{project}/runners/{runner}`. A client supplies a claim UUID and an opaque token of at least 32 characters. Only its hash is retained. Replaying the claim recovers the same assignment; changed tokens conflict. Runner-row locking serializes single-slot assignment with revocation. Leases last thirty seconds, renew only while live, and have a fixed five-minute deadline. Completion retains one terminal fixture payload; matching retries return it and changed outcomes conflict. Cancellation cannot overwrite an accepted terminal outcome. Expired work is marked timed_out during the runner's next claim and is never automatically requeued.

The disposable upgrade witness and all fifteen backend tests passed. Coverage includes claim replay, token mismatch, renewal, duplicate/conflicting completion, expiry fencing, cancellation and completion winning later cancellation. No frontend changes were made. GitHub verification is pending after push. This is a single-attempt protocol slice; CLI execution, event sequences, multiple generations, durable outbox/Redis/Celery reconciliation and kill/restart recovery remain pending. Execution-enabled flags remain false until a real client adapter is delivered. No ERP actions are executed.

### Phase 4A.2 CLI fixture slice · 9 December 2026

`python -m runner fixture-once` now claims one fixed synthetic no-op job, renews its lease and reports protocol completion. It never executes imported source or ERP actions and does not establish that a business case passed. A private, fsynced pending claim retains its UUID/token before the first request. A process lock prevents concurrent fixture clients using the same state directory. A lost completion response leaves the pending identity for restart; replay recovers the accepted terminal state without another completion submission. Unknown adapters/states and network failures retain pending state.

Sixteen backend tests and the migration witness passed locally, including simulated lost-completion recovery. The Compose witness now runs the shipped CLI against an admitted synthetic job and checks the terminal job survives service recreation. GitHub verification is pending after push. Event sequences, reconciliation/outbox/Redis/Celery, retry generations, real engine adapters and the complete Phase 4A recovery witness remain open. Generic execution-enabled flags remain false.

### Phase 4A.2 event sequence slice · 9 December 2026

Added immutable project-scoped runner events with event UUID, sequence and a bounded fixture kind. Events authenticate the runner and claim, accept out-of-order arrival, return the contiguous watermark, acknowledge identical retries and reject conflicting UUID/sequence reuse. New events require a live lease. Completion checks its declared final sequence against the retained contiguous event set. The CLI emits deterministic started/finished event identities derived from its persisted claim, so response recovery reuses the same events. Historical zero-event fixture clients remain compatible by declaring final_sequence=0.

Sixteen local tests and the migration witness passed, covering out-of-order arrival, missing-range completion denial, duplicate events, conflicting events and lost-completion recovery. The previous CLI commit f1e0382 passed GitHub verification. This event slice requires GitHub verification after push. Phase 4A remains open for background reconciliation/outbox/Redis/Celery, multiple attempt generations and kill/restart recovery. Phase 4B and the real testing engines remain upcoming.

## Coverage checkpoint

| Phase | Current coverage | Remaining gate |
|---|---|---|
| 1–2 | Foundation, persistence, identity and project access verified locally and in CI | Named deployment host qualification |
| 3A–3B | Versioned catalog and reviewed memory verified | Later AI retrieval integration |
| 3C | Manual step results, evidence, defect/retest lineage verified in CI | Dedicated visual and actual ERP walkthrough |
| 4A.1 | Linux enrollment, reconnect and revocation verified in CI | Deployment packaging/rotation follow-ups |
| 4A.2 | Durable admission, bounded single attempts, CLI fixture and event sequence implemented | Background dispatch/reconciliation and full protocol verification |
| 4A.3 | Lost completion response recovery tested | Kill/restart, broker loss, retry generations and uncertain-write recovery |
| 4B onward | Planned | Evidence sessions, engine adapters, AI, reporting and release qualification |

## Django migration · approved stack change

The user selected Django as the backend. Runner expansion pauses while the existing product migrates. Preserve the Next.js frontend, PostgreSQL records, historical revisions and API contracts. Existing Alembic schema ownership stays in place until an explicit Django ORM/migration ownership transfer is verified; do not run Django auth migrations over the legacy identity schema.

| Loop | Deliverable | Status |
|---|---|---|
| D1 | Django ASGI host, dashboard entry and health endpoints, compatibility routing | Implemented; local checks passed; CI pending |
| D2 | Django authentication, session and project APIs with existing role/CSRF contracts | Next |
| D3 | Django case/catalog/memory/results/defects/evidence APIs and explicit schema ownership | Pending |
| D4 | Django runner/dispatch APIs, remove FastAPI after contract parity | Pending |

D1 adds Django 5.2 and a manage.py entry point. Container startup uses backend.django_app.asgi:application. Django handles the dashboard document and health endpoints. Existing business APIs and static assets remain on the temporary FastAPI compatibility application. This is the first migration slice, not a completed Django rewrite. The PostgreSQL schema and secret encryption key are unchanged. Django auth/session signing is not enabled; configure a private BUGNUKE_DJANGO_SECRET_KEY before those features are activated. Existing cookie authentication remains enforced by the compatibility API.

Seventeen backend tests, the legacy schema upgrade witness and `python manage.py check` passed locally. Shared account fixtures now use the new ASGI entry point for the next verification run. CI runs the Django configuration check and the actual Compose workflow through the new host.

### D2 · Django identity request handling · 9 December 2026

Django URL resolution and views now handle registration/login/session/rotation/logout, organization project creation, project memberships, audit and environment settings. Requests retain existing validation, HTTP status/detail contracts, hashed cookies, CSRF header checks, same-origin writes and project transactions. UUID routing, host validation, safe redacted validation failures and no-store authenticated responses are preserved. Existing identity service functions are reused explicitly; SQLAlchemy/Alembic and service HTTPException types remain temporary dependencies. This migrates request handling, not Django ORM or django.contrib.auth ownership.

The migration fixture and all seventeen backend tests passed locally, including shared fixtures routed through Django registration/session/settings. `python manage.py check` passes. No frontend change was needed. GitHub verification is pending after push. D2 service extraction and ORM ownership decisions remain open before declaring the full authentication migration complete. D3 moves case/catalog/memory/result request handling next. Original cookie sessions and accounts remain compatible with the remaining API.

### D3 · Case/result and catalog request migration · 9 December 2026

Django now handles workspace reads, case creation/revisions, manual result recording, catalog list/save/revision/source retrieval and suite previews. Case and result transactions were extracted from the FastAPI application into workspace_service.py, shared by both transports to preserve historical expectations, approval gates and replay identity without duplicate transaction implementations. Catalog views reuse the existing reviewed catalog service. Source/suite revision query parameters are validated before access. No schema or frontend changes were required.

The migration fixture and all seventeen backend tests passed through the combined host, including shared Django account fixtures, pinned catalog revisions, manual observation history, defect/retest linkage and project isolation. Django system checks passed. GitHub verification is pending after push. D3 remains open for memory, defects, retests and evidence request migration and explicit ORM/schema ownership. FastAPI compatibility and the existing SQLAlchemy/Alembic services remain until migration parity is complete.

### D3 product routes

Django now serves memory search and review, defect history and decisions, retest previews and starts, and manual evidence upload and download. The existing transactions and evidence checks are shared with the compatibility API. URL ownership comes from the Django URL configuration. The legacy upgrade check, all 17 backend tests and Django system checks passed locally. ORM and schema ownership and the runner routes remain pending.

### Django cutover and first ORM read

GitHub checks passed for the Django-only HTTP cutover at 00e8407. The session endpoint now lists a user's projects through Django ORM mappings for the existing organization, project and membership tables. The read runs in a transaction under the restricted database role. Alembic continues to own the schema. The legacy upgrade check and 18 backend tests passed locally with the ORM read.

### Django ORM project membership lookup

Project routes now read membership through the existing Django ORM mappings. The query filters by both the requested project and the authenticated user and runs under the same restricted transaction role as the session project list. Existing service transactions still recheck membership and establish project scope for domain operations. Alembic continues to own the schema.

Django system checks, the legacy upgrade witness, and all 18 backend tests passed on disposable PostgreSQL 18. The identity test confirms that granting access to one project does not expose a second project in the same organization.

### Django ORM session authentication

Authenticated requests now look up the hashed session cookie and its account through Django ORM under the PostgreSQL runtime role. Expiration is evaluated in PostgreSQL and write requests still require a matching CSRF token. Session issuance, rotation and revocation continue to use their existing transactions.

Django system checks, the legacy upgrade witness, and all 19 backend tests passed on disposable PostgreSQL 18. The session regression test rejects an expired cookie for both session reads and rotation.

### Django ORM project settings and audit reads

Environment settings list the latest revision for each environment and project audit history retains its role check and most recent 100 events. Both ORM queries hold the existing shared membership lock, set the PostgreSQL runtime role and project scope for the transaction, and filter by the active project. Environment reads select only a credential-presence flag.

Django system checks, the legacy upgrade witness, and all 19 backend tests passed on disposable PostgreSQL 18. The identity regression checks audit access across roles and projects, and verifies that settings return the latest revision and credential-presence flag.

### Django ORM environment settings writes

Maintainers now save project environment revisions through Django ORM. The update holds the shared membership lock and the existing advisory lock for the project and environment, so concurrent edits to the same revision allow one writer. The revision and its audit event commit together under the restricted database role. Settings still encrypt new credentials, preserve them when omitted and clear them when explicitly requested.

Django system checks, the legacy upgrade witness, and all 21 backend tests passed on disposable PostgreSQL 18. The added tests cover concurrent edits and rollback when audit insertion fails.

### Django ORM session rotation and logout

Django ORM now replaces a rotating session and revokes a signing-out session under the restricted PostgreSQL role. Rotation deletes the old session and inserts its replacement in one transaction, then sets the replacement cookie. Registration and sign-in share the same session fields and cookie settings.

Django system checks, the legacy upgrade witness, and all 22 backend tests passed on disposable PostgreSQL 18. A concurrent rotation test verifies that one request receives a valid replacement and that the original cookie is rejected.

### Django ORM project creation

Organization owners now create projects through Django ORM. The project, initial maintainer membership, and audit event commit together under the restricted PostgreSQL role. The organization check uses organization membership, which prevents a delegated project reviewer from creating sibling projects.

Django system checks, the legacy upgrade witness, and all 22 backend tests passed on disposable PostgreSQL 18.

### Django ORM project membership updates

Project maintainers now assign roles through a Django ORM upsert keyed by project and user. The membership change and its audit event commit together under the restricted database role. The endpoint retains its permission checks and rejects self-directed role changes. All 22 backend tests and the legacy PostgreSQL upgrade witness passed.

### Django ORM sign-in

Sign-in reads the account and replaces its session through Django ORM under the restricted database role. The shared rate limiter, password verification, and cookie settings remain in use. The sign-in regression test verifies that invalid credentials preserve the existing session and successful sign-in revokes the old cookie. All 23 backend tests and the legacy PostgreSQL upgrade witness passed locally.

### Django ORM account registration

Registration writes the account, memberships, audit event and session through Django ORM in one PostgreSQL transaction. The advisory lock still serializes first-account provisioning. The legacy upgrade witness verified that the first owner can access existing cases and historical results. All 23 backend tests passed on a fresh disposable database.

### Shared authentication rate limit through Django

Sign-in, registration and runner pairing now use Django's database connection for the shared PostgreSQL rate limiter. The atomic upsert retains the peer and account counters and commits blocked attempts. The regression test verifies the limit and reset after the window expires. All 24 backend tests and the legacy upgrade check passed.

### Django ORM case revision history

The case revision endpoint reads immutable history through Django ORM under the existing project membership lock and PostgreSQL scope. Revisions remain newest first. The regression check verifies that a historical expectation survives a later edit. All 24 backend tests and the legacy upgrade check passed.

### Django ORM workspace dashboard read

The workspace reads current case revisions and historical manual results through Django ORM in a repeatable-read PostgreSQL transaction. Each result uses the exact case revision recorded with it. Existing sort order and project scope are preserved. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM catalog reads

Catalog listing and individual revision reads now use Django ORM under the existing project membership and PostgreSQL scope checks. The catalog lists the newest revision of each entry, and historical revisions remain available by number. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM case revision saves

Case drafts and approvals now create immutable revisions with Django ORM. Catalog validation shares its existing rules with suite previews and retests. The case lock, stale-edit checks, retry behavior, and audit write remain in the same project-scoped transaction. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM suite previews

Suite previews now resolve approved suite revisions, pinned case revisions, and referenced catalog entries through Django ORM under project scope. Case writes share the same pinned catalog lookup. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM automation source lookup

Automation source retrieval resolves the requested catalog revision through Django ORM under project scope. The existing private file lookup and checksum verification still apply. The catalog test verifies retrieval of the pinned source and rejection of a missing revision. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM catalog revision saves

Catalog revisions now save through Django ORM. The same transaction validates pinned inputs, serializes edits, rejects stale revisions, and records the audit event. Automation source remains in private checksum-addressed storage. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM project memory reads

Memory search and history now use Django ORM under the existing project scope. Search selects each entry's newest revision before applying state and case-insensitive text filters. Historical revisions remain ordered newest first. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM project memory proposals and review

Memory proposals and reviews now write immutable revisions through Django ORM. The existing locks, source checks, and conflict handling still apply. Confirming a successor writes its decision, the predecessor's superseded revision, and the audit event in one project-scoped transaction. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM manual result recording and linked observations

Manual result recording and retest claims now use Django ORM. The result, linked observation, and audit event commit together with any preview claim. The existing run lock, pinned case checks, and replay rules remain in force. The workspace regression test verifies that a linked observation failure rolls back the result and audit entry and that the request can be retried. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM retest preview creation

Retest previews now read and persist their manifests through Django ORM in the existing project-scoped transaction. Reproduction still selects the case revision used by the original run, while fix verification selects the latest approved case revision. The regression test verifies that the preview pins the current environment revision and that changing those settings invalidates the unclaimed preview. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM defect listing and history

The defect list now reads the latest revision per defect through Django ORM. The history endpoint returns immutable revisions newest first. Both operations use the existing project membership and PostgreSQL scope checks. The retest regression test verifies the complete defect lifecycle in history and confirms that other projects cannot read it. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM defect drafts and reviews

Defect drafts and review decisions now write revisions and audit events through Django ORM in one project-scoped transaction. The existing locks, state transitions, and verification run checks remain in effect. The retest regression test verifies draft replay, rejection of stale reviews, and the full defect lifecycle. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM evidence storage and retrieval

Evidence metadata writes, listings, and download lookups now use Django ORM under the existing project scope. Uploads still serialize by evidence ID, retain checksum-addressed blobs, and save the metadata with its audit event. The retest regression verifies the listing, identical replay, conflicting content rejection, verified download, and cross-project denial. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM runner management

Runner listings, pairing token issuance and revocation, and runner revocation now use Django ORM under project scope. The existing role checks, audit events, and credential redaction remain in effect. The enrollment regression confirms that retrying revocation preserves its original timestamp. All 24 backend tests and the legacy upgrade witness passed.

### Django ORM runner pairing exchange and check-in

The runner pairing exchange and check-in now use Django ORM. Enrollment still locks the pairing token and installation identity, and commits token consumption, runner creation, and the audit event together. Check-in locks the runner before validating its credential and writing last-seen data. Job operations share the same credential checks. All 24 backend tests and the legacy upgrade witness passed.

### Phase 4A.3 reconciliation slice · 9 December 2026

Added maintainer/reviewer-only `POST /execution/reconcile`. It fences running jobs whose lease or fixed deadline expired during a control-plane or broker interruption, records an audit event, and never replays uncertain work. The disposable upgrade witness and 25 backend tests passed, including an expired synthetic lease and post-reconciliation timeout state. Broker recovery, outbox delivery, retry generations, process restart and real adapters remain open.

### Phase 4A.2 durable outbox slice · 9 December 2026

Job admission now writes a project-scoped, unique `job_queued` intent to the PostgreSQL execution outbox in the same transaction as the job. This preserves a replayable wakeup when a broker is unavailable; no worker consumes it yet and execution remains disabled. The new Alembic upgrade, legacy witness and 25 backend tests passed. Broker draining, delivery acknowledgements, retry generations and restart recovery remain open.

The bounded control-plane recovery path now lists up to 100 pending intents and acknowledges each exactly once through project-scoped maintainer/reviewer endpoints. Acknowledgement is idempotently rejected after the first claim; it does not execute or retry a job. Broker worker authentication, delivery metrics and full restart/retry qualification remain open.

Explicit retry generations now create a new immutable job identity only from a timed-out or failed predecessor, preserve the original manifest, link `retry_of`, increment `generation`, and enqueue a durable wakeup. Automatic replay remains disabled.

### Retry protocol correction · 9 December 2026

Retry requests now return the existing job for an identical replay, reject a conflicting job identity or a second retry of the same predecessor, and reject a retry when its pinned runner is revoked, expired or no longer advertises the fixture capability. Runner assignments report the stored generation. The execution API regression covers a timed-out first attempt, retry replay and a generation-two claim. Python compilation, Django system checks, the execution API regression and all 25 backend tests passed against disposable PostgreSQL 18 in a Linux container. CI and remote revision checks remain pending because this checkout has no Git metadata.

### Automatic lease reconciliation slice · 9 December 2026

Compose now starts a dedicated reconciler process alongside the web workspace. It enumerates projects, sets each PostgreSQL transaction's project scope, and fences expired running leases every ten seconds without retrying or changing a terminal result. `python -m backend.reconcile_worker --once` provides an operator and test entry point. The regression expires a claimed generation-two lease, confirms the sweep marks it timed out and that a second sweep is idempotent. Django system checks and all 25 backend tests passed against disposable PostgreSQL 18 in Linux; the one-shot command also ran against that database. Full Compose service-restart qualification, Redis/Celery wakeup delivery, and real engine adapters remain open. No commit or CI verification was possible from this copy because it has no Git metadata.

### Phase 0 manual QA acceptance · 10 December 2026

The isolated Compose project `bugnukephase0review` built and started the Django workspace, Next.js frontend, PostgreSQL and reconciler. The live HTTP witness in `scripts/verify_phase0.py` registered an account, rejected execution of an unapproved draft, approved a case, recorded a failed manual result, uploaded evidence, opened a defect, revised the case, completed reproduction and fix verification retests, and verified the defect. After recreating the services, it confirmed the three runs, evidence, defect and old case revision remained available. The readiness endpoint reported database, frontend and storage ready. Django system checks found no issues and all 25 backend tests passed in a disposable Linux container against PostgreSQL. The frontend production build compiled and type checked as part of the Compose build. A visual browser walkthrough was unavailable because the browser access host returned an error; this remains an unverified UI check.

### Provider-neutral AI contracts · 10 December 2026

Added the first approved slice of the provider-independent AI architecture. `backend/ai_contracts.py` defines provider/model capabilities, agent policies and normalized requests/responses without provider credentials. `backend/ai_orchestrator.py` enforces required capabilities, tool allowlists, explicit fallback order, connection health and a hard usage budget. The deterministic mock adapter and four contract tests provide the first provider-neutral harness. Real provider adapters, persistent usage records, encrypted provider settings, MCP transport and ARTEMIS integration remain pending until their respective phases.

### MCP Client / Tool Bridge contracts · 10 December 2026

Added `backend/mcp_bridge.py`, a reusable fail-closed bridge contract for MCP tool discovery and invocation. It filters tools by agent policy, distinguishes read-only, controlled and high-impact operations, requires explicit approval for high-impact tools, bounds result size and uses a transport interface so native MCP and provider function-calling adapters can share the same policy boundary. Four mock-transport tests pass. A real MCP transport, persistent tool audit records and ARTEMIS MCP discovery remain pending.

### Persistent AI policies · 10 December 2026

Added migration `0013_ai_agent_policies` and project-scoped policy endpoints. BUGNUKE and ARTEMIS can now have separate immutable policy revisions referencing provider configurations, fallback configuration IDs, allowed tools, data-sharing mode and hard monthly budget units. A policy cannot reference a provider from another project. Provider adapters, usage reconciliation and UI settings remain pending.

### Provider adapter contract slice · 10 December 2026

Added `backend/provider_adapters.py`, a normalized HTTP adapter boundary for Gemini, OpenAI-compatible providers, Anthropic Claude and local/custom endpoints. The adapter shapes provider-specific request envelopes and normalizes response text while keeping the credential outside the prompt and returned payload. Network transport is injected for deterministic tests; live provider calls and persistent usage reconciliation remain configuration-gated.

### Gemini capability check and usage recording · 10 December 2026

The provider connection-test endpoint now performs a bounded Gemini model-list request using the encrypted credential only in memory, detects whether the configured model is present, and returns safe capability metadata without returning the key. Unsupported providers remain explicitly untested. `backend/ai_usage.py` records project-scoped input/output units and estimated cost without storing prompts or credentials, and provides scoped totals for budget reconciliation.

### Orchestrator usage and persisted budget hooks · 10 December 2026

The orchestrator now records normalized usage after each successful completion through an injected recorder and checks persisted usage through an injected budget callback before dispatch. This keeps provider adapters independent from storage while allowing project policy enforcement. The contract tests cover both usage callbacks and persisted budget rejection. Wiring the callbacks to an authenticated project task service and monthly database query remains part of the API/settings integration slice.

### AI settings and authenticated usage · 10 December 2026

Added authenticated project APIs for usage totals and a provider/policy settings surface. Maintainers can enter a provider, model, endpoint, capability declaration and credential; the UI displays credential presence only and supports a safe connection test. Project usage totals are read through the existing project authorization boundary. Provider-specific policy editing and live adapter wiring remain limited to the configured adapters.

### MCP function-calling runtime · 10 December 2026

Provider adapters now normalize OpenAI-compatible and Gemini function calls, Anthropic tool-use responses and Gemini function-call responses into one tool-call shape. `backend/ai_mcp_runtime.py` executes those calls only through the MCP bridge, preserving allowlists, approval gates and result limits. The runtime test proves a provider function call reaches an approved mock MCP tool; no ARTEMIS server is connected yet.


### Project knowledge lifecycle verification - 31 December 2026

Implemented automatic proposed navigation memory with retained evidence, human review, authenticated runner replay, exact tenant filtering, pinned generation/case/execution dependencies, manual result snapshots and affected-case reporting. Source revisions and discovery environment changes append invalidations. Case editing supports explicit dependency review. Replay is labelled navigation-only and does not establish business correctness.

Verified 26 API/database checks on disposable PostgreSQL 18, plus 3 pure knowledge checks. The production frontend build passed. Headed Chromium exercised replay controls, evidence disclosure, tenant editing and outdated state with synthetic API responses at 1440, 768, 390 and 320 pixels, with no page overflow. A filter race during invalidation was found and fixed. The temporary browser profile was moved to D: after C: ran out of space; no user files were deleted. A skip-link clipping fix prevents the offscreen link appearing over full-page content while preserving keyboard access.

Live ERP navigation and business-action replay remain separate acceptance conditions. These tests do not execute real invoice creation, printing or report validation.
