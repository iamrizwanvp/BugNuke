import { ChevronDown, CornerDownRight, HelpCircle } from "lucide-react";
import type { CaseSpec } from "../lib/business-cases";

const column = (item:CaseSpec, name:string) => item.custom_columns?.find(col => col.name === name)?.value;

export function DraftReview({cases, saved, selected, recent, busy, select, matches}: {
  cases:CaseSpec[]; saved:string[]; selected:string[]; recent:string[]; busy:boolean;
  select:(ids:string[])=>void; matches:(item:CaseSpec, prior:CaseSpec[]) => CaseSpec | undefined;
}) {
  const groups = new Map<string, CaseSpec[]>();
  for (const item of cases) {
    const scenario = column(item,"Scenario") || item.category || column(item,"Feature") || "Suggested cases";
    const group = groups.get(scenario) ?? [];
    group.push(item);
    groups.set(scenario,group);
  }
  const available = cases.filter(c => !saved.includes(c.id));
  return <div className="bn-drafts">
    <div className="bn-guide-row">
      <span>{selected.length} selected across {groups.size} {groups.size === 1 ? "scenario" : "scenarios"}</span>
      {!!available.length && <button type="button" className="secondary" disabled={busy}
        onClick={() => select(selected.length === available.length ? [] : available.map(c => c.id))}>
        {selected.length === available.length ? "Clear selection" : "Select all"}</button>}
    </div>
    {Array.from(groups, ([scenario,items]) => <details key={scenario} open className="bn-scenario">
      <summary><ChevronDown size={16}/>{scenario} <small>{items.length}</small></summary>
      {items.map(c => {
        const match = matches(c,cases.slice(0,cases.indexOf(c)));
        const priority = column(c,"Priority");
        return <article key={c.id}>
          <label className="bn-check">
            <input type="checkbox" checked={selected.includes(c.id) || saved.includes(c.id)} disabled={busy || saved.includes(c.id)}
              onChange={() => select(selected.includes(c.id) ? selected.filter(id => id !== c.id) : [...selected,c.id])}/>
            {c.title}
          </label>
          <div className="bn-draft-tags">
            {priority && <span data-risk={priority}>{priority} priority</span>}
            {c.business_module && <span>{c.business_module}</span>}
            {c.category && <span>{c.category}</span>}
            <span className="bn-status" data-question={!!c.question}>{c.question ? "Needs clarification" : "Review source"}</span>
            {saved.includes(c.id) ? <span className="bn-status" data-approved="true">Saved</span> :
              recent.includes(c.id) && <span className="bn-status" data-approved="true">New</span>}
          </div>
          {match && <p className="bn-question">Possible duplicate of “{match.title}”. Select only if the scenario differs.</p>}
          {c.question && <p className="bn-question"><HelpCircle size={15} aria-hidden/> {c.question}</p>}
          <details className="bn-case-detail" open={cases.length === 1 || undefined}>
            <summary>Review steps ({c.steps?.length ?? 0}) and expected results</summary>
            <p><b>Description</b> · {c.actor} · {c.engine} · {c.when}</p>
            <p><b>Preconditions</b> · {c.given}</p>
            <ol>{c.steps?.map((step,i) => <li key={i}>{c.steps?.some(s=>s.actor!==c.actor) && <strong>{step.actor} · </strong>}{step.action}
              <p><CornerDownRight aria-hidden size={14}/> <b>Expected</b> · {step.expected || "Needs confirmation"}</p>
            </li>)}</ol>
            <p><b>Expected outcome</b> · {c.then || "Awaiting a reviewed rule"}</p>
            {c.rule && <blockquote>{c.rule}<cite>{c.source}</cite></blockquote>}
            {column(c,"Based on") && <p>Based on {column(c,"Based on")}</p>}
          </details>
        </article>;
      })}
    </details>)}
  </div>;
}
