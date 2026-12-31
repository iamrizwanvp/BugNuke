"use client";
import { useEffect, useState, type FormEvent } from "react";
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
  const path = "/projects/" + project.id + "/memory",
    canReview = ["maintainer", "reviewer"].includes(project.role),
    canWrite = project.role !== "viewer";
  async function reload(nextState = state) {
    setEntries(
      await request<Entry[]>(
        path + "?state=" + nextState + "&q=" + encodeURIComponent(query),
      ),
    );
  }
  useEffect(() => {
    let active = true;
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
              "all",
            ].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label>
          Search statements
          <input
            value={query}
            maxLength={300}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g. approval"
          />
        </label>
      </div>
      {error && <p role="status">{error}</p>}
      {draft && (
        <form className="catalog-editor" onSubmit={save}>
          <fieldset disabled={busy} className="editor-fields">
            <label>Knowledge type<select value={draft.category} disabled={!!draft.supersedes}
              onChange={e=>setDraft({...draft,category:e.target.value,steps:[]})}>
              <option value="business_rule">Business rule</option><option value="workflow">Workflow</option>
              <option value="application_structure">Application structure</option><option value="test_note">Test note</option>
            </select></label>
            <label>Business module<input maxLength={160} value={draft.module ?? ""} onChange={e=>setDraft({...draft,module:e.target.value})} placeholder="Sales"/></label>
            <label>Environment<select value={draft.environment ?? ""} onChange={e=>setDraft({...draft,environment:e.target.value})}>
              <option value="">All environments</option><option>QA</option><option>Staging</option><option>Sandbox</option>
            </select></label>
            <label>Applicable role<input maxLength={160} value={draft.role ?? ""} onChange={e=>setDraft({...draft,role:e.target.value})} placeholder="Leave empty for all roles"/></label>
            <label>
              Statement title
              <input
                required
                maxLength={160}
                value={draft.title}
                onChange={(e) => setDraft({ ...draft, title: e.target.value })}
              />
            </label>
            <label>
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
            {draft.category === "workflow" && <label>Workflow steps, one per line
              <textarea required rows={5} value={(draft.steps ?? []).join("\n")}
                onChange={e=>setDraft({...draft,steps:e.target.value.split("\n")})}/>
            </label>}
            <label>
              Approved source requirement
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
            <div className="case-actions">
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
            <small>{[entry.module,entry.environment,entry.role].filter(Boolean).join(" / ")}</small>
            {!!entry.steps?.length && <ol>{entry.steps.map((step,index)=><li key={index}>{step}</li>)}</ol>}
            <small className="break">
              Source {entry.source.kind} · {entry.source.id} · v
              {entry.source.revision}
            </small>
            <div className="case-actions">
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
              {entry.state === "confirmed" && canWrite && (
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
