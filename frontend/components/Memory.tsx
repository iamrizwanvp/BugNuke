"use client";
import { useEffect, useState, type FormEvent } from "react";
import type { Target, TestAccount } from "./EnvironmentSettings";
import { request, type Project } from "../lib/api";
import {
  refValue,
  parseRef,
  type CatalogItem,
  type Reference,
} from "../lib/catalog";
type Source = Reference & { kind: string };
type Entry = {
  id: string;
  revision: number;
  title: string;
  content: string;
  category: string;
  state: string;
  source: Source;
  supersedes?: Reference;
  module?: string;
  environment?: string;
  role?: string;
  steps?: string[];
  tenant?: string;
  reason?: string;
  verification?: {state:string; scope?:string; recorded_at?:string};
  evidence?: {pages:{path:string;role:string;controls:string[];links:string[]}[]};
};
export function Memory({
  project,
  catalog,
}: {
  project: Project;
  catalog: CatalogItem[];
}) {
  const [state, setState] = useState("confirmed"),
    [query, setQuery] = useState(""),
    [entries, setEntries] = useState<Entry[]>([]),
    [draft, setDraft] = useState<Entry | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [history, setHistory] = useState<Entry[]>([]);
  const [affected, setAffected] = useState<{id:string;title:string;revision:number;reason:string}[]>([]);
  const [replayEntry, setReplayEntry] = useState<Entry|null>(null);
  const [accounts,setAccounts]=useState<TestAccount[]>([]);
  const replayRoles=Array.from(new Set(replayEntry?.evidence?.pages.map(p=>p.role)??[]));
  const [runners, setRunners] = useState<{id:string;name:string}[]>([]);
  const [replaySession, setReplaySession] = useState<string|null>(null);
  const [replayStatus, setReplayStatus] = useState<{state:string;frame?:string;verification_result?:string;error?:string}|null>(null);
  const path = "/projects/" + project.id + "/memory",
    canReview = ["maintainer", "reviewer"].includes(project.role),
    canWrite = project.role !== "viewer";
  async function reload(nextState = state) {
    setAffected(await request<typeof affected>(path + "/affected-cases"));
    setEntries(
      await request<Entry[]>(
        path + "?state=" + nextState + "&q=" + encodeURIComponent(query),
      ),
    );
  }
  useEffect(() => {
    let active = true;
    request<typeof affected>(path + "/affected-cases").then(data=>{if(active)setAffected(data)}).catch(()=>{});
    request<Entry[]>(
      path + "?state=" + state + "&q=" + encodeURIComponent(query),
    )
      .then((data) => {
        if (active) setEntries(data);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [path, state, query]);
  useEffect(()=>{
    if(!replaySession)return;
    let active=true;
    const poll=async()=>{try {
      const status=await request<NonNullable<typeof replayStatus>>("/projects/"+project.id+"/ai/explorations/"+replaySession);
      if(!active)return;
      setReplayStatus(status);
      if(["complete","failed"].includes(status.state)){setReplaySession(null);await reload();}
    }catch(e){if(active){setError(e instanceof Error?e.message:"Replay unavailable");setReplaySession(null)}}};
    void poll();const timer=setInterval(()=>void poll(),2000);
    return ()=>{active=false;clearInterval(timer)};
  },[replaySession,project.id]);
  const requirements = catalog.filter(
    (c) => c.kind === "requirement" && c.approved,
  );
  function propose(previous?: Entry) {
    setError("");
    setHistory([]);
    setDraft({
      id: crypto.randomUUID(),
      revision: 0,
      title: previous?.title ?? "",
      content: previous?.content ?? "",
      category: previous?.category ?? "business_rule",
      module: previous?.module ?? "",
      environment: previous?.environment ?? "",
      role: previous?.role ?? "",
      tenant: previous?.tenant ?? "",
      steps: previous?.steps ?? [],
      state: "proposed",
      source: previous?.source ?? { kind: "requirement", id: "", revision: 1 },
      ...(previous
        ? { supersedes: { id: previous.id, revision: previous.revision } }
        : {}),
    });
  }
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!draft) return;
    setBusy(true);
    setError("");
    try {
      const { id, revision, title, content, category, source, supersedes } =
        draft;
      await request(path + "/" + id, {
        revision,
        title,
        content,
        category,
        source,
        module: draft.module ?? "",
        environment: draft.environment ?? "",
        role: draft.role ?? "",
        tenant: draft.tenant ?? "",
        steps: draft.steps ?? [],
        ...(supersedes ? { supersedes } : {}),
      });
      setDraft(null);
      setState("proposed");
      await reload("proposed");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save proposal.");
    } finally {
      setBusy(false);
    }
  }
  async function review(entry: Entry, decision: "confirmed" | "rejected") {
    setBusy(true);
    setError("");
    try {
      await request(
        path + "/" + entry.id + "/review",
        { revision: entry.revision, state: decision },
        "POST",
      );
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Review failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel full">
      <div className="panel-title">
        <h2>Project memory</h2>
        <button className="secondary" disabled={!entries.length || busy} onClick={()=>{
          const url=URL.createObjectURL(new Blob([JSON.stringify({format_version:1,project:{id:project.id,name:project.name},state,query,entries},null,2)],{type:"application/json"}));
          const link=document.createElement("a");link.href=url;link.download="project-memory.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
        }}>Export displayed memory</button>
        <button
          className="secondary"
          disabled={!canWrite || busy}
          onClick={() => propose()}
        >
          Add project knowledge
        </button>
      </div>
      <p className="hint">
        Save business rules, application structure and reusable workflows. Confirmed knowledge helps future test creation.
        Confirmation records human review. It does not mean a workflow has been replayed successfully.
      </p>
      <div className="memory-filters">
        <label>
          Memory state
          <select
            disabled={busy}
            value={state}
            onChange={(e) => {
              setState(e.target.value);
              setHistory([]);
            }}
          >
            {[
              "confirmed",
              "proposed",
              "observed",
              "rejected",
              "superseded",
              "outdated",
              "all",
            ].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label>
          Search statements
          <input
            disabled={busy}
            value={query}
            maxLength={300}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g. approval"
          />
        </label>
      </div>
      {error && <p role="status">{error}</p>}
      {!!affected.length && <div className="case-context"><h3>Cases needing memory review</h3><p>Review these dependencies before starting another run. Past results remain unchanged.</p>
        {affected.map(c=><p key={c.id}><b>{c.title} v{c.revision}</b> {c.reason}</p>)}
      </div>}
      {replayEntry && <form className="catalog-editor" onSubmit={async e=>{
        e.preventDefault();setBusy(true);setError("");const values=new FormData(e.currentTarget);
        try{const result=await request<{id:string}>(path+"/"+replayEntry.id+"/replay",{revision:replayEntry.revision,runner_id:values.get("runner"),account_id:values.get("account-0")||null,additional_accounts:replayRoles.slice(1).map((_,i)=>values.get("account-"+(i+1)))},"POST");setReplaySession(result.id);setReplayStatus({state:"queued"});setReplayEntry(null)}catch(e){setError(e instanceof Error?e.message:"Replay failed")}finally{setBusy(false)}
      }}><h3>Replay {replayEntry.title}</h3><p>Checks recorded navigation and controls. Business expectations remain separately reviewed.</p>
        <label>Paired runner<select required name="runner">{runners.map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
        {replayRoles.map((role,index)=><label key={role}>Account for {role}<select name={"account-"+index} required={replayRoles.length>1}><option value="">Without sign-in</option>{accounts.filter(a=>a.role===role&&a.credential_configured).map(a=><option key={a.id} value={a.id}>{a.role} / {a.email}</option>)}</select></label>)}
        <button className="primary" disabled={busy||!runners.length}>Start navigation replay</button><button type="button" className="secondary" onClick={()=>setReplayEntry(null)}>Cancel</button>
      </form>}
      {replayStatus && <div className="case-context"><h3>Navigation replay / {(replayStatus.verification_result||replayStatus.state).replaceAll("_"," ")}</h3>
        {replayStatus.error && <p>{replayStatus.error}</p>}
        {replayStatus.frame && <img style={{width:"100%",height:"auto"}} src={"data:image/jpeg;base64,"+replayStatus.frame} alt="Live navigation replay"/>}
        {replaySession && <button className="secondary" onClick={async()=>{try{await request("/projects/"+project.id+"/ai/explorations/"+replaySession+"/cancel",{},"POST");setReplaySession(null);setReplayStatus({state:"cancelled"})}catch(e){setError(e instanceof Error?e.message:"Could not stop replay")}}}>Stop replay</button>}
      </div>}
      {draft && (
        <form className="catalog-editor bn-form" onSubmit={save}>
          <fieldset disabled={busy} className="editor-fields bn-grid">
            <label>Knowledge type<select value={draft.category} disabled={!!draft.supersedes}
              onChange={e=>setDraft({...draft,category:e.target.value,steps:[]})}>
              <option value="business_rule">Business rule</option><option value="workflow">Workflow</option>
              <option value="application_structure">Application structure</option><option value="test_note">Test note</option>
            </select></label>
            <label>Business module<input maxLength={160} value={draft.module ?? ""} onChange={e=>setDraft({...draft,module:e.target.value})} placeholder="Sales"/></label>
            <label>Environment<select value={draft.environment ?? ""} onChange={e=>setDraft({...draft,environment:e.target.value})}>
              <option value="">All environments</option><option>QA</option><option>Staging</option><option>Sandbox</option>
            </select></label>
            <label>Tenant scope<input maxLength={160} value={draft.tenant??""} onChange={e=>setDraft({...draft,tenant:e.target.value})} placeholder="Empty means project-wide scope"/></label>
            <label>Applicable role<input maxLength={160} value={draft.role ?? ""} onChange={e=>setDraft({...draft,role:e.target.value})} placeholder="Leave empty for all roles"/></label>
            <label className="bn-wide">
              Statement title
              <input
                required
                maxLength={160}
                value={draft.title}
                onChange={(e) => setDraft({ ...draft, title: e.target.value })}
              />
            </label>
            <label className="bn-wide">
              Knowledge description
              <textarea
                aria-label="Memory business rule"
                required
                rows={3}
                maxLength={6000}
                value={draft.content}
                onChange={(e) =>
                  setDraft({ ...draft, content: e.target.value })
                }
              />
            </label>
            {draft.category === "workflow" && <label className="bn-wide">Workflow steps, one per line
              <textarea required rows={5} value={(draft.steps ?? []).join("\n")}
                onChange={e=>setDraft({...draft,steps:e.target.value.split("\n")})}/>
            </label>}
            <label className="bn-wide">
              Source requirement or retained discovery
              <select
                required
                value={draft.source.id ? refValue(draft.source) : ""}
                onChange={(e) => {
                  const ref = parseRef(e.target.value);
                  if (ref)
                    setDraft({
                      ...draft,
                      source: { ...ref, kind: "requirement" },
                    });
                }}
              >
                <option value="">Choose the rule source</option>
                {draft.source.id &&
                  !requirements.some(
                    (r) => refValue(r) === refValue(draft.source),
                  ) && (
                    <option value={refValue(draft.source)}>
                      Retained source v{draft.source.revision}
                    </option>
                  )}
                {requirements.map((r) => (
                  <option key={r.id} value={refValue(r)}>
                    {r.title} · v{r.revision}
                  </option>
                ))}
              </select>
            </label>
            <div className="case-actions bn-wide">
              <button
                type="button"
                className="secondary"
                onClick={() => setDraft(null)}
              >
                Cancel
              </button>
              <button className="primary">Save proposal</button>
            </div>
          </fieldset>
        </form>
      )}
      {!entries.length && <p className="empty">No matching memory entries.</p>}
      <div className="memory-list">
        {entries.map((entry) => (
          <article key={entry.id}>
            <div>
              <b>{entry.title}</b>
              <small>
                {entry.category} · {entry.state} · v{entry.revision}
              </small>
            </div>
            <p>{entry.content}</p>
            {entry.verification && <p>Navigation verification / {entry.verification.state.replaceAll("_"," ")}</p>}
            {entry.reason && <p>{entry.reason}</p>}
            {entry.evidence && <details><summary>Recorded discovery evidence</summary>{entry.evidence.pages.map((p,i)=><p key={i}>{p.role} / {p.path} / {p.controls.join(", ")}</p>)}</details>}
            <small>{[entry.module,entry.environment,entry.role,entry.tenant].filter(Boolean).join(" / ")}</small>
            {!!entry.steps?.length && <ol>{entry.steps.map((step,index)=><li key={index}>{step}</li>)}</ol>}
            <small className="break">
              Source {entry.source.kind} · {entry.source.id} · v
              {entry.source.revision}
            </small>
            <div className="case-actions">
              {entry.state === "proposed" && canWrite && <button className="secondary" disabled={busy} onClick={()=>setDraft(entry)}>Edit proposal</button>}
              {entry.state === "confirmed" && canReview && <button className="secondary" disabled={busy} onClick={async()=>{
                const reason=window.prompt("Why is this memory outdated?");if(!reason?.trim())return;
                setBusy(true);try{await request(path+"/"+entry.id+"/invalidate",{revision:entry.revision,reason},"POST");await reload()}catch(e){setError(e instanceof Error?e.message:"Could not mark outdated")}finally{setBusy(false)}
              }}>Mark outdated</button>}
              {entry.state === "confirmed" && entry.evidence && project.role === "maintainer" && <button className="secondary" disabled={busy||!!replaySession} onClick={async()=>{
                try{const [runnerList,targets]=await Promise.all([request<typeof runners>("/projects/"+project.id+"/runners"),request<Target[]>("/projects/"+project.id+"/environments")]);setRunners(runnerList);setAccounts(targets.find(t=>t.name===entry.environment)?.profile?.accounts??[]);setReplayEntry(entry)}catch(e){setError(e instanceof Error?e.message:"Runners unavailable")}
              }}>Replay navigation</button>}
              {entry.state === "proposed" && canReview && (
                <>
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => void review(entry, "rejected")}
                  >
                    Reject
                  </button>
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => void review(entry, "confirmed")}
                  >
                    Confirm
                  </button>
                </>
              )}
              {["confirmed","outdated"].includes(entry.state) && canWrite && (
                <button className="secondary" onClick={() => propose(entry)}>
                  Propose successor
                </button>
              )}
              <button
                className="text-link"
                onClick={async () => {
                  try {
                    setHistory(
                      await request<Entry[]>(
                        path + "/" + entry.id + "/revisions",
                      ),
                    );
                  } catch (e) {
                    setError(
                      e instanceof Error ? e.message : "History unavailable.",
                    );
                  }
                }}
              >
                History
              </button>
            </div>
          </article>
        ))}
      </div>
      {history.length > 0 && (
        <div className="case-context">
          <h2>Revision history</h2>
          {history.map((h) => (
            <div key={h.revision}>
              <b>
                v{h.revision} · {h.state}
              </b>
              <p>{h.content}</p>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
