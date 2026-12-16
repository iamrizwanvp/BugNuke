"use client";
import { useEffect, useState, type FormEvent } from "react";
import { Sparkles, ArrowRight, BookOpenCheck } from "lucide-react";
import { request } from "../lib/api";
import type { CaseSpec } from "../lib/business-cases";
import { refValue, parseRef, type CatalogItem } from "../lib/catalog";
import { engines, type Engine, type Environment } from "../lib/workspace";
import type { Target } from "./EnvironmentSettings";

type Preview = {
  cases: CaseSpec[];
  provider: string;
  model: string;
  policy_revision: number;
  rule_count: number;
  input_units: number;
  output_units: number;
};

type Props = {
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

export function GenerateCases({project, name, target, environment, engine, catalog, settings, onSaved, finish, setSaving}: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<Preview>();
  const [selected, setSelected] = useState<string[]>([]);
  const [saved, setSaved] = useState<string[]>([]);
  const roles = Array.from(new Set(target?.profile?.accounts.map(a => a.role) ?? []));
  const requirements = catalog.filter(item => item.kind === "requirement" && item.approved);
  const path = "/projects/" + project;
  useEffect(() => {
    if (preview) document.querySelector(".bn-preview h3")?.scrollIntoView({block:"nearest"});
  }, [preview]);

  async function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!target || busy) return;
    const values = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    try {
      const result = await request<Preview>(path + "/ai/case-drafts", {
        environment, environment_revision: target.revision,
        feature: values.get("feature"), engine: values.get("engine"),
        instructions: values.get("instructions"), role: values.get("role"),
        count: Number(values.get("count")), requirement: parseRef(String(values.get("requirement") || "")),
      }, "POST");
      setPreview(result);
      setSelected(result.cases.map(c => c.id));
      setSaved([]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not generate drafts. Retry with the same instructions.");
    } finally {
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
            <select name="engine" defaultValue={engine}>{engines.map(e => <option key={e}>{e}</option>)}</select>
          </label>
          <label>Test role
            <input name="role" required maxLength={160} list="draft-roles" defaultValue={roles[0]} placeholder="Choose or enter a role"/>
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
          <p className="bn-wide">The BUGNUKE model receives your instructions, selected role, project description and reviewed rules. Leave passwords and keys out of these fields.</p>
          <div className="bn-actions bn-wide">
            <button type="submit" className="primary"><Sparkles size={16}/>{busy ? "Generating…" : "Generate drafts"}</button>
          </div>
        </fieldset>
      </form>
      {preview && <section className="bn-preview">
        <h3>Review {preview.cases.length} suggested {preview.cases.length === 1 ? "case" : "cases"}</h3>
        <p>{preview.provider} · {preview.model} · Policy v{preview.policy_revision} · {preview.input_units + preview.output_units} units</p>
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
