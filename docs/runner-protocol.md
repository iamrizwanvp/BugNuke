# Runner protocol implementation gates

## Enrollment (4A.1)

The initial Linux client supports protocol major 1 and the synthetic `fixture_noop` capability. Enrollment does not enable test execution. Project maintainers issue five-minute, single-use tokens from Settings. Pairing is scoped to the project in the URL. A successful exchange returns a runner ID and a ninety-day bearer credential once. PostgreSQL retains the credential hash. Lost pairing responses require an operator-issued replacement token and fresh installation identity; the API does not reveal the credential again.

`POST /api/v1/projects/{project}/runners/pair` accepts token, instance_id, name, protocol and platform. A consumed, expired, revoked or inaccessible code returns 401. An existing installation identity returns 409. Unsupported protocol/platform returns 422 before enrollment. `POST /runners/{runner}/hello` under the same project prefix authenticates the bearer credential, updates last contact and returns enrollment status. Credentials grant no cookie session, case authoring or environment-secret access. Maintainer revocation serializes with authenticated runner operations and denies subsequent requests. Metadata lists exclude credential and token hashes.

The client rejects redirects and remote HTTP. Its state directory must be owned by the current user with mode 0700; the identity must be a regular file with mode 0600. Re-pairing refuses to overwrite an identity. The CLI checks enrollment over outbound HTTP(S), without requiring inbound access, PostgreSQL or Redis credentials. A remote deployment still needs named-host TLS qualification.

## Dispatch (4A.2, planned)

PostgreSQL will own job manifests, attempt generation, event order, terminal decisions and the transactional outbox. Redis/Celery will wake control-plane reconciliation. A periodic database sweep must recover lost wakeups. Runner clients will communicate only with the API.

Submission must pin an approved case revision, exact reviewed inputs, environment revision, build, eligible runner and an idempotent operation identity. The first execution adapter will be a fixed synthetic no-op; arbitrary uploaded code and ERP writes remain disabled until their engine gates.

Claims must atomically reserve a runner slot and job attempt, record a generation and return a bounded lease. Replaying a live claim request must recover its assignment. Renewals and all events must authenticate the project, runner, attempt, token and generation. Lease loss fences earlier attempts. Job and event identity must come from persisted IDs rather than message timestamps. A conflicting duplicate must return 409.

Completion must atomically accept one terminal outcome after checking lease, cancellation/deadline state and event completeness. An identical completion returns the prior result identity. A changed completion conflicts. Evidence transfer will have its own lifecycle in 4B and cannot trigger another test execution.

## Recovery (4A.3, planned)

Kill and restart the runner during a leased fixture. Restart control-plane processes, clear disposable Redis and replay duplicate/out-of-order messages. Confirm old attempts cannot complete, eligible replay-safe fixtures receive a new generation, and uncertain writes remain blocked for reconciliation. Exercise cancellation, timeout and credential revocation before claiming Phase 4A complete.

### Implemented admission slice

PUT `/api/v1/projects/{project}/execution/jobs/{job_uuid}` returns 202 after durable storage. Supply case_id, revision, runner_id, environment, build and adapter=fixture_noop. An identical request preserves its identity and state; a changed request returns 409. GET the collection to inspect the latest 100 jobs. POST `/{job_uuid}/cancel` persists cancellation. Current responses report execution_enabled=false. No claims or engine execution are available yet.

### Implemented single-attempt leases

POST `/api/v1/projects/{project}/runners/{runner}/claims` accepts claim_id and lease_token (32–100 characters). The client must retain a cryptographically random token before claiming; retrying that identity recovers an assignment. The server retains only the hash. A response is either state=idle or the job ID, pinned manifest, generation=1, lease expiry, deadline and state. One live lease is permitted per runner.

POST `/jobs/{job}/renew` under the runner prefix accepts the same identity. POST `/jobs/{job}/complete` additionally accepts outcome=passed|failed and classification=fixture_noop. Both authenticate the runner bearer credential and lease. Matching completion retries return the original state. An expired/cancelled lease or conflicting completion returns 409. Expired jobs become timed_out on the next claim; they are not automatically replayed. This protocol currently has one attempt and no automatic engine execution. Events, retry generations and background reconciliation are pending.

### CLI protocol witness

After `hello` advertises fixture_noop, run `python -m runner fixture-once` against an admitted synthetic job. Private pending state is saved before claiming. A lost response can be recovered by running the same command again. It renews and completes only the fixed no-op adapter; no business action, test script or target request is executed. A process lock prevents simultaneous clients sharing the directory. Terminal and idle replies remove pending state; errors preserve it. A protocol fixture passing must not be interpreted as the referenced ERP case passing.

### Event sequence protocol

POST `/jobs/{job}/events` under the authenticated runner prefix accepts the lease identity plus event_id, sequence (1–10000), and kind=fixture_started|fixture_finished. Identical retries are acknowledged; conflicting identity/sequence content returns 409. Out-of-order events are retained and the response includes a contiguous watermark. Completion accepts final_sequence; gaps or a different retained count return 409. The fixed CLI emits two deterministic events and completes with final_sequence=2. The zero-event compatibility path declares zero. This is protocol evidence, not ERP assertion evidence.
