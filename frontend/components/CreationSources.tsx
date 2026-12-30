import { useEffect, useState } from "react";
import { BookOpen, Check, FileText, FolderOpen, Pencil, Plus, Trash2 } from "lucide-react";
import { request } from "../lib/api";
import type { CaseSpec } from "../lib/business-cases";
import type { CatalogItem } from "../lib/catalog";
import { classification, labels, normalized } from "./ClassificationFields";

export type Guidance = { name: string; content: string };
type Entry = Guidance & {id:string; version:number; enabled?:boolean};
const same = (a:Guidance,b:Guidance) => a.name === b.name && a.content === b.content;

export function Instructions({restoreDefaults,path, selected, change, onEditing}: {
  restoreDefaults:boolean; path:string; selected:Guidance[]; change:(value:Guidance[])=>void; onEditing:(busy:boolean)=>void;
}) {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [editor, setEditor] = useState<Partial<Entry>>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [removing, setRemoving] = useState("");
  useEffect(() => {
    let current = true;
    setBusy(true); onEditing(true);
    request<Entry[]>(path).then(items => {
      if (!current) return;
      setEntries(items);
      if (restoreDefaults) change(items.filter(e=>e.enabled).map(({name,content})=>({name,content})));
    }).catch(() => { if (current) setError("Could not load saved instructions."); })
      .finally(()=>{ if(current) { setBusy(false); onEditing(false); } });
    return () => { current = false; };
  }, [path]);
  function edit(value?:Partial<Entry>) {
    setEditor(value); onEditing(!!value); setError(""); setRemoving("");
  }
  function exclude(entry:Guidance) {
    return selected.filter(s => !same(s, entry));
  }
  async function save() {
    if (!editor?.name?.trim() || !editor.content?.trim() || busy) return;
    const name = editor.name.trim();
    if (entries.some(e => normalized(e.name) === normalized(name) && e.id !== editor.id)) {
      setError("Choose a different name or edit the existing instruction."); return;
    }
    setBusy(true);
    try {
      const saved = await request<Entry>(path + "/save", {...editor, enabled:true, name, content:editor.content.trim()});
      const original = entries.find(e => e.id === saved.id);
      const next = original ? exclude(original) : selected;
      setEntries([saved, ...entries.filter(e => e.id !== saved.id)]);
      change([...next, {name:saved.name, content:saved.content}]);
      edit();
    } catch(e) { setError(e instanceof Error ? e.message : "Could not save instructions."); }
    finally { setBusy(false); }
  }
  async function toggleEntry(entry:Entry, checked:boolean) {
    setBusy(true); onEditing(true); setError("");
    change(checked ? exclude(entry) : [...selected,{name:entry.name,content:entry.content}]);
    try {
      const updated = await request<Entry>(path+"/save", {...entry, enabled:!checked});
      setEntries(entries.map(e=>e.id===entry.id ? updated : e));
    } catch(e) { change(selected); setError(e instanceof Error ? e.message : "Could not save selection."); }
    finally { setBusy(false); onEditing(false); }
  }
  async function upload(file:File) {
    setBusy(true); onEditing(true);
    try {
      if (!/\.md$/i.test(file.name) || file.size>8000) throw new Error();
      const content = (await file.text()).trim();
      if (!content || content.length>2000 || content.includes("\0")) throw new Error();
      edit({name:file.name,content});
    } catch { setError("Choose a Markdown file with 1–2,000 characters."); onEditing(false); }
    finally { setBusy(false); }
  }
  async function remove(entry:Entry) {
    setBusy(true); setError(""); onEditing(true);
    try {
      await request(path + "/" + entry.id + "?version=" + entry.version, {}, "DELETE");
      change(exclude(entry)); setEntries(entries.filter(e => e.id !== entry.id)); setRemoving("");
    } catch(e) { setError(e instanceof Error ? e.message : "Could not remove instructions."); }
    finally { setBusy(false); onEditing(false); }
  }
  return <details className="bn-options">
    <summary><BookOpen size={16} aria-hidden/> Instructions {selected.length ? "· " + selected.length + " on" : ""}</summary>
    <p>Save private guidance for this project. Enabled instructions apply to new sessions until switched off. They guide exploration and drafting, but do not approve outcomes. Keep credentials out.</p>
    <fieldset disabled={busy} className="bn-guidance">
      {selected.filter(s => !entries.some(e => same(s,e))).map((s,i) =>
        <label key={i} className="bn-check"><input checked type="checkbox" onChange={() => change(exclude(s))}/>
          {s.name} · Session copy</label>)}
      {entries.map(entry => {
        const checked = selected.some(e => same(e,entry));
        return <div key={entry.id} className="bn-guide-row">
          <label className="bn-check"><input type="checkbox" checked={checked}
            disabled={!!editor} onChange={()=>void toggleEntry(entry,checked)}/>
            {entry.name}</label>
          {removing === entry.id ? <>
            <button type="button" className="secondary" onClick={() => setRemoving("")}>Cancel</button>
            <button type="button" className="secondary" onClick={() => void remove(entry)}>Confirm delete</button>
          </> : <>
            <button type="button" aria-label={"Edit " + entry.name} disabled={!!editor} onClick={() => edit(entry)}><Pencil size={16}/></button>
            <button type="button" aria-label={"Delete " + entry.name} disabled={!!editor} onClick={() => setRemoving(entry.id)}><Trash2 size={16}/></button>
          </>}
        </div>;
      })}
      {!editor && <label className="bn-attach"><FileText size={16}/>Import rules.md
        <input aria-label="Import rules file" type="file" accept=".md" onChange={e=>{
          const file=e.target.files?.[0]; e.target.value=""; if(file) void upload(file);
        }}/></label>}
      {editor ? <>
        <label>Instruction name<input maxLength={160} placeholder="Checkout rules" value={editor.name ?? ""}
          onChange={e => setEditor({...editor,name:e.target.value})}/></label>
        <label>Guidance<textarea rows={3} maxLength={2000} placeholder="Cover guest and signed-in shoppers separately."
          value={editor.content ?? ""} onChange={e => setEditor({...editor,content:e.target.value})}/></label>
        <div className="bn-actions"><button type="button" className="secondary" onClick={() => edit()}>Cancel</button>
          <button type="button" className="primary" disabled={!editor.name?.trim() || !editor.content?.trim()} onClick={() => void save()}>
            <Check size={16}/>Save instruction</button></div>
      </> : <button type="button" className="secondary" onClick={() => edit({})}><Plus size={16}/>New instruction</button>}
      {error && <p role="alert">{error}</p>}
    </fieldset>
  </details>;
}

