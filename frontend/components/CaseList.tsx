"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ClipboardList, ChevronRight, Copy, FolderOpen, ListChecks, Search, SlidersHorizontal } from "lucide-react";
import { request } from "../lib/api";
import { selectFocus } from "../lib/select-focus";
import { newId, type CaseSpec } from "../lib/business-cases";
import type { CatalogItem } from "../lib/catalog";
import { classification, labels, normalized } from "./ClassificationFields";
import { downloadCaseFiles } from "../lib/case-files";

type Props = {
  cases: CaseSpec[];
  canWrite: boolean;
  live: boolean;
  platform: string;
  resetPlatform: () => void;
  catalog: CatalogItem[];
  project: string;
  projectName: string;
  onSuite: (entry: CatalogItem) => void;
  edit: (item: CaseSpec) => void;
  record: (items: CaseSpec[]) => void;
};

const keyOf = (item: CaseSpec) => item.id + "@" + (item.revision ?? 0);
const statusOf = (item: CaseSpec) => item.approved ? "Approved" :
  item.question.trim() ? "Needs clarification" : "Draft";

export function CaseList({ cases, canWrite, live, platform, resetPlatform, catalog, project, projectName, onSuite, edit, record }: Props) {
  const [search, setSearch] = useState("");
  const [area, setArea] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [picked, setPicked] = useState<CaseSpec[]>([]);
  const [selectedOnly, setSelectedOnly] = useState(false);
  const [suite, setSuite] = useState<{id: string; items: CaseSpec[]}>();
  const [naming, setNaming] = useState(false);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [collapsed, setCollapsed] = useState<string[]>([]);
  const previous = useRef(cases);
  const active = useRef(true);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);
  useEffect(() => {
    if (previous.current === cases) return;
    previous.current = cases;
    // Reveal the newly saved revision even if the prior filter or suite excluded it.
    setArea(""); setCategory(""); setSearch(""); setStatus(""); setCollapsed([]);
    setSelectedOnly(false); setSuite(undefined); setMessage(""); setError("");
    if (!live) setPicked([]);
  }, [cases, live]);

  if (!cases.length) return live ? <div className="bn-empty">
    <ClipboardList size={28}/>
    <h2>No test cases here yet</h2>
    <p>{canWrite ? "Choose Create case to write a scenario and its expected outcome." : "Saved cases will appear here."}</p>
  </div> : null;

  const suites = catalog.filter(c => c.kind === "suite" && c.case_refs?.length);
  const classify = classification(catalog);
  const choices = selectedOnly ? picked : suite?.items ?? cases;
  const rows = choices.map(item => {
    const {module, category} = classify(item);
    return {item, area: module || "Unassigned", category: category || "Uncategorized"};
  });
  const modules = labels(rows.map(row => row.area));
  const categories = labels(rows.map(row => row.category));
  const query = normalized(search);
  const filtered = rows.filter(row => {
    const c = row.item;
    return (platform === "All" || c.engine === platform) &&
      (!area || normalized(row.area) === area) &&
      (!category || normalized(row.category) === category) &&
      (!status || statusOf(c) === status) &&
      (!query || normalized([c.title, c.actor, c.id, row.area, row.category, c.source,
        ...(c.custom_columns?.map(col => col.value) ?? [])].join(" ")).includes(query));
  });
  const groups = new Map<string, {area: string; category: string; items: CaseSpec[]}>();
  const columns = new Map<string, string>();
  for (const row of filtered) {
    const key = JSON.stringify([normalized(row.area), normalized(row.category)]);
    if (!groups.has(key)) groups.set(key, {area: row.area, category: row.category, items: []});
    groups.get(key)!.items.push(row.item);
    for (const field of row.item.custom_columns ?? []) columns.set(normalized(field.name), field.name);
  }
  const ordered = [...groups.values()].sort((a,b) =>
    normalized(a.area).localeCompare(normalized(b.area)) || normalized(a.category).localeCompare(normalized(b.category)));
  const selected = new Set(picked.map(keyOf));
  const eligible = ordered.flatMap(group => group.items.filter(c => c.approved));
  const allPicked = eligible.length > 0 && eligible.every(c => selected.has(keyOf(c)));
  const heads = new Map(cases.map(c => [c.id, keyOf(c)]));
  const root = "/projects/" + project;

  function resetFilters() {
    setSearch(""); setArea(""); setCategory(""); setStatus(""); setCollapsed([]); resetPlatform();
  }
  function pick(items: CaseSpec[], checked: boolean) {
    const keys = new Set(items.map(keyOf));
    const next = checked ? [...picked, ...items.filter(c => !selected.has(keyOf(c)))] :
      picked.filter(c => !keys.has(keyOf(c)));
    setPicked(next);
    setMessage(""); setError("");
    if (!next.length) { setSelectedOnly(false); setNaming(false); }
  }
  async function openSuite(id: string) {
    setError(""); setMessage(""); setBusy(true);
    try {
      const entry = suites.find(c => c.id === id);
      const items = entry ? await request<CaseSpec[]>(root + "/suites/" + id + "/selection?revision=" + entry.revision) : [];
      setSuite(entry ? {id, items} : undefined);
      if (entry && canWrite) setPicked(items.filter(c => c.approved));
      setSelectedOnly(false); setNaming(false); resetFilters();
      if (entry && canWrite) setMessage("Opened saved revisions. Only approved cases are selected for manual retesting.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not open this suite.");
    } finally { setBusy(false); }
  }
  async function saveSuite(event: FormEvent) {
    event.preventDefault();
    if (busy || !title.trim() || !picked.length) return;
    setBusy(true); setError("");
    try {
      const entry = await request<CatalogItem>(root + "/catalog/" + newId(), {
        kind: "suite", title: title.trim(), approved: false,
        case_refs: picked.map(({id,revision}) => ({id,revision})),
      });
      if (!active.current) return;
      onSuite(entry);
      setTitle(""); setNaming(false);
      setMessage("Saved “" + entry.title + "” as a draft suite. Reopen it from Saved suites.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save this selection.");
    } finally { setBusy(false); }
  }
  function copy(c: CaseSpec) {
    const structured = catalog.some(r => r.id === c.requirement_ref?.id && r.order_policy);
    edit({...c, ...(structured ? {requirement_ref: undefined, rule:"", source:"", question:"Confirm a rule for this new scenario."} : {}), id: newId(), revision: undefined, approved: false, automation_ref: undefined,
      title: ("Copy of " + c.title).slice(0,160)});
  }

  return <div className="bn-case-library">
    <p className="hint">{projectName} / Business module / Workflow / Category. Download the visible cases as organized Markdown and JSON files.</p>
    <fieldset className="bn-case-tools bn-form" disabled={busy} {...selectFocus}>
      <div className="bn-case-filters" data-expanded={filtersOpen}>
        <label className="bn-find">Find a test case
          <span><Search size={17} aria-hidden/>
            <input type="search" placeholder="Title, role or ID" value={search} onChange={e => {setSearch(e.target.value); setCollapsed([]);}}/>
          </span>
        </label>
        <button className="bn-filter-toggle secondary" aria-label="Case filters" aria-expanded={filtersOpen}
          onClick={() => setFiltersOpen(!filtersOpen)}><SlidersHorizontal size={18}/>
          {(area || category || status) && <span>{[area,category,status].filter(Boolean).length}</span>}
        </button>
        <label className="bn-criterion">Business module<select value={area} onChange={e => setArea(e.target.value)}>
          <option value="">All</option>
          {modules.map(name => <option value={normalized(name)} key={name}>{name}</option>)}
        </select></label>
        <label className="bn-criterion">Category<select value={category} onChange={e => setCategory(e.target.value)}>
          <option value="">All</option>
          {categories.map(name => <option value={normalized(name)} key={name}>{name}</option>)}
        </select></label>
        <label className="bn-criterion">Status<select value={status} onChange={e => setStatus(e.target.value)}>
          <option value="">All</option><option>Approved</option><option>Draft</option><option>Needs clarification</option>
        </select></label>
        {live && !!suites.length && <label className="bn-suites">Saved suites
          <select value={suite?.id ?? ""} onChange={e => void openSuite(e.target.value)}>
            <option value="">All cases</option>
            {suites.map(s => <option value={s.id} key={s.id}>{s.title} · v{s.revision}{s.approved ? "" : " · Draft"}</option>)}
          </select>
        </label>}
      </div>
      <div className="bn-count">
        <span>{filtered.length} {filtered.length === 1 ? "case" : "cases"}</span>
        <button className="secondary" disabled={!filtered.length} onClick={() => {
          try {
            downloadCaseFiles(projectName, project, filtered.map(row => row.item), catalog, classify);
            setMessage("Prepared " + filtered.length + " cases in project folders. Check your downloads.");
            setError("");
          } catch { setError("Could not prepare the files. Try exporting one module at a time."); }
        }}>Download case folders ({filtered.length})</button>
        {(area || category || search || status || platform !== "All") &&
          <button className="text-link" onClick={resetFilters}>Reset filters</button>}
        {canWrite && !!eligible.length && <label className="bn-check">
          <input type="checkbox" checked={allPicked} onChange={e => pick(eligible, e.target.checked)}/>
          Select approved ({eligible.length})
        </label>}
      </div>
      {!!picked.length && canWrite && <div className="bn-selection">
        <button aria-pressed={selectedOnly} onClick={() => { resetFilters(); setSelectedOnly(!selectedOnly); }}>
          <ListChecks size={18}/>{selectedOnly ? "Show all" : "View selected"} ({picked.length})
        </button>
        <button onClick={() => pick(picked,false)}>Clear selection</button>
        {live && <button onClick={() => setNaming(!naming)} aria-expanded={naming}>Save as suite</button>}
        <button className="primary" onClick={() => record(picked)}>Retest selected ({picked.length})</button>
      </div>}
      {naming && <form className="bn-save-suite" onSubmit={saveSuite}>
        <label>Suite name<input required maxLength={160} placeholder="Dispatch regression" value={title}
          onChange={e => setTitle(e.target.value)}/></label>
        <button type="submit" className="secondary" disabled={!title.trim() || picked.length > 500}>Save suite</button>
        <p>{picked.length > 500 ? "Choose up to 500 cases per suite." : "Saves these exact case revisions as a draft in the project catalog."}</p>
      </form>}
      {busy && <p role="status">Updating suite…</p>}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
    </fieldset>
    {!filtered.length ? <div className="bn-empty">
      <Search size={24}/><h2>No matching cases</h2>
      <p>Try another keyword or reset your filters.</p>
    </div> : <div className="bn-table">
      {ordered.map(group => {
        const key = JSON.stringify([group.area,group.category]);
        const closed = collapsed.includes(key);
        return <section key={key}>
        <h3><button aria-expanded={!closed} onClick={() => setCollapsed(
          closed ? collapsed.filter(k => k !== key) : [...collapsed,key])}>
          <FolderOpen size={18} aria-hidden/>{group.area}<ChevronRight size={15} aria-hidden/>{group.category}
          <small>{group.items.length}</small><ChevronRight className="bn-fold" size={16} aria-hidden/>
        </button></h3>
        <div hidden={closed} className="bn-case-scroll" role="region" tabIndex={0} aria-label={group.area + " · " + group.category}>
          <table>
            <thead><tr>
              <th>Test case</th><th>Role</th><th>Status</th>
              {Array.from(columns, ([key,name]) => <th key={key}>{name}</th>)}<th>Actions</th>
            </tr></thead>
            <tbody>{group.items.map(item => {
              const pinned = heads.get(item.id) !== keyOf(item);
              return <tr key={keyOf(item)}>
                <td><div className="bn-case-name">
                  {canWrite && item.approved && <label><input type="checkbox"
                    aria-label={"Select " + item.title + " v" + (item.revision ?? 1)}
                    checked={selected.has(keyOf(item))} disabled={busy}
                    onChange={e => pick([item],e.target.checked)}/></label>}
                  <div>
                    <button type="button" onClick={() => edit(item)}>
                      <strong>{item.title}</strong><ChevronRight size={15}/>
                    </button>
                    <small>{item.engine} · {item.id.slice(0,8)}{item.revision && " · v" + item.revision}{pinned && " · Historical"}</small>
                  </div>
                </div></td>
                <td data-field="Role">{item.actor || "Unassigned"}</td>
                <td data-field="Status"><span className="bn-status" data-approved={item.approved}
                  data-question={!!item.question}>{statusOf(item)}</span></td>
                {Array.from(columns, ([key,name]) => <td key={key} data-field={name}>
                  {item.custom_columns?.find(c => normalized(c.name) === key)?.value || "—"}
                </td>)}
                <td><div className="bn-row-actions">
                  <button className="secondary" onClick={() => item.approved && canWrite ? record([item]) : edit(item)}>
                    {canWrite && item.approved ? "Record result" : canWrite && !pinned ? "Edit draft" : "View"}
                  </button>
                  {canWrite && <button className="bn-copy" aria-label={"Copy " + item.title + " as new draft"}
                    title="Copy as new draft" onClick={() => copy(item)}><Copy size={17}/></button>}
                </div></td>
              </tr>;
            })}</tbody>
          </table>
        </div>
      </section>;
      })}
    </div>}
  </div>;
}
