"use client";
import { useEffect, useState, type FormEvent } from "react";
import { request, type Session } from "../lib/api";

type Environment = { name: string; revision: number; base_url: string; credential_configured: boolean };

export function Onboarding({ session, projectId, done }: { session: Session; projectId: string; done: () => void }) {
  const [environment, setEnvironment] = useState<Environment | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [projectType, setProjectType] = useState("ERP");
  const path = "/projects/" + encodeURIComponent(projectId) + "/environments";
  useEffect(() => { request<Environment[]>(path).then((values) => setEnvironment(values.find((item) => item.name === "QA") ?? values[0] ?? null)).catch(() => undefined); }, [path]);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setMessage(""); const data = new FormData(event.currentTarget);
    try { const saved = await request<Environment>(path, { name: String(data.get("environment")), revision: environment?.revision ?? 0, base_url: String(data.get("base_url")), credential: String(data.get("password") || "") }); setEnvironment(saved); setMessage("Project configuration saved. Opening workspace…"); done(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Configuration could not be saved."); } finally { setBusy(false); }
  }
  const project = session.projects.find((item) => item.id === projectId);
  return <main className="onboarding-shell"><section className="onboarding-card onboarding-page"><div className="onboarding-kicker">Project configuration <span>First setup</span></div><h1>Configure {project?.name ?? "your project"}</h1><p className="hint">Add the application target and test account used by automation.</p><form onSubmit={save}><div className="onboarding-form-grid"><label>Project type<select name="type" value={projectType} onChange={(event) => setProjectType(event.target.value)}><option>ERP</option><option>Ecommerce</option><option>Banking</option><option>Custom</option></select></label><label>Environment<select name="environment" defaultValue={environment?.name ?? "QA"}><option>QA</option><option>Staging</option><option>Sandbox</option></select></label>{projectType === "Custom" && <label className="onboarding-wide">Custom project type<input name="custom_type" required placeholder="Describe your application" /></label>}<label className="onboarding-wide">Application URL<input name="base_url" type="url" required defaultValue={environment?.base_url ?? ""} placeholder="https://qa.example.com" /></label><label className="onboarding-wide">Login URL<input name="login_url" type="url" placeholder="https://qa.example.com/login" /></label><label>Test account role<input name="role" placeholder="admin or sales" /></label><label>Test account email<input name="email" type="email" placeholder="qa@example.com" /></label><label className="onboarding-wide">Test account password<input name="password" type="password" placeholder="QA password" /></label></div>{message && <p className="hint" role="status">{message}</p>}<div className="onboarding-actions"><button className="primary" disabled={busy}>{busy ? "Saving…" : "Save project configuration"}</button><button type="button" className="secondary" onClick={done}>Skip for now</button></div></form></section></main>;
}
