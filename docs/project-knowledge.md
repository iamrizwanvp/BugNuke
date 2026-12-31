# Project knowledge lifecycle

Project memory stores immutable JSONB revisions. Workflow and application-structure records carry module, environment, role and tenant scope. Tenant names are exact retrieval scopes within a project, not application authorization or proof of the signed-in tenant. Existing project membership and row-level security still govern access.

## Discovery and review

Completed browser explorations automatically save a proposed workflow with ordered page paths, roles, observed controls, followed links, runner identity and capture time. These sanitized observations survive the temporary exploration session. Credentials and preview frames are excluded. A deterministic discovery ID prevents duplicate proposals. Proposed knowledge cannot enter generation context.

Open Project memory, select Proposed, inspect Recorded discovery evidence and edit the proposal if needed. Confirm or reject it. Human confirmation records a review decision and never establishes that business expectations are correct. Requirements remain the source of expected outcomes.

## Replay

For confirmed discoveries, choose Replay navigation and a paired runner. Select saved accounts for each recorded role, or Without sign-in for a single public role. The existing runner opens a visible browser and reports observations. Replay follows recorded link labels without a model decision. The dashboard shows its live preview and Stop replay.

The server compares the ordered paths, roles, followed links and required observed controls. Matching evidence creates a new revision labelled replay_verified with scope navigation. A mismatch creates an outdated revision and preserves failure evidence. Changed memory during replay produces a stale result rather than overwriting the newer revision. Cancelled, expired and infrastructure-failed sessions never become verified. A changed environment requires rediscovery and review.

Navigation verification does not validate form submissions, invoice calculations, downloads, printing or report correctness. The existing explorer only supports navigation observations. Tenant login identity is not independently verified by this lifecycle.

## Generation and execution

Generation retrieves current confirmed knowledge using project, exact tenant, environment, role and module scope plus feature relevance. Empty tenant means unscoped project knowledge and is retrieved only for an empty tenant request. Generated cases retain exact memory references, including referenced memory business rules. Private generation history retains context snapshots.

Case editing exposes tenant scope and memory dependencies. Review the selected revision and reapprove a case after changing its references. Case saves reject stale or mismatched references. Execution admission snapshots exact memory revisions into its manifest. Claims and retries recheck whether dependencies are still current. Manual results retain the same context. Existing runs and case history remain unchanged.

Replay records a new revision even on success. Cases referencing an older revision conservatively require dependency review. An already running execution retains its immutable snapshot; invalidation does not rewrite its assertions or replay actions.

## Corrections and affected cases

Use Mark outdated with a reason, or propose and confirm a successor. Changes to source requirements, source cases and discovery environment settings also append outdated revisions. Outdated and superseded knowledge is excluded from new retrieval. Cases needing memory review lists current cases referencing unavailable or changed knowledge. Open the case in the test repository, select the current reviewed dependency or explicitly remove it, then review the case again.

Export displayed memory downloads the current filtered JSON records. PostgreSQL remains the source of truth. JSON exports are snapshots.

## Verification

The isolated PostgreSQL suite exercises discovery, review, single-role and multi-role replay, mismatches, tenant and project isolation, generation references, execution snapshots, stale claim prevention, source invalidation and immutable history, alongside existing generation and execution regression tests. Browser review uses synthetic API responses and headed Chromium at desktop, tablet and phone widths. These checks do not establish live ERP business correctness.
