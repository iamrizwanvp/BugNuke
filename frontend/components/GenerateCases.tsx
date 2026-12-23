"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Sparkles, ArrowRight, BookOpenCheck, MonitorPlay, CircleHelp, Layers, Plus, History, FileText, Trash2 } from "lucide-react";
import { ClassificationFields } from "./ClassificationFields";
import { request } from "../lib/api";
import type { CaseSpec } from "../lib/business-cases";
import { refValue, parseRef, type CatalogItem } from "../lib/catalog";
import { engines, type Engine, type Environment } from "../lib/workspace";
import type { Target } from "./EnvironmentSettings";

type Runner = {id:string; name:string; capabilities:string[]; revoked_at:string|null; last_seen:string|null};
type Page = {controls:string[]; links:string[]; followed?:string};
type Exploration = {state:string; pages:Page[]; error?:string; expires_at:string};
type Rule = {source:string; rule:string};
type Scope = {
  draft: {
    environment: Environment; environment_revision: number; feature: string;
    engine: string; instructions: string; role: string; count: number;
    business_module?: string; category?: string; keep_session?: boolean; requirement_text?: string;
    requirement?: ReturnType<typeof parseRef>; exploration_id?: string;
  };
  pages: Page[];
  expires?: string;
  rules: Rule[];
};
const normalize = (value:string) => value.trim().toLowerCase().replace(/\s+/g, " ");
function sameScenario(a:CaseSpec, b:CaseSpec) {
  return a.engine === b.engine && normalize(a.actor) === normalize(b.actor) &&
    normalize(a.given) === normalize(b.given) && normalize(a.when) === normalize(b.when) &&
    normalize(a.then) === normalize(b.then);
}
function possibleDuplicate(a:CaseSpec, b:CaseSpec) {
  return sameScenario(a,b) || (a.engine === b.engine && normalize(a.actor) === normalize(b.actor) &&
    normalize(a.title) === normalize(b.title));
}
function repeatedDraft(a:CaseSpec, b:CaseSpec) {
  return sameScenario(a,b) && a.source === b.source && a.question === b.question &&
    JSON.stringify(a.steps) === JSON.stringify(b.steps);
}
function toggle<T>(values:T[], value:T) {
  return values.includes(value) ? values.filter(v => v !== value) : [...values, value];
}
type SessionKey = {id: string; version: number};
type HistoryRow = SessionKey & {feature: string; environment: Environment; updated_at: string};
type SavedSession = SessionKey & {brief: Scope["draft"]; sources: string[]; batches: Preview[]};
type Preview = {
  session?: SessionKey;
  focus?: string;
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
  existing: CaseSpec[];
  settings: () => void;
  onSaved: (draft: CaseSpec) => void;
  finish: (engine: Engine, count: number) => void;
  setSaving: (value: boolean) => void;
};

