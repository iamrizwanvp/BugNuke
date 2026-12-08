# BugNuke

BugNuke is a QA workspace for web, Android, API and performance testing. The first frontend milestone puts release health, test cases, recent runs and failed checks in one responsive dashboard.

## Run locally

Use Node.js 22.12 or newer. From the repository root:

```sh
cd frontend
npm ci
npm run dev
```

Open http://localhost:3000. To build and serve the static version, run `npm run build` and `npm start` from `frontend/`.

## Frontend scope

The starter uses Next.js, TypeScript, self-hosted Inter and Lucide icons. Its glass panels, side navigation, pill controls and animated orbital visualization use CSS instead of photographic backgrounds. The layout adapts to narrow screens and respects the system's reduced-motion preference.

The dashboard contains synthetic runs in two environments. Inspect expected and observed values, filter the test library by engine, record manual checks and export a JSON report. Manual results and motion preferences live in browser storage. Live runner dispatch, authentication and AI require the future backend.

In Test library, **Create case** opens rule-based authoring. The local examples cover a purchase above the approval limit, the exact boundary and a discount with an unresolved policy question. Save a draft, confirm the source, approve the case and record a manual result against the approved expectation. Example policies are synthetic.
