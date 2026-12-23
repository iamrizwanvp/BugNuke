"use client";
import { useState, type FormEvent } from "react";
import { request, type Project } from "../lib/api";
import { engines } from "../lib/workspace";
import {
  refValue,
  parseRef,
  type CatalogKind,
  type CatalogItem,
  type Reference,
} from "../lib/catalog";
import { PolicyEditor } from "./OrderDecisions";
import { newId, type CaseSpec } from "../lib/business-cases";

const kinds: CatalogKind[] = [
  "module",
  "workflow",
  "requirement",
  "dataset",
  "suite",
  "automation",
];
export function ReferenceSelect({
  label,
  kind,
  value,
  items,
  change,
}: {
  label: string;
  kind: CatalogKind;
  value?: Reference;
  items: CatalogItem[];
  change: (ref: Reference | undefined) => void;
}) {
  const choices = items.filter((i) => i.kind === kind && i.approved);
  const current = refValue(value);
  return (
    <label>
      {label}
      <select
        value={current}
        onChange={(e) => change(parseRef(e.target.value))}
      >
        <option value="">Choose an approved {kind}</option>
        {current && !choices.some((c) => refValue(c) === current) && (
          <option value={current}>
            Retained revision {value?.revision} · {value?.id}
          </option>
        )}
        {choices.map((c) => (
          <option key={c.id} value={refValue(c)}>
            {c.title} · v{c.revision}
          </option>
        ))}
      </select>
    </label>
  );
}
export function Catalog({
  project,
  items,
  cases,
  reload,
}: {
  project: Project;
  items: CatalogItem[];
  cases: CaseSpec[];
  reload: () => Promise<void>;
}) {
  const [draft, setDraft] = useState<CatalogItem | null>(null),
    [rows, setRows] = useState("[]"),
    [message, setMessage] = useState(""),
    [busy, setBusy] = useState(false),
    [preview, setPreview] = useState("");
  const writable = project.role !== "viewer",
    approver = ["maintainer", "reviewer"].includes(project.role);
  const path = "/projects/" + project.id;
  function create() {
    setMessage("");
    setPreview("");
    setRows("[]");
    setDraft({
      id: newId(),
      revision: 0,
      kind: "module",
      title: "",
      content: "",
      source: "",
      approved: false,
    });
  }
  async function edit(item: CatalogItem) {
    setMessage("");
    setBusy(true);
    setPreview("");
    setRows(JSON.stringify(item.rows ?? [], null, 2));
    try {
      const source =
        item.kind === "automation"
          ? await request<{ code: string }>(
              path +
                "/catalog/" +
                item.id +
                "/source?revision=" +
                item.revision,
            )
          : {};
      setDraft({
        ...item,
        ...source,
        approved: item.order_policy || (writable && !approver) ? false : item.approved,
      });
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not open entry.");
    } finally {
      setBusy(false);
    }
  }
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!draft) return;
    setBusy(true);
    setMessage("");
    try {
      const payload = {
        kind: draft.kind,
        title: draft.title,
        content: draft.content,
        source: draft.source,
        revision: draft.revision,
        approved: draft.approved,
        ...(draft.kind === "workflow" ? { module_ref: draft.module_ref } : {}),
        ...(draft.kind === "requirement"
          ? { workflow_ref: draft.workflow_ref, order_policy: draft.order_policy }
          : {}),
        ...(draft.kind === "dataset" ? { rows: JSON.parse(rows) } : {}),
        ...(draft.kind === "suite" ? { case_refs: draft.case_refs ?? [] } : {}),
        ...(draft.kind === "automation"
          ? { engine: draft.engine ?? "API", code: draft.code ?? "" }
          : {}),
      };
      await request(path + "/catalog/" + draft.id, payload);
      await reload();
      setDraft(null);
      setMessage("Revision saved.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not save revision.");
    } finally {
      setBusy(false);
    }
  }
  function change<K extends keyof CatalogItem>(key: K, value: CatalogItem[K]) {
    setDraft((d) => (d ? { ...d, [key]: value } : d));
  }
  return (
    <section className="panel full">
      <div className="panel-title">
        <h2>Project catalog</h2>
        <button
          className="secondary"
          disabled={!writable || busy}
          onClick={create}
        >
          Create entry
        </button>
      </div>
      <p className="hint">
        Link modules, workflow rules, test data and reviewed automation to exact
        case revisions.
      </p>
      {message && <p role="status">{message}</p>}
      {draft ? (
        <form className="catalog-editor" onSubmit={save}>
          <button
            type="button"
            className="text-link"
            onClick={() => setDraft(null)}
          >
            Back to catalog
          </button>
          <fieldset className="editor-fields" disabled={busy || !writable}>
            <label>
              Entry type
              <select
                value={draft.kind}
                disabled={draft.revision > 0}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    kind: e.target.value as CatalogKind,
                    approved: false,
                    order_policy: undefined,
                    module_ref: undefined,
                    workflow_ref: undefined,
                    case_refs: [],
                  })
                }
              >
                {kinds.map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </label>
            <label>
              Title
              <input
                required
                maxLength={160}
                value={draft.title}
                onChange={(e) => change("title", e.target.value)}
              />
            </label>
            {draft.kind === "requirement" && <PolicyEditor policy={draft.order_policy}
              update={order_policy => setDraft({...draft, order_policy, approved:false})}/>}
            {!draft.order_policy && <label>
              Rule or description
              <textarea
                aria-label="Rule or description"
                rows={3}
                maxLength={6000}
                value={draft.content}
                onChange={(e) => change("content", e.target.value)}
              />
            </label>}
            <label>
              Source and revision
              <input
                required={!!draft.order_policy && draft.approved}
                maxLength={1000}
                value={draft.source}
                onChange={(e) => change("source", e.target.value)}
              />
            </label>
            {draft.kind === "workflow" && (
              <ReferenceSelect
                label="Module"
                kind="module"
                value={draft.module_ref}
                items={items}
                change={(r) => change("module_ref", r)}
              />
            )}
            {draft.kind === "requirement" && (
              <ReferenceSelect
                label="Workflow"
                kind="workflow"
                value={draft.workflow_ref}
                items={items}
                change={(r) => change("workflow_ref", r)}
              />
            )}
            {draft.kind === "dataset" && (
              <label>
                Synthetic data rows (JSON)
                <textarea
                  aria-label="Synthetic data rows (JSON)"
                  rows={5}
                  value={rows}
                  onChange={(e) => setRows(e.target.value)}
                />
                <small>
                  Use a list of objects with string values, such as [{"{"}
                  "order":"QA-1","total":"50001.00"{"}"}].
                </small>
              </label>
            )}
            {draft.kind === "automation" && (
              <>
                <label>
                  Engine
                  <select
                    value={draft.engine ?? "API"}
                    onChange={(e) => change("engine", e.target.value)}
                  >
                    {engines.map((e) => (
                      <option key={e}>{e}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Automation source
                  <textarea
                    aria-label="Automation source"
                    rows={8}
                    maxLength={65536}
                    value={draft.code ?? ""}
                    onChange={(e) => change("code", e.target.value)}
                  />
                </label>
                <small>
                  Review and retain this source revision before binding it to a
                  case.
                </small>
              </>
            )}
            {draft.kind === "suite" && (
              <div>
                <b>Approved case revisions</b>
                {cases
                  .filter((c) => c.approved)
                  .map((c) => (
                    <label className="review-confirm" key={c.id}>
                      <input
                        type="checkbox"
                        checked={
                          draft.case_refs?.some(
                            (r) => r.id === c.id && r.revision === c.revision,
                          ) ?? false
                        }
                        onChange={(e) =>
                          change(
                            "case_refs",
                            e.target.checked
                              ? [
                                  ...(draft.case_refs ?? []),
                                  { id: c.id, revision: c.revision! },
                                ]
                              : (draft.case_refs ?? []).filter(
                                  (r) =>
                                    r.id !== c.id || r.revision !== c.revision,
                                ),
                          )
                        }
                      />
                      {c.title} · v{c.revision}
                    </label>
                  ))}
                {(draft.case_refs ?? [])
                  .filter(
                    (r) =>
                      !cases.some(
                        (c) => c.id === r.id && c.revision === r.revision,
                      ),
                  )
                  .map((r) => (
                    <p key={refValue(r)}>
                      Pinned older case · {r.id} v{r.revision}
                    </p>
                  ))}
              </div>
            )}
            <label className="review-confirm">
              <input
                type="checkbox"
                checked={draft.approved}
                disabled={!approver}
                onChange={(e) => change("approved", e.target.checked)}
              />
              I reviewed and approve this exact revision.
            </label>
            <div className="case-actions">
              <button
                className="secondary"
                type="button"
                onClick={() => setDraft(null)}
              >
                Close
              </button>
              <button className="primary">Save revision</button>
            </div>
          </fieldset>
        </form>
      ) : (
        <div className="library">
          {items.some(i => i.order_policy && i.approved) && <p className="hint">Open Test repository → Order decisions to review boundaries and save drafts.</p>}
          {items.map((item) => (
            <div className="suite" key={item.id}>
              <button
                className="catalog-item"
                onClick={() => void edit(item)}
                disabled={busy}
              >
                <b>{item.title}</b>
                <small>
                  {item.kind} · v{item.revision} ·{" "}
                  {item.approved ? "Approved" : "Draft"}
                </small>
              </button>
              {item.kind === "suite" && item.approved && (
                <button
                  className="secondary"
                  onClick={async () => {
                    try {
                      setPreview(
                        JSON.stringify(
                          await request(
                            path +
                              "/suites/" +
                              item.id +
                              "/preview?revision=" +
                              item.revision,
                          ),
                          null,
                          2,
                        ),
                      );
                    } catch (e) {
                      setMessage(
                        e instanceof Error ? e.message : "Preview unavailable.",
                      );
                    }
                  }}
                >
                  Preview
                </button>
              )}
            </div>
          ))}
        </div>
      )}
      {preview && (
        <pre className="manifest" tabIndex={0}>
          {preview}
        </pre>
      )}
    </section>
  );
}
