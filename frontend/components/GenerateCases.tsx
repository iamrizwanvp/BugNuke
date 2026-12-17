"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Sparkles, ArrowRight, BookOpenCheck, MonitorPlay } from "lucide-react";
import { request } from "../lib/api";
import type { CaseSpec } from "../lib/business-cases";
import { refValue, parseRef, type CatalogItem } from "../lib/catalog";
import { engines, type Engine, type Environment } from "../lib/workspace";
import type { Target } from "./EnvironmentSettings";

type Runner = {id:string; name:string; capabilities:string[]; revoked_at:string|null; last_seen:string|null};
type Page = {controls:string[]; links:string[]; followed?:string};
type Exploration = {state:string; pages:Page[]; error?:string};
type Preview = {
  observations?: Page[];
  navigation_units?: number;
  cases: CaseSpec[];
  provider: string;
  model: string;
  policy_revision: number;
  rule_count: number;
  input_units: number;
  output_units: number;
};

type Props = {
  canExplore: boolean;
  project: string;
  name: string;
  target?: Target;
  environment: Environment;
  engine: Engine;
  catalog: CatalogItem[];
  settings: () => void;
  onSaved: (draft: CaseSpec) => void;
  finish: (engine: Engine, count: number) => void;
  setSaving: (value: boolean) => void;
};

