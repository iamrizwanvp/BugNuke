import type { CaseSpec } from "./business-cases";
import type { Run } from "./workspace";

export type Project = {
  id: string;
  name: string;
  organization_id: string;
  organization: string;
  role: "maintainer" | "reviewer" | "author" | "viewer";
};
export type Session = {
  user: { name: string; email: string };
  csrf: string;
  projects: Project[];
};
let csrf = "";
let project = "";
export function selectProject(id: string) {
  project = id;
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function request<T>(
  path: string,
  body?: unknown,
  method?: string,
): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    method: method ?? (body === undefined ? "GET" : "PUT"),
    headers:
      body === undefined
        ? {}
        : { "Content-Type": "application/json", "x-csrf-token": csrf },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    const detail = problem?.detail;
    if (response.status === 401 && typeof window !== "undefined")
      window.dispatchEvent(new Event("bugnuke:session-expired"));
    throw new ApiError(
      response.status,
      typeof detail === "string"
        ? detail
        : (detail?.[0]?.msg ?? "BugNuke could not complete this request."),
    );
  }
  return response.json();
}
export async function loadSession() {
  const value = await request<Session>("/auth/session");
  csrf = value.csrf;
  return value;
}
export async function signIn(
  email: string,
  password: string,
  name?: string,
  organization?: string,
) {
  const value = await request<{ csrf: string }>(
    name ? "/auth/register" : "/auth/login",
    { email, password, ...(name ? { name, organization } : {}) },
    "POST",
  );
  csrf = value.csrf;
  return loadSession();
}
export async function signOut() {
  await request("/auth/logout", {}, "POST");
  csrf = "";
  project = "";
}
function scope() {
  if (!project) throw new Error("Choose a project.");
  return "/projects/" + encodeURIComponent(project);
}
export const loadWorkspace = () =>
  request<{ cases: CaseSpec[]; runs: Run[] }>(scope() + "/workspace");
export function saveCase({ id, ...definition }: CaseSpec) {
  return request<CaseSpec>(
    scope() + "/cases/" + encodeURIComponent(id),
    definition,
  );
}
export function saveManualRun(run: Run) {
  const spec = run.businessCase;
  if (!spec?.revision) throw new Error("Choose an approved case revision.");
  const check = run.checks[0];
  return request<Run>(
    scope() + "/manual-runs/" + encodeURIComponent(run.id.slice(4)),
    {
      case_id: spec.id,
      revision: spec.revision,
      environment: run.environment,
      build: run.build,
      observed: spec.steps?.length ? "Step outcomes recorded" : check.actual,
      passed: run.checks.every((c) => c.passed),
      checks: spec.steps?.length
        ? run.checks.map((c) => ({ observed: c.actual, passed: c.passed }))
        : undefined,
      preview_token: run.preview_token,
    },
  );
}

export async function uploadEvidence(path: string, file: File) {
  const response = await fetch("/api/v1" + path, {
    method: "PUT",
    body: file,
    headers: { "Content-Type": file.type, "x-csrf-token": csrf },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(
      typeof error?.detail === "string"
        ? error.detail
        : "Evidence upload failed.",
    );
  }
  return response.json();
}
