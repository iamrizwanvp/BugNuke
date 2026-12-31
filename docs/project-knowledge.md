# Project knowledge implementation

The first stage extends the existing immutable JSONB memory revisions with workflow and application-structure records. Optional module, environment and role fields scope retrieval. Workflow entries include ordered steps. Existing business rules and observations remain compatible.

In Project memory, choose Add project knowledge, select the knowledge type, enter its scope and link the source requirement. Save a proposal, then review it in the proposed filter. Confirmation records human review, not successful browser replay. Export displayed memory downloads the currently filtered records as JSON.

Generation retrieves current confirmed workflow and application-structure revisions for the selected project. Matching uses feature terms and module labels, with environment and role filters. Proposed, rejected and superseded records are excluded. Workflow context cannot establish expected outcomes. Numbered reviewed business rules retain that responsibility. Generation responses and private authoring history retain the retrieved knowledge, and Sources and model usage identifies the revisions used.

The existing environment description already supplies application context to generation. This stage reuses it. It does not add a second project description store.

Validation includes workflow persistence and confirmation through the API on an isolated PostgreSQL database, role filtering, existing memory supersession tests, generation regression tests, frontend compilation and synthetic browser layout checks.

Remaining stages include automatic discovery proposals, replay evidence and verification, tenant-specific scope, execution-time pinned workflow retrieval, dependency tracking and outdated-case notifications. Current knowledge retrieval does not claim these capabilities. The editor currently links approved requirements as sources. The API also retains its existing case and run source support for non-rule knowledge.