export function GenerateCases({project, name, target, environment, engine, catalog, existing, settings, onSaved, finish, setSaving, canExplore}: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [scope, setScope] = useState<Scope>();
  const [sources, setSources] = useState<string[]>([]);
  const [pageIds, setPageIds] = useState<number[]>([]);
  const [focus, setFocus] = useState("");
  const [batches, setBatches] = useState<Preview[]>([]);
  const [feedback, setFeedback] = useState("");
  const [recent, setRecent] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const cases = batches.flatMap(batch => batch.cases);
  const preview = batches[0];
  const sessionPath = useRef("");
  const heading = useRef<HTMLHeadingElement>(null);
  const matches = (item:CaseSpec, earlier:CaseSpec[]) =>
    existing.find(c => c.id !== item.id && possibleDuplicate(item,c)) ??
    earlier.find(c => possibleDuplicate(item,c));
  const units = batches.reduce((sum, batch) => sum + batch.input_units +
    batch.output_units + (batch.navigation_units ?? 0), 0);
  const [selected, setSelected] = useState<string[]>([]);
  const [saved, setSaved] = useState<string[]>([]);
  const roles = Array.from(new Set(target?.profile?.accounts.map(a => a.role) ?? []));
  const requirements = catalog.filter(item => item.kind === "requirement" && item.approved && !item.order_policy);
  const path = "/projects/" + project;
  const historyPath = path + "/ai/authoring-sessions";
  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [historyError, setHistoryError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState("");
  const [resumeFrom, setResumeFrom] = useState<SavedSession>();
  const [retained, setRetained] = useState<SessionKey>();
  const [documentText, setDocumentText] = useState("");
  const [fileError, setFileError] = useState("");
  const [keep, setKeep] = useState(true);
  const [module, setModule] = useState<string>(engine);
  const [explore, setExplore] = useState(false);
  const [runners, setRunners] = useState<Runner[]>([]);
  const [account, setAccount] = useState("");
  const [role, setRole] = useState(roles[0] ?? "");
  const [progress, setProgress] = useState("");
  const [livePages, setLivePages] = useState<Page[]>([]);
  const active = useRef<AbortController | null>(null);
  const accounts = target?.profile?.accounts ?? [];
  function cancelSession() {
    const session = sessionPath.current;
    sessionPath.current = "";
    if (session) void request(session + "/cancel", {}, "POST").catch(() => undefined);
  }
  useEffect(() => () => { active.current?.abort(); cancelSession(); }, []);
  useEffect(() => {
    if (scope) return;
    let current = true;
    request<HistoryRow[]>(historyPath).then(rows => {
      if (current) {
        setHistory(rows.filter(entry => entry.environment === environment));
        setHistoryError("");
      }
    }).catch(() => { if (current) setHistoryError("Session history is unavailable."); });
    return () => { current = false; };
  }, [historyPath, environment, scope]);
  useEffect(() => {
    if (!explore || busy || scope) return;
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
  }, [path, explore, busy, scope]);
  useEffect(() => {
    if (heading.current) {
      heading.current.focus({preventScroll:true});
      heading.current.closest("dialog")?.scrollTo(0,0);
    }
  }, [scope, preview, !!progress]);

  async function readRequirement(file: File) {
    setFileError("");
    if (!/\.(md|txt)$/i.test(file.name) || file.size > 48000) {
      setFileError("Choose UTF-8 text or Markdown with up to 12,000 characters.");
      return;
    }
    setBusy(true);
    try {
      const content = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer()).trim();
      if (!content || content.includes("\0") || content.length > 12000) {
        setFileError("Use a nonempty text excerpt of up to 12,000 characters.");
      } else setDocumentText(content);
    } catch { setFileError("Could not read this file. Choose a UTF-8 text file."); }
    finally { setBusy(false); }
  }

  async function removeSession(entry: HistoryRow) {
    setBusy(true);
    try {
      await request(historyPath + "/" + entry.id + "?version=" + entry.version, {}, "DELETE");
      setHistory(rows => rows.filter(row => row.id !== entry.id));
      setConfirmDelete(""); setHistoryError("");
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : "Could not delete this session.");
    } finally { setBusy(false); }
  }

  async function resume(id: string) {
    setBusy(true); setHistoryError("");
    try {
      const session = await request<SavedSession>(historyPath + "/" + id);
      const {brief, batches, sources} = session;
      const prior: CaseSpec[] = [];
      const restored = batches.map(batch => {
        const cases = batch.cases.filter(item => {
          if (prior.some(c => repeatedDraft(c,item))) return false;
          prior.push(item);
          return true;
        });
        return {...batch, cases};
      });
      const inLibrary = new Set(existing.map(c => c.id));
      setSaved(prior.filter(c => inLibrary.has(c.id)).map(c => c.id));
      setSelected(prior.filter((c,i) => !inLibrary.has(c.id) && !matches(c,prior.slice(0,i))).map(c => c.id));
      setResumeFrom(session); setRetained({id, version:session.version});
      setRole(brief.role); setModule(brief.engine); setSources(sources); setKeep(true);
      setDocumentText(brief.requirement_text ?? ""); setFileError("");
      setFocus(batches[0]?.focus ?? ""); setExplore(false); setAccount("");
      setScope({draft:{...brief,keep_session:true}, rules:[], pages:[]});
      setBatches(restored); setConfirmDelete(""); setError("");
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : "Could not resume this session.");
    } finally { setBusy(false); }
  }

  async function prepare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!target || busy) return;
    const values = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    const controller = new AbortController();
    active.current = controller;
    let ready = false;
    try {
      const draft: Scope["draft"] = {
        environment, environment_revision: target.revision,
        business_module: String(values.get("business_module") || "").trim() || undefined,
        category: String(values.get("category") || "").trim() || undefined,
        keep_session: keep, requirement_text: documentText.trim(),
        feature: String(values.get("feature")).trim(), engine: module,
        instructions: String(values.get("instructions")).trim(), role: role.trim(),
        count: Number(values.get("count")), requirement: parseRef(String(values.get("requirement") || "")),
      };
      const {rules} = await request<{rules: Rule[]}>(path + "/ai/draft-context", draft, "POST");
      if (controller.signal.aborted) return;
      let pages: Page[] = [];
      let expires: string | undefined;
      if (explore) {
        setProgress("Waiting for the paired runner…");
        const started = await request<{id:string}>(path + "/ai/explorations", {
          runner_id: values.get("runner"), account_id: account || null, draft,
        }, "POST");
        draft.exploration_id = started.id;
        sessionPath.current = path + "/ai/explorations/" + started.id;
        while (!controller.signal.aborted) {
          await new Promise(resolve => setTimeout(resolve, 1200));
          if (controller.signal.aborted) return;
          const status = await request<Exploration>(sessionPath.current);
          if (controller.signal.aborted) return;
          setLivePages(status.pages);
          if (status.state === "failed") throw new Error(status.error || "Exploration stopped.");
          if (status.state === "complete") {
            pages = status.pages;
            expires = status.expires_at;
            break;
          }
          if (status.state === "running") setProgress("Exploring in Chromium · " + status.pages.length + " of up to 3 pages inspected");
        }
        if (controller.signal.aborted) return;
        setProgress("");
      }
      setScope({draft, rules, pages, expires});
      setSources(rules.map(r => r.source));
      setPageIds(pages.map((_,i) => i));
      ready = true;
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Could not review the scope.");
    } finally {
      if (!ready) cancelSession();
      setLivePages([]);
      setProgress("");
      active.current = null;
      setBusy(false);
    }
  }

  function edit() {
    cancelSession();
    setRetained(undefined);
    setScope(undefined);
    setBatches([]);
    setSaved([]);
    setSelected([]);
    setRecent([]);
    setMessage("");
    setFeedback("");
    setError("");
  }

  async function generate() {
    if (!scope || busy) return;
    setError("");
    setMessage("");
    setBusy(true);
    const controller = new AbortController();
    active.current = controller;
    try {
      const result = await request<Preview>(path + "/ai/case-drafts", {
        ...scope.draft,
        session_id: retained?.id, session_version: retained?.version,
        exploration_id: preview ? undefined : scope.draft.exploration_id,
        review: {
          sources,
          pages: preview ? [] : pageIds.slice().sort((a,b) => a-b),
          focus: preview ? feedback.trim() : focus.trim(),
          previous_titles: cases.slice(-20).map(c => c.title),
        },
      }, "POST");
      sessionPath.current = "";
      if (controller.signal.aborted) return;
      setRetained(result.session);
      const added = result.cases.filter((item,index,all) =>
        !cases.some(c => repeatedDraft(c,item)) && !all.slice(0,index).some(c => repeatedDraft(c,item)));
      const unique = added.filter((item,i) => !matches(item, [...cases,...added.slice(0,i)]));
      setBatches(prev => [...prev, {...result, cases:added, focus: preview ? feedback.trim() : focus.trim()}]);
      setSelected(ids => [...ids, ...unique.map(item => item.id)]);
      setRecent(preview ? added.map(item => item.id) : []);
      if (preview) {
        setMessage(added.length ? `Added ${added.length} new ${added.length === 1 ? "case" : "cases"}.`
          : "No new cases in this batch. Try a different condition.");
        if (added.length) setFeedback("");
      }
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Could not generate drafts.");
    } finally {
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
      for (const draft of cases.filter(c => selected.includes(c.id))) {
        const {id, ...definition} = draft;
        const stored = await request<CaseSpec>(path + "/cases/" + id, {...definition, approved:false});
        onSaved(stored);
        setSaved(ids => [...ids, id]);
        setSelected(ids => ids.filter(value => value !== id));
      }
      finish(cases[0].engine, selected.length);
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
      <div className="bn-studio">
      <aside className="bn-history">
        {progress ? <>
          <h3 ref={heading} tabIndex={-1}><MonitorPlay size={18} aria-hidden/>Runner activity</h3>
          <p>{progress}</p>
          {livePages.map((page,i) => <div key={i} className="bn-live-step">
            <strong>Page {i + 1}</strong>
            <p>{page.controls.join(" · ") || "No control labels found"}</p>
            {page.followed && <p>Followed {page.followed}</p>}
          </div>)}
          <p>Filtered labels from the visible browser on your runner.</p>
          <button className="secondary" type="button" onClick={() => active.current?.abort()}>Stop exploration</button>
        </> : !scope ? <>
          <h3><History size={18} aria-hidden/>Your sessions</h3>
          {historyError && <p role="alert">{historyError}</p>}
          {!history.length && !historyError && <p>Generate drafts to start a private session in {environment}. Return here to review or extend it.</p>}
          <div className="bn-session-list">
          {history.map(entry => <div key={entry.id}>
            {confirmDelete === entry.id ? <>
              <p>Delete “{entry.feature}” from history? Saved cases stay in the repository.</p>
              <button disabled={busy} onClick={() => setConfirmDelete("")}>Cancel</button>
              <button disabled={busy} onClick={() => void removeSession(entry)}>Delete</button>
            </> : <>
              <button disabled={busy} aria-label={"Resume " + entry.feature} onClick={() => void resume(entry.id)}>
                <strong>{entry.feature}</strong>
                <small>{new Date(entry.updated_at).toLocaleDateString()} · {entry.version} {entry.version === 1 ? "batch" : "batches"}</small>
              </button>
              <button disabled={busy} aria-label={"Delete session " + entry.feature} onClick={() => setConfirmDelete(entry.id)}>
                <Trash2 size={16}/>
              </button>
            </>}
          </div>)}
          </div>
        </> : <>
          <h3><Layers size={18} aria-hidden/>Session brief</h3>
          <strong>{scope.draft.feature}</strong>
          <p>{[scope.draft.business_module,scope.draft.category,role,module].filter(Boolean).join(" · ")}</p>
          {preview && <details><summary>View instructions</summary><p>{scope.draft.instructions}</p>
            {batches.map((b,i) => b.focus && <p key={i}>Batch {i+1} · {b.focus}</p>)}</details>}
          {scope.draft.requirement_text && <details><summary>Unreviewed requirement</summary>
            <p>{scope.draft.requirement_text}</p></details>}
          {retained && <p><History size={15} aria-hidden/> Saved privately · {retained.version} {retained.version === 1 ? "batch" : "batches"}</p>}
          {resumeFrom && preview && <p>Resumed from history. Browser pages and login sessions expire separately.</p>}
        </>}
      </aside>
      <div className="bn-studio-main">
      <ol className="bn-stages" aria-label="Case creation">
        {["Brief", "Scope", "Drafts"].map((label,i) =>
          <li key={label} aria-current={i === (preview ? 2 : scope ? 1 : 0) ? "step" : undefined}>{label}</li>)}
      </ol>
      <form key={resumeFrom?.id ?? "new"} hidden={!!scope} onSubmit={prepare}>
        <fieldset disabled={busy} className="bn-grid">
          <label>Platform
            <select name="engine" value={module} onChange={e => { setModule(e.target.value); setExplore(false); setAccount(""); }}>{engines.map(e => <option key={e}>{e}</option>)}</select>
          </label>
          <label>Test role
            <input name="role" required maxLength={160} list="draft-roles" value={role} readOnly={!!account} onChange={e => setRole(e.target.value)} placeholder="Choose or enter a role"/>
            <datalist id="draft-roles">{roles.map(role => <option key={role} value={role}/>)}</datalist>
          </label>
          <label>Feature or workflow
            <input name="feature" required maxLength={160} placeholder="Sales order approval" defaultValue={resumeFrom?.brief.feature}/>
          </label>
          <label>Cases per batch
            <select name="count" defaultValue={resumeFrom?.brief.count ?? 3}>{[1,2,3,4,5].map(n => <option key={n}>{n}</option>)}</select>
          </label>
          <ClassificationFields cases={existing} catalog={catalog} values={resumeFrom?.brief}/>
          {!!requirements.length && <label className="bn-wide">Approved requirement (optional)
            <select name="requirement" defaultValue={refValue(resumeFrom?.brief.requirement)}><option value="">Use confirmed project rules</option>
              {requirements.map(r => <option key={r.id} value={refValue(r)}>{r.title} · v{r.revision}</option>)}
            </select>
          </label>}
          <label className="bn-wide">What should the AI cover?
            <textarea name="instructions" required rows={3} maxLength={2000} defaultValue={resumeFrom?.brief.instructions} placeholder="Check orders below, at and above the approval limit. Include one case for a user without approval rights."/>
          </label>
          <details className="bn-wide bn-document" open={!!documentText || undefined}>
            <summary><FileText size={16} aria-hidden/> Add requirements {documentText && "· " + documentText.length.toLocaleString() + " characters"}</summary>
            <p>Import text or Markdown from a PRD. Remove sensitive information before reviewing scope. This helps plan coverage. Expected outcomes still require reviewed rules.</p>
            <input type="file" accept=".txt,.md" aria-label="Import requirements file" onChange={e => {
              const file = e.target.files?.[0]; e.target.value = "";
              if (file) void readRequirement(file);
            }}/>
            {fileError && <p role="alert">{fileError}</p>}
            <label>Requirement excerpt<textarea maxLength={12000} rows={4} value={documentText}
              placeholder="Paste up to 12,000 characters" onChange={e => setDocumentText(e.target.value)}/></label>
          </details>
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
          <div className="bn-wide bn-history-control">
            <label className="bn-check"><input type="checkbox" checked={keep} onChange={e => setKeep(e.target.checked)}/>
              Keep this brief and generated drafts in my private history</label>
            <p>The AI receives your brief, role, project description and selected context. Leave passwords and keys out.</p>
          </div>
          <div className="bn-actions bn-wide">
            <button type="submit" disabled={explore && !runners.length} className="primary"><Sparkles size={16}/>{busy ? (progress ? "Exploring…" : "Loading…") : explore ? "Explore and review" : "Review scope"}</button>
          </div>
        </fieldset>
        {progress && <p role="status">{progress}</p>}
      </form>
      {scope && !preview && <section className="bn-review">
        <h3 tabIndex={-1} ref={heading}>Review scope</h3>
        <p>{scope.draft.instructions}</p>
        <fieldset disabled={busy}>
          {scope.pages.length > 0 && <>
            <h4><MonitorPlay size={17} aria-hidden/> Browser observations</h4>
            <p>Include only relevant pages in the draft request. Labels describe navigation only.
              {scope.expires && <> Generate by {new Date(scope.expires).toLocaleTimeString()} or explore again.</>}</p>
            {scope.pages.map((page,i) => <label className="bn-pick" key={i}>
              <input type="checkbox" checked={pageIds.includes(i)} onChange={() => setPageIds(toggle(pageIds,i))}/>
              <span><strong>Page {i+1}</strong>{page.followed && <> · Followed {page.followed}</>}
                <small>{[...page.controls,...page.links].join(" · ")}</small></span>
            </label>)}
          </>}
          <h4><BookOpenCheck size={17} aria-hidden/> Reviewed rules</h4>
          {scope.rules.map(r => <label className="bn-pick" key={r.source}>
            <input type="checkbox" checked={sources.includes(r.source)} onChange={() => setSources(toggle(sources,r.source))}/>
            <span>{r.rule}<small>{r.source}</small></span>
          </label>)}
          {!sources.length && <p className="bn-warning"><CircleHelp size={17} aria-hidden/>
            {scope.rules.length ? "No rules selected." : "No matching rule found."} Drafts will keep an open question and leave outcomes blank. You can link an approved requirement in the brief.</p>}
          <label>Additional focus (optional)
            <textarea rows={2} maxLength={600} value={focus} onChange={e=>setFocus(e.target.value)}
              placeholder="Check the exact limit. Ask whether tax counts toward it."/>
          </label>
          <div className="bn-actions">
            <button className="secondary" onClick={edit}>Edit brief</button>
            <button className="primary" onClick={generate}><Sparkles size={16}/>{busy ? "Generating…" : "Generate drafts"}</button>
          </div>
        </fieldset>
      </section>}
      {preview && <section className="bn-preview">
        <h3 ref={heading} tabIndex={-1}>Review {cases.length} suggested {cases.length === 1 ? "case" : "cases"}</h3>
        <div className="bn-draft-stats">
          <span><BookOpenCheck size={16} aria-hidden/>{cases.filter(c => c.source).length} with a source</span>
          <span><CircleHelp size={16} aria-hidden/>Open questions · {cases.filter(c => c.question).length}</span>
          <span><Layers size={16} aria-hidden/>{units} units</span>
        </div>
        <details className="bn-explore">
          <summary>Sources and model usage</summary>
          {batches.map((b,i) => <p key={i}>Batch {i+1} · {b.provider} · {b.model} · Policy v{b.policy_revision} · {b.rule_count} {b.rule_count === 1 ? "rule" : "rules"} · {b.input_units+b.output_units+(b.navigation_units??0)} units</p>)}
          {preview.observations?.map((p,i) => <p key={i}><b>Included page</b> · {[...p.controls,...p.links].join(" · ")}</p>)}
          {preview.observations?.some(p => p.followed) && <p><strong>Suggested memory note</strong> · {account ? role : "The browser"} followed {preview.observations.map(p => p.followed).filter(Boolean).join(" → ")} to reach {preview.observations.at(-1)?.controls[0] || "the last page"}.</p>}
          <p>Confirm each step and expected result against the cited clause before approval. No test has run.</p>
        </details>
        {cases.map((c,i) => {
          const match = matches(c, cases.slice(0,i));
          return <article key={c.id}>
          <label className="bn-check">
            <input type="checkbox" checked={selected.includes(c.id) || saved.includes(c.id)} disabled={busy || saved.includes(c.id)}
              onChange={() => setSelected(toggle(selected,c.id))}/>
            {c.title}
          </label>
          <div className="bn-draft-tags">
            {c.business_module && <span>{c.business_module}</span>}
            {c.category && <span>{c.category}</span>}
            <span className="bn-status" data-question={!!c.question}>{c.question ? "Needs clarification" : "Review source"}</span>
            {saved.includes(c.id) ? <span className="bn-status" data-approved="true">Saved</span> :
              recent.includes(c.id) && <span className="bn-status" data-approved="true">New</span>}
          </div>
          {match && <p className="bn-question">Possible duplicate of “{match.title}”. Select only if the scenario differs.</p>}
          <p><b>Given</b> {c.given}</p><p><b>When</b> {c.when}</p>
          <p><b>Expected outcome</b> {c.then || "Awaiting a reviewed rule"}</p>
          {c.question && <p className="bn-question">{c.question}</p>}
          {c.rule && <blockquote>{c.rule}<cite>{c.source}</cite></blockquote>}
          <details><summary>Review steps ({c.steps?.length})</summary>
            <ol>{c.steps?.map((step,i) => <li key={i}>{step.action} <ArrowRight aria-hidden size={13}/> {step.expected || "Needs confirmation"}</li>)}</ol>
          </details>
        </article>;
        })}
        {scope?.draft.environment_revision !== target.revision ?
          <p className="bn-warning">This environment has changed. Review a new scope before adding scenarios.</p> :
          <details className="bn-more">
          <summary>Add more scenarios</summary>
          <p>Keep these drafts and use your brief, selected rules and up to 20 recent draft titles. Browser observations are used only for the first batch.</p>
          <label>What’s missing?
            <textarea disabled={busy} rows={2} maxLength={600} placeholder="Add cases for cancellations after partial delivery."
              value={feedback} onChange={e => setFeedback(e.target.value)}/>
          </label>
          <button className="secondary" disabled={busy || !feedback.trim()} onClick={generate}><Plus size={16}/>Add scenarios</button>
        </details>}
        {message && <p role="status">{message}</p>}
        <div className="bn-actions">
          <button className="secondary" disabled={busy} onClick={edit}>Edit instructions</button>
          <button className="primary" disabled={busy || !selected.length} onClick={saveSelected}>
            {busy ? "Working…" : "Save selected drafts (" + selected.length + ")"}
          </button>
        </div>
      </section>}
      {error && <div className="bn-actions"><p role="alert">{error}</p>
        {!preview && <button className="secondary" onClick={settings}>Open settings</button>}
      </div>}
      </div>
      </div>
    </>}
  </div>;
}
