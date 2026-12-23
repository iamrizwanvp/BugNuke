import { useEffect, useRef, useState } from "react";
import { ChevronDown, GitBranch } from "lucide-react";
import { request } from "../lib/api";
import type { CatalogItem, OrderPolicy } from "../lib/catalog";
import type { CaseSpec } from "../lib/business-cases";

export function PolicyEditor({policy, update}: {
  policy?: OrderPolicy; update: (value?: OrderPolicy) => void;
}) {
  const [amount, setAmount] = useState(policy ? (policy.threshold_paise / 100).toFixed(2) : "");
  return <div className="bn-order-editor">
    <label className="review-confirm"><input type="checkbox" checked={!!policy}
      onChange={e => {
        setAmount("");
        update(e.target.checked ? {role:"", threshold_paise:0, equality:"Unknown",
          reserve_on_release:false, no_posting:false} : undefined);
      }}/>Use an order approval decision table</label>
    {policy && <>
      <p>Submitting a draft INR order compares the net amount before tax. This table replaces the free-text rule when saved.</p>
      <div className="bn-order-fields">
        <label>Submitting role<input required maxLength={100} value={policy.role} placeholder="Purchasing clerk"
          onChange={e => update({...policy, role:e.target.value})}/></label>
        <label>Net threshold (INR)<input required type="number" min="0.01" max="9999999999.99" step="0.01"
          value={amount} placeholder="50000.00" onChange={e => {
            setAmount(e.target.value);
            update({...policy, threshold_paise: Math.round(e.target.valueAsNumber * 100)});
          }}/></label>
        <label>At the threshold<select value={policy.equality}
          onChange={e => update({...policy, equality:e.target.value as OrderPolicy["equality"]})}>
          <option value="Unknown">Needs clarification</option>
          <option>Released</option><option>Pending</option>
        </select></label>
      </div>
      <p>Below the threshold → Released · Above the threshold → Pending</p>
      <label className="review-confirm"><input type="checkbox" checked={policy.reserve_on_release}
        onChange={e => update({...policy, reserve_on_release:e.target.checked})}/>Reserve only on release and leave on-hand stock unchanged</label>
      <label className="review-confirm"><input type="checkbox" checked={policy.no_posting}
        onChange={e => update({...policy, no_posting:e.target.checked})}/>Submission creates no journal entry</label>
      <small>Only select effects confirmed by the source. Unchecked effects stay out of the checks.</small>
    </>}
  </div>;
}

type Row = {label:string; net:string; tax:string; question:string; status?:string; case?:CaseSpec};

function StatusCheck({row}: {row:Row}) {
  const [observed,setObserved] = useState("");
  if (!row.status) return null;
  return <details className="bn-order-check">
    <summary>Compare observed status</summary>
    <label>Observed status
      <select value={observed} onChange={e => setObserved(e.target.value)}>
        <option value="">Choose an observation</option>
        <option>Released</option><option>Pending</option><option>Other</option>
        <option>Unable to verify</option>
      </select>
    </label>
    <p role="status">{!observed ? "" : observed === "Unable to verify" ? "Inconclusive" :
      observed === row.status ? "Status matches" : "Mismatch · Expected " + row.status}</p>
    <small>Status comparison only. Use Record result on an approved case to log a test.</small>
  </details>;
}

export function OrderDecisions({project, catalog, cases, openCatalog, onSaved}: {
  project:string; catalog:CatalogItem[]; cases:CaseSpec[];
  openCatalog:()=>void; onSaved:(c:CaseSpec)=>void;
}) {
  const active = useRef(true);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);
  const rules = catalog.filter(r => r.order_policy && r.approved);
  const [id,setId] = useState("");
  const rule = rules.find(r => r.id === id) ?? rules[0];
  const [rows,setRows] = useState<Row[]>([]);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [notice,setNotice] = useState("");
  const path = "/projects/" + project;
  const saved = new Map(cases.map(c => [c.id,c]));
  const fresh = rows.flatMap(r => r.case && !saved.has(r.case.id) ? [r.case] : []);
  const blocked = rows.filter(r => r.question).length;
  const old = cases.filter(c => c.requirement_ref?.id === rule?.id && c.requirement_ref &&
    c.requirement_ref.revision !== rule?.revision).length;

  function reset() {setRows([]); setError(""); setNotice("");}
  async function review() {
    reset(); setBusy(true);
    try {
      setRows(await request<Row[]>(path + "/catalog/" + rule.id + "/order-cases?revision=" + rule.revision));
    } catch(e) { setError((e as Error).message); }
    finally {setBusy(false);}
  }
  async function save() {
    setBusy(true); setError(""); setNotice("");
    try {
      for (const {id,...body} of fresh) {
        const draft = await request<CaseSpec>(path + "/cases/" + id, body);
        if (!active.current) return;
        onSaved(draft);
      }
      setNotice("Drafts saved. Open each draft below for QA review.");
    } catch(e) { setError((e as Error).message); }
    finally {setBusy(false);}
  }
  return <details className="bn-decisions">
    <summary><GitBranch size={17}/> Order decisions <ChevronDown size={16}/></summary>
    <div className="bn-decision-body" aria-busy={busy}>
      {!rules.length ? <>
        <p>Which role submits the order, and what happens at the threshold? Add a requirement with an order approval table to an approved workflow. A reviewer must approve it before generation.</p>
        <button className="secondary" onClick={openCatalog}>Open project catalog</button>
      </> : <>
        <div className="bn-decision-actions">
          <label>Approved requirement<select value={rule.id} disabled={busy} onChange={e => {reset(); setId(e.target.value);}}>
            {rules.map(r => <option key={r.id} value={r.id}>{r.title} · v{r.revision}</option>)}
          </select></label>
          <button className="secondary" disabled={busy} onClick={review}>Review boundaries</button>
        </div>
        <p>{rule.content}</p><small>Source · {rule.source}</small>
        {!!old && <p>{old} cases reference older revisions. Review them separately.</p>}
        {!!rows.length && <>
          <b role="status">{fresh.length} new · {rows.length - fresh.length - blocked} saved · {blocked} blocked</b>
          {rows.map(row => <div className="bn-decision-row" key={row.label}>
            <div><strong>{row.label}</strong><small>Net {row.net} · Tax {row.tax}</small></div>
            <div>{row.question || row.case?.then}<StatusCheck row={row}/></div>
            <b>{row.question ? "Blocked" : saved.get(row.case!.id)?.approved ? "Approved" : saved.has(row.case!.id) ? "Draft" : "New"}</b>
          </div>)}
          <div className="bn-decision-actions">
            {!!fresh.length && <button className="primary" disabled={busy} onClick={save}>Save {fresh.length} {fresh.length === 1 ? "draft" : "drafts"}</button>}
            {!!blocked && <button className="secondary" disabled={busy} onClick={openCatalog}>Resolve in catalog</button>}
          </div>
        </>}
        {busy && <span role="status">Checking approved rules…</span>}
        {error && <p role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
      </>}
    </div>
  </details>;
}
