"use client";
import { useState } from "react";
import { engines, type Engine } from "../lib/workspace";
import { ReferenceSelect } from "./Catalog";
import type { CatalogItem } from "../lib/catalog";
import { examples, type CaseSpec } from "../lib/business-cases";

export function CaseAuthor({
  existing,
  engine,
  save,
  allowApproval = true,
  readOnly = false,
  catalog = [],
}: {
  existing?: CaseSpec;
  catalog?: CatalogItem[];
  allowApproval?: boolean;
  readOnly?: boolean;
  engine: Engine;
  save: (c: CaseSpec) => void;
}) {
  const newId = () =>
    globalThis.crypto?.randomUUID?.() ??
    "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
      const r = (Math.random() * 16) | 0;
      const v = c === "x" ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
  const [draft, setDraft] = useState<CaseSpec>(
    () =>
      existing ?? {
        ...examples.above,
        id: newId(),
        engine,
        approved: false,
      },
  );
  const [example, setExample] = useState("above"),
    [reviewed, setReviewed] = useState(false);
  const ready =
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
    ["actor", "Who performs the action?"],
    ["rule", "Business rule"],
    ["source", "Rule source and revision"],
    ["given", "Starting state and test data"],
    ["when", "Business action"],
    ["then", "Expected outcome to verify"],
    ["question", "Unresolved question"],
  ] as const;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (ready && reviewed && allowApproval)
          save({ ...draft, approved: true });
      }}
    >
      <fieldset className="editor-fields" disabled={readOnly}>
        <p className="hint">
          Start from a sample ERP policy or enter your own. Confirm the expected
          business outcome before approving the case.
        </p>
        {!existing && (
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
          Testing module
          <select
            value={draft.engine}
            onChange={(e) => change("engine", e.target.value)}
          >
            {engines.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
        {catalog.length > 0 && (
          <div>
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
                items={catalog}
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
          </div>
        )}
        {fields.map(([key, label]) => (
          <label key={key}>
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
                maxLength={160}
                value={draft[key]}
                onChange={(e) => change(key, e.target.value)}
              />
            )}
          </label>
        ))}
        <section className="step-editor">
          <b>Detailed verification steps</b>
          {(draft.steps ?? []).map((step, index) => (
            <div className="case-context" key={index}>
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
              </button>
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
        <div className="case-actions">
          <button
            className="secondary"
            type="button"
            disabled={!draft.title.trim()}
            onClick={() => save({ ...draft, approved: false })}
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
