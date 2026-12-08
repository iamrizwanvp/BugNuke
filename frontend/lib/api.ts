import type { CaseSpec } from "./business-cases";
import type { Run } from "./workspace";

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    method: body === undefined ? "GET" : "PUT",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    const detail = problem?.detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : (detail?.[0]?.msg ?? "BugNuke could not complete this request."),
    );
  }
  return response.json();
}
export const loadWorkspace = () =>
  request<{ cases: CaseSpec[]; runs: Run[] }>("/workspace");
export function saveCase({ id, ...definition }: CaseSpec) {
  return request<CaseSpec>("/cases/" + encodeURIComponent(id), definition);
}
export function saveManualRun(run: Run) {
  const spec = run.businessCase;
  if (!spec?.revision) throw new Error("Select an approved case revision.");
  const check = run.checks[0];
  return request<Run>("/manual-runs/" + encodeURIComponent(run.id.slice(4)), {
    case_id: spec.id,
    revision: spec.revision,
    environment: run.environment,
    build: run.build,
    observed: check.actual,
    passed: check.passed,
  });
}
