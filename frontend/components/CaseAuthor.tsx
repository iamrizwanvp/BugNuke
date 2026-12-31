"use client";
import { useEffect, useState } from "react";
import { request } from "../lib/api";
import { engines, type Engine } from "../lib/workspace";
import { ReferenceSelect } from "./Catalog";
import { ClassificationFields } from "./ClassificationFields";
import type { CatalogItem } from "../lib/catalog";
import { newId, examples, type CaseSpec } from "../lib/business-cases";

export function CaseAuthor({
  roles, environment, columnNames, demo, cases, project,
  existing,
  engine,
  save,
  allowApproval = true,
  readOnly = false,
  catalog = [],
}: {
  project?: string;
  roles: string[];
  cases: CaseSpec[];
  environment: string;
  columnNames: string[];
  demo: boolean;
  existing?: CaseSpec;
  catalog?: CatalogItem[];
  allowApproval?: boolean;
  readOnly?: boolean;
  engine: Engine;
  save: (c: CaseSpec) => void;
}) {
  const [knowledge,setKnowledge]=useState<{id:string;revision:number;title:string;tenant?:string;state:string}[]>([]);
  const [memoryError,setMemoryError]=useState("");
  useEffect(()=>{let active=true;if(project&&!demo)request<typeof knowledge>("/projects/"+project+"/memory?state=confirmed").then(items=>{if(active)setKnowledge(items)}).catch(e=>{if(active)setMemoryError(e.message)});return()=>{active=false}},[project,demo]);
  const [draft, setDraft] = useState<CaseSpec>(
    () =>
      existing ?? {
        ...examples[demo ? "above" : "custom"],
        id: newId(),
        engine,
        approved: false,
      },
  );
  const [example, setExample] = useState(demo ? "above" : "custom"),
    [reviewed, setReviewed] = useState(false);
  const decision = catalog.find(item => item.order_policy && item.id === existing?.requirement_ref?.id
    && item.revision === existing?.requirement_ref?.revision);
  const columns = draft.custom_columns ?? [];
  const classified = {
    ...draft,
    business_module: draft.business_module?.trim() || undefined,
    category: draft.category?.trim() || undefined,
  };
  const names = columns.map(c => c.name.trim().toLowerCase());
  const validColumns = names.every(Boolean) && new Set(names).size === names.length;
  function updateColumns(next: typeof columns) {
    setDraft(d => ({...d, custom_columns: next.length ? next : undefined}));
    setReviewed(false);
  }
  function moveStep(index: number, offset: number) {
    const steps = [...(draft.steps ?? [])];
    const other = index + offset;
    [steps[index], steps[other]] = [steps[other], steps[index]];
    setDraft(d => ({...d, steps}));
    setReviewed(false);
  }
  const ready = validColumns &&
    [
      draft.title,
      draft.actor,
      draft.given,
      draft.when,
      draft.then,
      draft.rule,
      draft.source,
    ].every((x) => x.trim()) &&
    !draft.question.trim() &&
    (!draft.steps ||
      draft.steps.every((step) => step.action.trim() && step.expected.trim()));
  function change(key: keyof CaseSpec, value: string) {
    setDraft((d) => ({ ...d, [key]: value }));
    setReviewed(false);
  }
  const fields = [
    ["title", "Case title"],
    ["actor", "Test role"],
    ["rule", "Business rule"],
    ["source", "Rule source and revision"],
    ["given", "Starting state and test data"],
    ["when", "Business action"],
    ["then", "Expected outcome to verify"],
    ["question", "Unresolved question"],
  ] as const;
  return (
    <form className="bn-form bn-author"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready && reviewed && allowApproval)
          save({ ...classified, approved: true });
      }}
    >
      <fieldset className="editor-fields" disabled={readOnly}>
        {decision && <p className="bn-context">Calculated from {decision.title} · v{decision.revision} · {decision.source}. Revise the decision table to change the expectation.</p>}
        <fieldset disabled={!!decision}>
        <p className="bn-context">{environment} &middot; {existing?.revision ? "Revision " + existing.revision : "New draft"} &middot; {roles.length ? "Choose a saved role or enter your own." : "Enter any test role."}</p>
        <div className="bn-grid">
        {demo && !existing && (
          <label>
            Starting point
            <select
              value={example}
              onChange={(e) => {
                const k = e.target.value;
                setExample(k);
                setDraft({
                  ...examples[k],
                  id: draft.id,
                  engine: draft.engine,
                  approved: false,
                });
                setReviewed(false);
              }}
            >
              <option value="above">Above the approval limit</option>
              <option value="boundary">Exactly at the limit</option>
              <option value="unknown">Discount rule missing</option>
              <option value="custom">My own workflow</option>
            </select>
          </label>
        )}
        <label>
          Platform
          <select
            value={draft.engine}
            onChange={(e) => change("engine", e.target.value)}
          >
            {engines.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
        <label>Tenant scope<input maxLength={160} value={draft.tenant??""} onChange={e=>change("tenant",e.target.value)} /></label>
        {!demo && <details className="bn-wide"><summary>Project memory dependencies ({draft.memory_refs?.length??0})</summary>
          <p>Choose reviewed revisions for this case. Changing these links requires case review again.</p>
          {memoryError && <p role="status">{memoryError}</p>}
          {(draft.memory_refs??[]).map(ref=><div key={ref.id}><span>{knowledge.find(k=>k.id===ref.id)?.title??ref.id} / pinned v{ref.revision}</span><button type="button" className="text-link" onClick={()=>{setDraft(d=>({...d,memory_refs:d.memory_refs?.filter(r=>r.id!==ref.id)}));setReviewed(false)}}>Remove dependency</button></div>)}
          <label>Add or update reviewed memory<select value="" onChange={e=>{const item=knowledge.find(k=>k.id===e.target.value);if(item){setDraft(d=>({...d,memory_refs:[...(d.memory_refs??[]).filter(r=>r.id!==item.id),{id:item.id,revision:item.revision}]}));setReviewed(false)}}}><option value="">Choose current reviewed knowledge</option>{knowledge.filter(k=>(k.tenant??"")===(draft.tenant??"")).map(k=><option key={k.id} value={k.id}>{k.title} / v{k.revision}</option>)}</select></label>
        </details>}
        <ClassificationFields cases={cases} catalog={catalog} values={draft} onChange={change}/>
        {catalog.length > 0 && (
          <details className="bn-wide"><summary>Link requirements and automation</summary>
          <div className="bn-grid">
            {(
              [
                "module",
                "workflow",
                "requirement",
                "dataset",
                "automation",
              ] as const
            ).map((kind) => (
              <ReferenceSelect
                key={kind}
                label={"Linked " + kind}
                kind={kind}
                value={draft[(kind + "_ref") as "module_ref"]}
                items={decision ? catalog : catalog.filter(item => !item.order_policy)}
                change={(ref) => {
                  setDraft((d) => {
                    const requirement =
                      kind === "requirement"
                        ? catalog.find(
                            (item) =>
                              item.id === ref?.id &&
                              item.revision === ref.revision,
                          )
                        : undefined;
                    return {
                      ...d,
                      [kind + "_ref"]: ref,
                      ...(requirement
                        ? {
                            rule: requirement.content,
                            source: requirement.source,
                          }
                        : {}),
                    };
                  });
                  setReviewed(false);
                }}
              />
            ))}
          </div></details>
        )}
        {fields.map(([key, label]) => (
          <label key={key} className={["title","question"].includes(key) ? "bn-wide" : ""}>
            {label}
            {["rule", "given", "when", "then", "question"].includes(key) ? (
              <textarea
                aria-label={label}
                rows={2}
                maxLength={600}
                value={draft[key]}
                onChange={(e) => change(key, e.target.value)}
              />
            ) : (
              <input
                list={key === "actor" ? "bn-roles" : undefined}
                maxLength={160}
                value={draft[key]}
                onChange={(e) => change(key, e.target.value)}
              />
            )}
          </label>
        ))}
        </div>
        <datalist id="bn-roles">{roles.map(role => <option key={role} value={role}/>)}</datalist>
        <section className="step-editor">
          <b>Detailed verification steps</b>
          {(draft.steps ?? []).map((step, index) => (
            <div className="bn-grid bn-step" key={index}>
              <label>
                Actor for step {index + 1}
                <input
                  value={step.actor}
                  maxLength={160}
                  onChange={(e) => {
                    setDraft((d) => ({
                      ...d,
                      steps: d.steps?.map((s, i) =>
                        i === index ? { ...s, actor: e.target.value } : s,
                      ),
                    }));
                    setReviewed(false);
                  }}
                />
              </label>
              <label>
                Action for step {index + 1}
                <textarea
                  aria-label={"Action for step " + (index + 1)}
                  rows={2}
                  maxLength={600}
                  value={step.action}
                  onChange={(e) => {
                    setDraft((d) => ({
                      ...d,
                      steps: d.steps?.map((s, i) =>
                        i === index ? { ...s, action: e.target.value } : s,
                      ),
                    }));
                    setReviewed(false);
                  }}
                />
              </label>
              <label>
                Expected outcome for step {index + 1}
                <textarea
                  aria-label={"Expected outcome for step " + (index + 1)}
                  rows={2}
                  maxLength={600}
                  value={step.expected}
                  onChange={(e) => {
                    setDraft((d) => ({
                      ...d,
                      steps: d.steps?.map((s, i) =>
                        i === index ? { ...s, expected: e.target.value } : s,
                      ),
                    }));
                    setReviewed(false);
                  }}
                />
              </label>
              <div className="bn-actions">
              <button type="button" className="secondary" disabled={index === 0} onClick={() => moveStep(index, -1)}>Move up</button>
              <button type="button" className="secondary" disabled={index === (draft.steps?.length ?? 0) - 1} onClick={() => moveStep(index, 1)}>Move down</button>
              <button
                type="button"
                className="text-link"
                onClick={() => {
                  setDraft((d) => ({
                    ...d,
                    steps:
                      (d.steps?.length ?? 0) > 1
                        ? d.steps?.filter((_, i) => i !== index)
                        : undefined,
                  }));
                  setReviewed(false);
                }}
              >
                Remove step
              </button></div>
            </div>
          ))}
          <button
            type="button"
            className="secondary"
            disabled={(draft.steps?.length ?? 0) >= 50}
            onClick={() => {
              setDraft((d) => ({
                ...d,
                steps: d.steps
                  ? [...d.steps, { actor: d.actor, action: "", expected: "" }]
                  : [{ actor: d.actor, action: d.when, expected: d.then }],
              }));
              setReviewed(false);
            }}
          >
            Add verification step
          </button>
        </section>
        <section className="bn-columns">
          <b>Custom columns</b>
          <datalist id="bn-column-names">{columnNames.map(name => <option key={name} value={name}/>)}</datalist>
          {columns.map((column, index) => <div className="bn-column" key={index}>
            <label>Column name
              <input maxLength={160} list="bn-column-names" placeholder="Priority" value={column.name}
                onChange={e => updateColumns(columns.map((c,i) => i === index ? {...c, name: e.target.value} : c))}/>
            </label>
            <label>Value
              <input maxLength={600} placeholder="High" value={column.value}
                onChange={e => updateColumns(columns.map((c,i) => i === index ? {...c, value: e.target.value} : c))}/>
            </label>
            <button type="button" className="text-link" onClick={() => updateColumns(columns.filter((_,i) => i !== index))}>Remove column</button>
          </div>)}
          {!validColumns && <p role="alert">Give each column a unique name.</p>}
          <button type="button" className="secondary" disabled={columns.length >= 50}
            onClick={() => updateColumns([...columns, {name:"", value:""}])}>Add column</button>
        </section>
        </fieldset>
        <p className="hint" role="status">
          {draft.question.trim()
            ? "Needs clarification. Save this draft and confirm the rule with the workflow owner."
            : ready
              ? "Review the source, test data and expected outcome together."
              : "Fill in the workflow, rule source and expected outcome to approve."}
        </p>
        <label className="review-confirm">
          <input
            type="checkbox"
            checked={reviewed}
            disabled={!ready || !allowApproval}
            onChange={(e) => setReviewed(e.target.checked)}
          />
          I confirmed the expected outcome against the cited rule.
        </label>
        <div className="bn-actions bn-save">
          <button
            className="secondary"
            type="button"
            disabled={!!decision || !draft.title.trim() || !validColumns}
            onClick={() => save({ ...classified, approved: false })}
          >
            Save draft
          </button>
          <button
            className="primary"
            disabled={!ready || !reviewed || !allowApproval}
          >
            Approve case
          </button>
        </div>
      </fieldset>
    </form>
  );
}