export function RepositoryPicker({cases, catalog, ids, select}: {
  cases:CaseSpec[]; catalog:CatalogItem[]; ids:string[]; select:(ids:string[])=>void;
}) {
  const [filter,setFilter] = useState("");
  const [search,setSearch] = useState("");
  const classify = classification(catalog);
  const rows = cases.filter(c => c.revision).map(c => ({c, ...classify(c)}));
  const groups = labels(rows.map(r => r.module));
  const suites = catalog.filter(item => item.kind === "suite" && item.case_refs?.length);
  const suite = suites.find(item => "suite-" + item.id === filter);
  const visible = rows.filter(({c,module,category}) =>
    (suite ? suite.case_refs?.some(r => r.id === c.id && r.revision === c.revision)
      : !filter || "module-" + normalized(module) === filter) &&
    normalized([c.id,c.title,module,category].join(" ")).includes(normalized(search)));
  if (!rows.length) return <p className="bn-empty-import">No saved cases in this project yet. Start with an objective or a requirement and save a draft here first.</p>;
  return <div className="bn-import">
    <div className="bn-grid">
      <label>Module or suite<select value={filter} onChange={e => setFilter(e.target.value)}>
        <option value="">All cases</option>
        <optgroup label="Modules">
          {groups.map(group => <option key={group} value={"module-" + normalized(group)}>{group}</option>)}
          {rows.some(r => !r.module) && <option value="module-">Unassigned</option>}
        </optgroup>
        {!!suites.length && <optgroup label="Suites">
          {suites.map(item => <option value={"suite-" + item.id} key={item.id}>{item.title}</option>)}
        </optgroup>}
      </select></label>
      <label>Search cases<input type="search" placeholder="Title, ID or category" value={search} onChange={e => setSearch(e.target.value)}/></label>
    </div>
    <div className="bn-case-picker">
      {visible.map(({c,module,category}) => <label className="bn-pick" key={c.id}>
        <input type="checkbox" checked={ids.includes(c.id)}
          onChange={() => select(ids.includes(c.id) ? ids.filter(id => id !== c.id) : [...ids,c.id])}/>
        <span>{c.title}<small>{[module,category,c.actor,c.engine,c.approved ? "Approved" : "Draft",c.id.slice(0,8)+" · v"+c.revision].filter(Boolean).join(" · ")}</small></span>
      </label>)}
      {!visible.length && <p>No matching current revisions. {suite ? "Suites can include historical revisions." : "Try another search or module."}</p>}
    </div>
    <div className="bn-guide-row"><FolderOpen size={17}/><span>{ids.length} selected</span>
      {!!ids.length && <button type="button" className="secondary" onClick={() => select([])}>Clear selection</button>}</div>
  </div>;
}

export type ImportedCase = Pick<CaseSpec,"title"|"actor"|"engine"|"given"|"when"|"business_module"|"category"> & {number:number;actions:string[]};
export function ImportReview({items}:{items:ImportedCase[]}) {
  return <>
    <h4><FileText size={17}/>Imported cases · {items.length}</h4>
    <p>Review the text that goes to AI. Each suggestion becomes a separate draft. Originals stay unchanged.</p>
    {items.map(c => <details className="bn-options" key={c.number}>
      <summary>{c.title} · {c.engine}</summary>
      <p>{[c.business_module,c.category,c.actor].filter(Boolean).join(" · ")}</p>
      <p>{c.given}</p><p>{c.when}</p>
      <ol>{c.actions.map((step,i) => <li key={i}>{step}</li>)}</ol>
    </details>)}
  </>;
}
