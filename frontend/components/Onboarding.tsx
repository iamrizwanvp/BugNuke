"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Check, ChevronRight, Globe2, Braces, Gauge, Smartphone, Server, Sparkles } from "lucide-react";
import { request, type Session } from "../lib/api";

type Environment = { name: string; revision: number; base_url: string; credential_configured: boolean };
type Capability = { id: string; name: string; tool: string; icon: typeof Globe2; state: string };
const capabilities: Capability[] = [
  { id: "web", name: "Web UI testing", tool: "Playwright", icon: Globe2, state: "Runner required" },
  { id: "api", name: "API testing", tool: "HTTPX + pytest", icon: Braces, state: "Available after setup" },
  { id: "performance", name: "Performance testing", tool: "Apache JMeter", icon: Gauge, state: "Controlled execution" },
  { id: "android", name: "Android testing", tool: "Appium + UiAutomator2", icon: Smartphone, state: "Device runner required" },
];

export function Onboarding({ session, projectId, done }: { session: Session; projectId: string; done: () => void }) {
  const [step, setStep] = useState(0), [selected, setSelected] = useState(["web", "api"]), [environment, setEnvironment] = useState<Environment | null>(null), [busy, setBusy] = useState(false), [message, setMessage] = useState("");
  const path = "/projects/" + encodeURIComponent(projectId) + "/environments";
  useEffect(() => { request<Environment[]>(path).then((items) => setEnvironment(items.find((item) => item.name === "QA") ?? items.find((item) => item.name === "Staging") ?? items[0] ?? null)).catch(() => undefined); }, [path]);
  const toggle = (id: string) => setSelected((items) => items.includes(id) ? items.filter((item) => item !== id) : [...items, id]);
  async function saveEnvironment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setMessage("");
    const data = new FormData(event.currentTarget);
    try {
      const saved = await request<Environment>(path, { name: String(data.get("name")), revision: environment?.revision ?? 0, base_url: String(data.get("base_url")), ...(String(data.get("credential") ?? "") ? { credential: String(data.get("credential")) } : {}) });
      setEnvironment(saved); setMessage(`${saved.name} environment saved securely.`); setStep(4);
    } catch (error) { setMessage(error instanceof Error ? error.message : "Environment could not be saved."); } finally { setBusy(false); }
  }
  const checks = ["Project created", environment !== null ? `${environment.name} environment configured` : "Environment needs setup", selected.length ? `${selected.length} testing capabilities selected` : "Select a testing capability", "Runner connection can be added from Settings", "Ready to create the first reviewed test case"];
  return <main className="onboarding-shell">
    <section className="onboarding-card">
      <div className="onboarding-kicker"><Sparkles size={15}/> Guided project setup <span>Step {Math.min(step + 1, 5)} of 5</span></div>
      <div className="onboarding-progress"><i style={{ width: `${((step + 1) / 5) * 100}%` }}/></div>
      {step === 0 && <div className="onboarding-page"><h1>Set up {session.projects.find((item) => item.id === projectId)?.name ?? "your project"}</h1><p>We’ll prepare the workspace in a few short steps. Technical runner details stay behind the scenes until they are needed.</p><div className="onboarding-summary"><Server size={21}/><span><b>{session.projects.find((item) => item.id === projectId)?.organization ?? "Your organization"}</b><small>Private QA workspace · Maintainer access</small></span><Check size={18}/></div><button className="primary" onClick={() => setStep(1)}>Choose testing capabilities <ChevronRight size={16}/></button></div>}
      {step === 1 && <div className="onboarding-page"><h1>What do you want to test?</h1><p>Select the capabilities you need now. You can add more later.</p><div className="capability-grid">{capabilities.map(({ id, name, tool, icon: Icon, state }) => <button key={id} className={selected.includes(id) ? "capability selected" : "capability"} onClick={() => toggle(id)}><span className="capability-icon"><Icon size={19}/></span><span><b>{name}</b><small>{tool}</small><em>{state}</em></span>{selected.includes(id) && <Check size={17}/>}</button>)}</div><div className="onboarding-actions"><button className="secondary" onClick={() => setStep(0)}>Back</button><button className="primary" disabled={!selected.length} onClick={() => setStep(2)}>Configure environment <ChevronRight size={16}/></button></div></div>}
      {step === 2 && <div className="onboarding-page"><h1>Connect a safe test environment</h1><p>Credentials are encrypted and referenced by the environment. They are never placed in test cases or reports.</p><form onSubmit={saveEnvironment}><label>Environment<select name="name" defaultValue={environment?.name ?? "QA"}><option>QA</option><option>Staging</option><option>Sandbox</option></select></label><label>Application base URL<input name="base_url" type="url" required defaultValue={environment?.base_url ?? ""} placeholder="https://qa.example.com"/></label><label>Credential reference or value<input name="credential" type="password" autoComplete="off" placeholder="Optional; stored encrypted"/></label>{message && <p className="hint" role="status">{message}</p>}<div className="onboarding-actions"><button type="button" className="secondary" onClick={() => setStep(1)}>Back</button><button className="primary" disabled={busy}>{busy ? "Saving…" : "Save environment"} <ChevronRight size={16}/></button></div></form></div>}
      {step === 3 && <div className="onboarding-page"><h1>Connect your execution runner</h1><p>Runners perform browser, API, load and mobile work. Add one now or continue and connect it from Settings.</p><div className="runner-choice"><Server size={22}/><span><b>Linux or Windows runner</b><small>Pair with a one-time code and verify its heartbeat.</small></span><span className="planned-badge">Setup next</span></div><div className="onboarding-actions"><button className="secondary" onClick={() => setStep(2)}>Back</button><button className="primary" onClick={() => setStep(4)}>Continue to readiness <ChevronRight size={16}/></button></div></div>}
      {step === 4 && <div className="onboarding-page"><h1>Your workspace is ready for the first case</h1><p>Review the checklist, then go directly to the permanent test repository.</p><div className="readiness-list">{checks.map((check, index) => <div key={check}><span className={index < 2 || index === 4 ? "check-on" : "check-next"}>{index < 2 || index === 4 ? <Check size={14}/> : index + 1}</span><span>{check}</span></div>)}</div><div className="onboarding-actions"><button className="secondary" onClick={() => setStep(3)}>Runner setup</button><button className="primary" onClick={done}>Create the first test case <ChevronRight size={16}/></button></div></div>}
    </section>
  </main>;
}