export function GenerateCases({project, name, target, environment, engine, catalog, settings, onSaved, finish, setSaving, canExplore}: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<Preview>();
  const [selected, setSelected] = useState<string[]>([]);
  const [saved, setSaved] = useState<string[]>([]);
  const roles = Array.from(new Set(target?.profile?.accounts.map(a => a.role) ?? []));
  const requirements = catalog.filter(item => item.kind === "requirement" && item.approved);
  const path = "/projects/" + project;
  const [module, setModule] = useState<string>(engine);
  const [explore, setExplore] = useState(false);
  const [runners, setRunners] = useState<Runner[]>([]);
  const [account, setAccount] = useState("");
  const [role, setRole] = useState(roles[0] ?? "");
  const [progress, setProgress] = useState("");
  const active = useRef<AbortController | null>(null);
  const accounts = target?.profile?.accounts ?? [];
  useEffect(() => () => active.current?.abort(), []);
  useEffect(() => {
    if (!explore || busy || preview) return;
    let stopped = false;
    async function refresh() {
      try {
        const list = await request<Runner[]>(path + "/runners");
        if (!stopped) setRunners(list.filter(r => !r.revoked_at && r.capabilities.includes("playwright_mcp")
          && r.last_seen && Date.parse(r.last_seen) > Date.now() - 45000));
      } catch {
        if (!stopped) setError("Could not load runners. Check your connection.");
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 5000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [path, explore, busy, preview]);
  useEffect(() => {
    if (preview) document.querySelector(".bn-preview h3")?.scrollIntoView({block:"nearest"});
  }, [preview]);

  async function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!target || busy) return;
    const values = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    const controller = new AbortController();
    active.current = controller;
    let session = "";
    try {
      const draft = {
        environment, environment_revision: target.revision,
        feature: values.get("feature"), engine: values.get("engine"),
        instructions: values.get("instructions"), role,
        count: Number(values.get("count")), requirement: parseRef(String(values.get("requirement") || "")),
      };
      let exploration_id: string | undefined;
      if (explore) {
        setProgress("Waiting for the paired runner…");
        const started = await request<{id:string}>(path + "/ai/explorations", {
          runner_id: values.get("runner"), account_id: account || null, draft,
        }, "POST");
        exploration_id = started.id;
        session = path + "/ai/explorations/" + started.id;
        while (!controller.signal.aborted) {
          await new Promise(resolve => setTimeout(resolve, 1200));
          if (controller.signal.aborted) return;
          const status = await request<Exploration>(session);
          if (status.state === "failed") throw new Error(status.error || "Exploration stopped.");
          if (status.state === "complete") break;
          if (status.state === "running") setProgress("Exploring in Chromium · " + status.pages.length + " of up to 3 pages inspected");
        }
        if (controller.signal.aborted) return;
        setProgress("");
      }
      const result = await request<Preview>(path + "/ai/case-drafts", {...draft, exploration_id}, "POST");
      session = "";
      if (controller.signal.aborted) return;
      setPreview(result);
      setSelected(result.cases.map(c => c.id));
      setSaved([]);
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Could not generate drafts. Retry with the same instructions.");
    } finally {
      if (session) await request(session + "/cancel", {}, "POST").catch(() => undefined);
      setProgress("");
      active.current = null;
      setBusy(false);
    }
  }

  async function saveSelected() {
    if (!preview || busy || !selected.length) return;
    setError("");
    setBusy(true);
    setSaving(true);
    try {
      for (const draft of preview.cases.filter(c => selected.includes(c.id))) {
        const {id, ...definition} = draft;
        const stored = await request<CaseSpec>(path + "/cases/" + id, {...definition, approved:false});
        onSaved(stored);
        setSaved(ids => [...ids, id]);
        setSelected(ids => ids.filter(value => value !== id));
      }
      finish(preview.cases[0].engine, saved.length + selected.length);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Check the connection and retry saving the remaining drafts.");
    } finally {
      setBusy(false);
      setSaving(false);
    }
  }

  return <div className="bn-generation bn-form" aria-busy={busy}>
    <div className="bn-scope"><Sparkles size={18}/><strong>{name}</strong><span>{environment}</span></div>
    {!target ? <div className="bn-actions">
      <p>Set up an application for {environment} before generating cases.</p>
      <button className="secondary" onClick={settings}>Open settings</button>
    </div> : <>
      <form hidden={!!preview} onSubmit={generate}>
        <fieldset disabled={busy} className="bn-grid">
          <label>Testing module
            <select name="engine" value={module} onChange={e => { setModule(e.target.value); setExplore(false); setAccount(""); }}>{engines.map(e => <option key={e}>{e}</option>)}</select>
          </label>
          <label>Test role
            <input name="role" required maxLength={160} list="draft-roles" value={role} readOnly={!!account} onChange={e => setRole(e.target.value)} placeholder="Choose or enter a role"/>
            <datalist id="draft-roles">{roles.map(role => <option key={role} value={role}/>)}</datalist>
          </label>
          <label>Feature or workflow
            <input name="feature" required maxLength={160} placeholder="Sales order approval"/>
          </label>
          <label>Number of cases
            <select name="count" defaultValue={3}>{[1,2,3,4,5].map(n => <option key={n}>{n}</option>)}</select>
          </label>
          {!!requirements.length && <label className="bn-wide">Approved requirement (optional)
            <select name="requirement"><option value="">Use confirmed project rules</option>
              {requirements.map(r => <option key={r.id} value={refValue(r)}>{r.title} · v{r.revision}</option>)}
            </select>
          </label>}
          <label className="bn-wide">What should the AI cover?
            <textarea name="instructions" required rows={4} maxLength={2000} placeholder="Check orders below, at and above the approval limit. Include one case for a user without approval rights."/>
          </label>
          {canExplore && module === "Web UI" && <div className="bn-explore bn-wide">
            <label className="bn-check"><input type="checkbox" checked={explore} onChange={e => { setExplore(e.target.checked); setAccount(""); }}/>
              <MonitorPlay size={18} aria-hidden/>Explore with Playwright
            </label>
            {explore && <>
              <p>Chromium opens {target.base_url} on the selected runner. The model can read visible labels and choose up to two approved links. Use synthetic data only.</p>
              {runners.length ? <div className="bn-grid">
                <label>Paired runner<select name="runner" required defaultValue="">
                  <option value="" disabled>Choose a runner</option>
                  {runners.map(r => <option value={r.id} key={r.id}>{r.name}</option>)}
                </select></label>
                <label>Sign in as<select value={account} onChange={e => {
                  setAccount(e.target.value);
                  const selected = accounts.find(a => a.id === e.target.value);
                  if (selected) setRole(selected.role);
                }}>
                  <option value="">No sign-in</option>
                  {accounts.filter(a => a.credential_configured).map(a => <option key={a.id} value={a.id}>{a.role} · {a.email}</option>)}
                </select></label>
              </div> : <p role="status">Waiting for a runner. Start <code>python -m runner.explore</code> on the paired computer with the approved origin and paths.</p>}
              {account && <p>The runner will receive this test account’s credentials for sign-in. The model receives the role only.</p>}
            </>}
          </div>}
          <p className="bn-wide">The BUGNUKE model receives your instructions, selected role, project description and reviewed rules. Leave passwords and keys out of these fields.</p>
          <div className="bn-actions bn-wide">
            <button type="submit" disabled={explore && !runners.length} className="primary"><Sparkles size={16}/>{busy ? (progress ? "Exploring…" : "Generating…") : explore ? "Explore and generate" : "Generate drafts"}</button>
          </div>
        </fieldset>
        {progress && <div className="bn-actions"><p role="status">{progress}</p>
          <button type="button" className="secondary" onClick={() => active.current?.abort()}>Stop exploration</button></div>}
      </form>
      {preview && <section className="bn-preview">
        <h3>Review {preview.cases.length} suggested {preview.cases.length === 1 ? "case" : "cases"}</h3>
        {!!preview.observations?.length && <details className="bn-explore">
          <summary>Browser observations · {preview.observations.length} {preview.observations.length === 1 ? "page" : "pages"}</summary>
          {preview.observations.map((p, i) => <p key={i}><strong>Page {i + 1}</strong> · {[...p.controls, ...p.links].join(" · ")}</p>)}
          {preview.observations.some(p => p.followed) && <p><strong>Suggested memory note</strong> · {account ? role : "The browser"} followed {preview.observations.map(p => p.followed).filter(Boolean).join(" → ")} to reach {preview.observations.at(-1)?.controls[0] || "the last page"}.</p>}
          <p>Verify these labels before adding them to project memory. No test has run.</p>
        </details>}
        <p>{preview.provider} · {preview.model} · Policy v{preview.policy_revision} · {preview.input_units + preview.output_units + (preview.navigation_units ?? 0)} units</p>
        <p><BookOpenCheck size={16}/> {preview.rule_count === 1 ? "1 reviewed rule supplied." : preview.rule_count ? preview.rule_count + " reviewed rules supplied." : "No reviewed rules available."} Confirm expectations before approval.</p>
        {preview.cases.map(c => <article key={c.id}>
          <label className="bn-check">
            <input type="checkbox" checked={selected.includes(c.id) || saved.includes(c.id)} disabled={busy || saved.includes(c.id)}
              onChange={e => setSelected(e.target.checked ? [...selected,c.id] : selected.filter(id => id !== c.id))}/>
            {c.title}
          </label>
          <p>{c.actor} · {c.engine} · {saved.includes(c.id) ? "Saved" : c.question ? "Needs clarification" : "Ready for review"}</p>
          <p><b>{c.question ? "Proposed outcome" : "Expected outcome"}</b> {c.then || "To be confirmed"}</p>
          {c.question && <p className="bn-question">{c.question}</p>}
          <details><summary>Steps and rule source</summary>
            <p>{c.given}</p><p>{c.when}</p>
            <ol>{c.steps?.map((step,i) => <li key={i}>{step.action} <ArrowRight size={13}/> {step.expected}</li>)}</ol>
            <p>{c.rule}</p><p>{c.source || "A reviewer must supply the rule source."}</p>
          </details>
        </article>)}
        <div className="bn-actions">
          <button className="secondary" disabled={busy} onClick={() => {setPreview(undefined); setError("");}}>Edit instructions</button>
          <button className="primary" disabled={busy || !selected.length} onClick={saveSelected}>
            {busy ? "Saving…" : "Save selected drafts (" + selected.length + ")"}
          </button>
        </div>
      </section>}
      {error && <div className="bn-actions"><p role="alert">{error}</p>
        {!preview && <button className="secondary" onClick={settings}>Open settings</button>}
      </div>}
    </>}
  </div>;
}
