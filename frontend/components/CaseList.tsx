"use client";
import { ClipboardList, ChevronRight } from "lucide-react";
import type { CaseSpec } from "../lib/business-cases";

export function CaseList({ cases, canWrite, live, edit, record }: {
  cases: CaseSpec[];
  canWrite: boolean;
  live: boolean;
  edit: (item: CaseSpec) => void;
  record: (item: CaseSpec) => void;
}) {
  if (!cases.length) return live ? <div className="bn-empty">
    <ClipboardList size={28}/>
    <h2>No test cases here yet</h2>
    <p>{canWrite ? "Choose Create case to write a scenario and its expected outcome." : "Saved cases will appear here."}</p>
  </div> : null;
  const columns = new Map<string, string>();
  for (const item of cases) {
    for (const field of item.custom_columns ?? []) columns.set(field.name.toLowerCase(), field.name);
  }
  return <div className="bn-table" role="region" tabIndex={0} aria-label="Test cases">
    <table>
      <thead><tr>
        <th>Test case</th><th>Role</th><th>Status</th>
        {Array.from(columns, ([key, name]) => <th key={key}>{name}</th>)}
        <th>Actions</th>
      </tr></thead>
      <tbody>{cases.map(item => <tr key={item.id}>
        <td><button type="button" onClick={() => edit(item)}>
          <strong>{item.title}</strong><ChevronRight size={15}/>
        </button><small>{item.engine} · {item.id.slice(0,8)}{item.revision && " · v" + item.revision}</small></td>
        <td data-field="Role">{item.actor || "Unassigned"}</td>
        <td data-field="Status"><span className="bn-status" data-approved={item.approved}>{item.approved ? "Approved" : item.question.trim() ? "Needs clarification" : "Draft"}</span></td>
        {Array.from(columns, ([key, name]) => <td key={key} data-field={name}>{item.custom_columns?.find(c => c.name.toLowerCase() === key)?.value || "—"}</td>)}
        <td>{item.approved && canWrite ?
          <button className="secondary" onClick={() => record(item)}>Record result</button> :
          <button className="secondary" onClick={() => edit(item)}>{canWrite ? "Edit draft" : "View"}</button>}</td>
      </tr>)}</tbody>
    </table>
  </div>;
}
