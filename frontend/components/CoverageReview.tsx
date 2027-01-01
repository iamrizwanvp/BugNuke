import { useState } from "react";
import { ArrowRight, CircleHelp, ListChecks } from "lucide-react";

type Check = { id:number; part:string; sentence:string; source:string };
type Gap = { index:number; actor:string; goal:string; checks:number[]; uses?:number };
type Answer = { index:number; actor:string; decision:"manual"|"exclude"; detail:string };
export type Answers = {plan_id:string; answers:Answer[]};
export type Plan = {
  plan_id:string; gaps:Gap[]; checks:Check[];
  cases:{title:string; steps:{actor:string; action?:string; gap?:number; page?:number}[]}[];
};
export type Coverage = {checks:Check[]; steps:{
  actor:string; checks:number[]; status:"observed"|"manual"|"excluded"|"visited"|"guidance"; page?:number;
  case?:string; step?:number; reason?:string;
}[]};

export function CoverageReview({plan,roles,expires,busy,onResume,onEdit}:{
  plan:Plan; roles:string[]; expires:string; busy:boolean;
  onResume:(response:Answers)=>void; onEdit:()=>void;
}) {
  const [answers,setAnswers] = useState<Answer[]>(() => plan.gaps.map(g => ({
    index:g.index, actor:g.actor || (roles.length===1 ? roles[0] : ""), decision:"manual", detail:"",
  })));
  const count = answers.filter(a=>a.actor && a.detail.trim()).length;
  const change = (index:number, update:Partial<Answer>) =>
    setAnswers(prev=>prev.map(a=>a.index===index ? {...a,...update} : a));
  return <form className="bn-clarify" onSubmit={event=>{
    event.preventDefault();
    if(!busy && count===answers.length) onResume({plan_id:plan.plan_id,answers});
  }}>
    <p>Some steps need your input. Describe the missing action or explain why it’s outside this test. Manual steps still need review.</p>
    <p>Resume by {new Date(expires).toLocaleTimeString()}. Keep account details out of your answers.</p>
    <details>
      <summary>View proposed steps</summary>
      {plan.cases.map((c,i)=><div key={i}><b>{c.title}</b>
        <ol>{c.steps.map((s,j)=><li key={j}>{s.actor} · {s.action || "See question " + ((s.gap ?? 0)+1)}</li>)}</ol>
      </div>)}
    </details>
    <fieldset disabled={busy}>
      {plan.gaps.map((gap,i)=>{
        const answer = answers[i];
        const parts = plan.checks.filter(c=>gap.checks.includes(c.id));
        const manual = answer.decision==="manual";
        return <section key={i} className="bn-gap" aria-label={"Question "+(i+1)}>
          <h4><CircleHelp size={17} aria-hidden/> {i+1} · {gap.actor || "Workflow"}</h4>
          <strong>{gap.goal}</strong>
          {gap.uses && <p>This answer applies to {gap.uses} proposed steps.</p>}
          {parts.map(p=><p key={p.id}>{p.source.startsWith("Requirement ") ? "Requirement" : p.source} · {p.part}</p>)}
          {!gap.actor && roles.length>1 && <label>Who handles this step?
            <select required value={answer.actor} onChange={e=>change(i,{actor:e.target.value})}>
              <option value="">Choose a role</option>{roles.map(r=><option key={r}>{r}</option>)}
            </select>
          </label>}
          <label>{manual ? "Where and how should this be done?" : "Why is this outside the test?"}
            <textarea required rows={2} maxLength={600} value={answer.detail}
              placeholder={manual ? "Give the page, control and action" : "Explain the exclusion"}
              onChange={e=>change(i,{detail:e.target.value})}/>
          </label>
          <label className="bn-check"><input type="checkbox" checked={!manual}
            onChange={e=>change(i,{decision:e.target.checked ? "exclude" : "manual",detail:""})}/>
            Exclude from this test</label>
        </section>;
      })}
      <div className="bn-actions">
        <button type="button" className="secondary" onClick={onEdit}>Edit brief</button>
        <button className="primary" disabled={count!==answers.length}>
          {busy ? "Resuming…" : "Resume generation"} · {count}/{answers.length}<ArrowRight size={16}/>
        </button>
      </div>
    </fieldset>
  </form>;
}

export function CoverageDetails({coverage}:{coverage:Coverage}) {
  const manual = coverage.steps.filter(s=>s.status==="manual").length;
  const excluded = coverage.steps.filter(s=>s.status==="excluded").length;
  return <details className="bn-evidence">
    <summary><ListChecks size={16} aria-hidden/> Step evidence · {manual} manual · {excluded} excluded</summary>
    <p>Page numbers refer to the selected pages. These steps have not run.</p>
    {coverage.steps.map((s,i)=><div key={i}>
      <strong>{s.actor} · {s.status==="guidance" ? "Authoring guidance" : s.status==="excluded" ? "Excluded" : s.status==="visited" ? "Page visited" : s.case+" · Step "+s.step}</strong>
      {s.status!=="guidance" && <p>{s.status==="excluded" ? s.reason : s.status==="manual" ? "Manual instruction" : "Observed label on page "+s.page}</p>}
      {coverage.checks.filter(c=>s.checks.includes(c.id)).map(c=><p key={c.id}>{c.part}</p>)}
    </div>)}
  </details>;
}
