# BugNuke

BugNuke is a QA workspace for web, Android, API and performance testing. The current server workspace supports organizations, projects and reviewed manual QA. It stores business-rule cases, approvals and manual results in PostgreSQL and serves the Next.js dashboard through FastAPI.

## Start the local workspace

With Docker Compose installed, set a local database password and run these commands from the repository root:

```sh
export BUGNUKE_DB_PASSWORD="$(openssl rand -hex 24)"
docker compose up --build
```

Open http://localhost:8000. Keep the same password for subsequent starts with the same volume. The database uses a named volume and the application listens on the host's loopback interface. This milestone is for a trusted local developer. AI generation and automated engine dispatch are future phases.

## Record a real result

1. Open **Test library → Create case**. Enter your own rule and source, or use the explicitly labelled sample purchasing policy. Save a draft when the expected outcome needs clarification.
2. Reopen the draft, resolve the question and confirm the expected outcome to approve the case.
3. Open the approved case, identify the ERP build under test, and record what you observed and whether it passed.
4. Reopen the result in **Test runs**. It retains the approved rule, source, expected value and observation even after later case revisions or a server restart.

The server workspace starts empty. Existing browser-only demo data belongs to the standalone preview.

## Run without containers

Use Python 3.12, Node.js 22.12 or newer, and an empty PostgreSQL database owned by your local development user. Set `BUGNUKE_DATABASE_URL` to its SQLAlchemy connection URL, for example `postgresql+psycopg://localhost/bugnuke`. From the repository root:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements.txt
(cd frontend && npm ci && npm run build)
alembic -c backend/alembic.ini upgrade head
uvicorn backend.django_app.asgi:application --host 127.0.0.1 --port 8000
```

The local API documentation is at http://localhost:8000/docs. After signing in, use `GET /api/v1/projects/{project}/workspace` to read the case heads and runs, `PUT /api/v1/projects/{project}/cases/{uuid}` to save a revision, and `PUT /api/v1/projects/{project}/manual-runs/{uuid}` to record a result. The API validates approval, rejects stale edits and binds a result to a stored approved revision. Replaying an identical submission preserves its identity.

## Frontend demo

For the browser-only demo, run `npm ci` and `npm run dev` in `frontend/`, then open http://localhost:3000. This mode uses synthetic runs, local case and result storage, the same glass dashboard and a reduced-motion option.

To run the revision-history regression check, point `BUGNUKE_DATABASE_URL` at a disposable, migrated database and run `BUGNUKE_TEST_DB=1 python -m unittest discover -s backend/tests`.

## Development phases

Follow [the implementation checklist](docs/implementation.md) and [architecture review](docs/architecture.md). Every phase uses code → test → verify → commit → push. GitHub Actions builds and type-checks the frontend, migrates a disposable PostgreSQL database and exercises the case/result API.

Install backend test dependencies with `python -m pip install -r backend/requirements-dev.txt`. Use `BUGNUKE_TEST_DB=1 python -m unittest discover -s backend/tests -v` only against a disposable migrated test database.

The process probe is `/api/v1/health/live`. Readiness at `/api/v1/health/ready` requires the current migration and built frontend, returning 503 when either is missing or the database is unavailable.

## Persistent artifact volume

Compose mounts private artifact storage at `/var/lib/bugnuke` and keeps PostgreSQL in its own named volume. The application runs as UID 10001. Readiness checks a real write and fsync and the available space, returning `unavailable` or `low_space` when required. Set `BUGNUKE_DATA_DIR` for a native installation. `BUGNUKE_MIN_FREE_BYTES` defaults to 64 MiB as a development threshold and can be adjusted for the deployment.

Keep the volume when recreating containers. `docker compose down --volumes` deletes both volumes and their retained data. The container verification job uses that command only after its disposable persistence fixture completes.

Run `BUGNUKE_COMPOSE_TEST=1 python scripts/verify_compose.py` against an isolated, disposable Compose project after `docker compose up --build -d --wait`. It creates a case/result and private file, recreates both services, compares retained content, stops the database to verify readiness failure, and checks recovery.

Redis and Celery will be connected when durable background dispatch lands in Phase 4A. This local manual workspace currently requires PostgreSQL and the artifact volume.

## Sign-in and project access

After upgrading, the first registered account claims the existing local workspace and its historical cases and results. Register it while the service is available only on your trusted local interface. Subsequent accounts get a separate private organization and project. Sign in to select projects. Organization owners can create projects in Settings. A project maintainer can grant an already registered user viewer, author, reviewer or maintainer access.

Viewers can inspect cases and results. Authors can draft cases and record results against approved revisions. Reviewers can approve cases and inspect audit events. Maintainers also configure membership and environments. Permissions are enforced per request, and PostgreSQL RLS scopes cases, results, environment revisions and audit events. The API sets a transaction-local, non-superuser role. The database user running migrations needs permission to create and grant the `bugnuke_runtime` role. The current Compose database owner supplies that deployment permission.

Passwords use salted scrypt. Sessions use eight-hour HttpOnly SameSite cookies, with CSRF checks on authenticated writes, explicit rotation and logout. Cookies use Secure when served directly over HTTPS. The Compose service remains loopback-only. External TLS/proxy qualification and account recovery remain deployment follow-ups.

Environment credentials are encrypted at rest. The encryption key lives at `BUGNUKE_DATA_DIR/.credential-key`, with mode 0600. Back up the private data volume together with PostgreSQL. Retain the key to restore access to encrypted credentials. The settings API returns credential-presence metadata, and omitting a new credential retains the prior value. Select “Remove the saved credential” to clear it.

The identity migration preserves the original local records in the first account’s project. It changes the schema to support multiple projects. Restoring the single-project release requires its pre-upgrade database backup.

## Versioned project catalog

Use **Project catalog** to create and approve modules, workflows, requirements, synthetic datasets, suites and automation source revisions. Authors can save drafts. A reviewer or maintainer approves a revision. Workflows reference a module; requirements reference a workflow and include a rule and source. Dataset rows use JSON objects with string values so quantities and money can retain their written precision.

In **Test library → Create case**, link the approved catalog revisions. Selecting a requirement copies its rule and source into the draft for review. An automation binding must match the case engine. Approved suites pin approved case revisions; their preview shows the frozen selection. Changing a catalog head preserves its older revisions and existing bindings.

Automation source is retained on the private artifact volume by digest. It is reviewed and stored here. Engine execution is delivered by the runner phases. The API returns the source through project authorization and checks its digest before display.

## Reviewed project memory

**Project memory** lets authors propose sourced rules, reviewers confirm or reject them, and teams inspect the full revision history. A business-rule proposal cites an approved requirement revision. A confirmed entry can be superseded by a reviewed successor. Competing successors are checked against the exact predecessor revision.

The default search returns current confirmed entries. Test outcomes are retained as observed entries, including historical results migrated from the local workspace. Recording a manual result writes its observation in the same transaction. A replay preserves that observation's identity. Observations keep their case, build and outcome context and cannot be confirmed as business rules through the review endpoint.

## Manual evidence, defects and retests

Cases can contain ordered actor/action/expected steps. Recording a run requires an observed outcome for every step. The result retains the exact approved revision and its expectations. Attach PNG/JPEG/WebP screenshots up to 5 MiB or WebM clips up to 20 MiB from the result dialog. Evidence is stored privately on the Linux data volume and checked by digest on download; upload failure leaves the recorded outcome intact.

From a failed result, create a defect draft and review it in **Defects**. Preview **Reproduce original** to use the old case revision, or **Verify fix** to use the current approved case. Both previews pin the build, environment revision and optional defect. Start within ten minutes; an already started manual session can finish later. Changes before starting require a new preview. A passing fix result can support reviewer verification; closure is a separate reviewer action. Original failures, retest lineage and all defect revisions remain available.

This phase records testing performed manually in the ERP. Automated execution, automatic video recording, resumable runner uploads and evidence retention policies belong to the runner and reporting phases.

## Linux runner enrollment

In **Settings → Linux runner enrollment**, a maintainer issues a five-minute single-use token. From this checkout on a Linux machine with Python 3.12, run:

```sh
python -m runner pair --server https://your-bugnuke-server --project PROJECT_UUID
python -m runner hello
```

Enter the token at the hidden prompt. The client saves its private identity in `~/.local/state/bugnuke-runner/identity.json` with mode 0600, inside a 0700 directory. Use `python -m runner --state-dir /private/path pair ...` for a separate installation. Retain that identity to reconnect without pairing again. Never commit it or copy it into a shared checkout. The runner needs outbound HTTPS; local development allows HTTP on loopback. Redirects are rejected. The current Compose server remains loopback-only; remote TLS and host qualification are deployment work.

Refresh the runner list to inspect its last contact. Maintainers can revoke a runner or all unused pairing tokens. Runner credentials expire after ninety days. This milestone supports enrollment and reconnect only. Dispatch, durable leases and execution follow in the next runner loops; Playwright, Android and other engines are not enabled by enrollment.

## Django migration in progress

The backend is migrating to Django at the user's request. Start the current server with `uvicorn backend.django_app.asgi:application`. Django serves the dashboard document and health endpoints; the remaining product APIs temporarily use the existing compatibility application. The frontend and retained PostgreSQL history continue to work during the migration. Run `python manage.py check` to validate Django configuration. Continue using the documented Alembic upgrade command for the existing schema. Django authentication/ORM ownership transfer is the next migration work; the rewrite is not yet complete.
