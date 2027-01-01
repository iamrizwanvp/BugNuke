"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Sparkles, ArrowRight, BookOpenCheck, MonitorPlay, CircleHelp, Layers, Plus, History, FileText, Trash2, FolderInput, Globe, PenLine, SlidersHorizontal, Paperclip, CheckCircle2 } from "lucide-react";
import { Instructions, ImportReview, RepositoryPicker, type Guidance, type ImportedCase } from "./CreationSources";
import { DraftReview } from "./DraftReview";
import { CoverageReview, CoverageDetails, type Coverage, type Plan, type Answers } from "./CoverageReview";
import { requirementText } from "../lib/requirement-text";
import { ClassificationFields } from "./ClassificationFields";
import { request } from "../lib/api";
import type { CaseSpec } from "../lib/business-cases";
import { refValue, parseRef, type CatalogItem } from "../lib/catalog";
import { engines, type Engine, type Environment } from "../lib/workspace";
import { ExplorationAccount } from "./ExplorationAccount";
import type { Target } from "./EnvironmentSettings";

type Runner = {id:string; name:string; capabilities:string[]; revoked_at:string|null; last_seen:string|null};
type Page = {role?:string; controls:string[]; links:string[]; followed?:string; limited?:boolean; buttons?:string[]; earlier_links?:number[]};
type Exploration = {memory_proposal_id?:string; active_role?:string; frame?:string; paths?:string[]; state:string; pages:Page[]; error?:string; expires_at:string};
type Rule = {source:string; rule:string};
const methods = [
  {id:"objective", label:"Describe a test", hint:"Describe a workflow", icon:PenLine},
  {id:"import", label:"Import cases", hint:"From this project", icon:FolderInput},
  {id:"requirements", label:"Requirements", hint:"Document or text", icon:FileText},
  {id:"explore", label:"Explore URL", hint:"With Playwright", icon:Globe},
] as const;
type Method = typeof methods[number]["id"];
type Scope = {
  draft: {
    creation_method?: Method;
    case_refs?: {id:string;revision:number}[];
    guidance?: Guidance[];
    environment: Environment; environment_revision: number; feature: string;
    engine: string; instructions: string; role: string; count: number; additional_roles?:string[];
    tenant?: string; business_module?: string; category?: string; keep_session?: boolean; requirement_text?: string;
    requirement?: ReturnType<typeof parseRef>; exploration_id?: string;
  };
  pages: Page[];
  imports?: ImportedCase[];
  url?: string;
  expires?: string;
  rules: Rule[];
};
const normalize = (value:string) => value.trim().toLowerCase().replace(/\s+/g, " ");
function sameScenario(a:CaseSpec, b:CaseSpec) {
  return a.engine === b.engine && normalize(a.actor) === normalize(b.actor) &&
    normalize(a.given) === normalize(b.given) && normalize(a.when) === normalize(b.when) &&
    normalize(a.then) === normalize(b.then);
}
function possibleDuplicate(a:CaseSpec, b:CaseSpec) {
  return sameScenario(a,b) || (a.engine === b.engine && normalize(a.actor) === normalize(b.actor) &&
    normalize(a.title) === normalize(b.title));
}
function repeatedDraft(a:CaseSpec, b:CaseSpec) {
  // Two source cases can legitimately share the same journey. Show both for review.
  const source = (c:CaseSpec) => c.custom_columns?.find(col => col.name === "Based on")?.value;
  return source(a) === source(b) && sameScenario(a,b) && a.source === b.source && a.question === b.question &&
    JSON.stringify(a.steps) === JSON.stringify(b.steps);
}
function toggle<T>(values:T[], value:T) {
  return values.includes(value) ? values.filter(v => v !== value) : [...values, value];
}
type SessionKey = {id: string; version: number};
type HistoryRow = SessionKey & {feature: string; environment: Environment; updated_at: string};
type SavedSession = SessionKey & {brief: Scope["draft"]; sources: string[]; batches: Preview[]};
type Pending = {coverage_review: Plan; expires_at: string; brief:Scope["draft"] & {
  review:{sources:string[];pages:number[];focus:string;previous_titles:string[]};
}};
type Preview = {
  coverage?: Coverage;
  knowledge?: {id:string; revision:number; title:string; module?:string}[];
  session?: SessionKey;
  focus?: string;
  observations?: Page[];
  navigation_units?: number;
  cases: CaseSpec[];
  provider: string;
  model: string;
  policy_revision: number;
  rule_count: number;
  input_units: number;
  output_units: number;
};

type Props = {
  onTargetSaved: (saved:Target)=>void;
  canExplore: boolean;
  project: string;
  name: string;
  target?: Target;
  environment: Environment;
  engine: Engine;
  catalog: CatalogItem[];
  existing: CaseSpec[];
  settings: () => void;
  onSaved: (draft: CaseSpec) => void;
  finish: (engine: Engine | "All", count: number) => void;
  setSaving: (value: boolean) => void;
};

export function GenerateCases({project, name, target, environment, engine, catalog, existing, settings, onSaved, finish, setSaving, canExplore, onTargetSaved}: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [scope, setScope] = useState<Scope>();
  const [sources, setSources] = useState<string[]>([]);
  const [pageIds, setPageIds] = useState<number[]>([]);
  const [focus, setFocus] = useState("");
  const [batches, setBatches] = useState<Preview[]>([]);
  const [feedback, setFeedback] = useState("");
  const [recent, setRecent] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const cases = batches.flatMap(batch => batch.cases);
  const preview = batches[0];
  const sessionPath = useRef("");
  const heading = useRef<HTMLHeadingElement>(null);
  const matches = (item:CaseSpec, earlier:CaseSpec[]) =>
    existing.find(c => c.id !== item.id && possibleDuplicate(item,c)) ??
    earlier.find(c => possibleDuplicate(item,c));
  const units = batches.reduce((sum, batch) => sum + batch.input_units +
    batch.output_units + (batch.navigation_units ?? 0), 0);
  const [selected, setSelected] = useState<string[]>([]);
  const [saved, setSaved] = useState<string[]>([]);
  const roles = Array.from(new Set(target?.profile?.accounts.map(a => a.role) ?? []));
  const requirements = catalog.filter(item => item.kind === "requirement" && item.approved && !item.order_policy);
  const path = "/projects/" + project;
  const historyPath = path + "/ai/authoring-sessions";
  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [pending, setPending] = useState<Pending[]>([]);
  const [clarify, setClarify] = useState<Pending>();
  const keepCheckpoint = useRef(false);
  const [historyError, setHistoryError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState("");
  const [resumeFrom, setResumeFrom] = useState<SavedSession>();
  const [retained, setRetained] = useState<SessionKey>();
  const [fileError, setFileError] = useState("");
  const [keep, setKeep] = useState(true);
  const [module, setModule] = useState<string>(engine);
  const [method, setMethod] = useState<Method>("objective");
  const [prompts, setPrompts] = useState<Partial<Record<Method,string>>>({});
  const [showHistory, setShowHistory] = useState(false);
  const [chosen, setChosen] = useState<string[]>([]);
  const [guidance, setGuidance] = useState<Guidance[]>([]);
  const [editing, setEditing] = useState(false);
  const [url,setUrl] = useState(target?.base_url ?? "");
  const [fileNames,setFileNames] = useState<Partial<Record<Method,string>>>({});
  const fileName = fileNames[method];
  const setFileName = (name:string) => setFileNames(prev => ({...prev,[method]:name}));
  const [browser,setBrowser] = useState(true);
  const [adding,setAdding] = useState(false);
  const [frame,setFrame] = useState<string>();
  const [paths,setPaths] = useState<string[]>([]);
  const objectiveWeb = method === "objective" && module === "Web UI" && canExplore;
  const explore = method === "explore" || (objectiveWeb && browser);
  const importing = method === "import";
  const requirementsMode = method === "requirements";
  const [requirementsByMethod,setRequirementsByMethod] = useState<Partial<Record<Method,string>>>({});
  const requirement = requirementsByMethod[method] ?? "";
  const setRequirement = (value:string) => setRequirementsByMethod(prev => ({...prev,[method]:value}));
  const prompt = prompts[method] ?? "";
  const [features,setFeatures] = useState<Partial<Record<Method,string>>>({});
  const [extra,setExtra] = useState<string[]>([]);
  const withDocument = requirementsMode || method === "explore";
  const [documents,setDocuments] = useState<Partial<Record<Method,string>>>({});
  const documentText = documents[method] ?? "";
  const setDocumentText = (text:string) => setDocuments(prev => ({...prev,[method]:text}));
  const selectedCases = existing.filter(c => chosen.includes(c.id) && c.revision);
  const [runners, setRunners] = useState<Runner[]>([]);
  const [signIn,setSignIn] = useState(false);
  const [guestRole,setGuestRole] = useState("Guest");
  const [account, setAccount] = useState("");
  const [role, setRole] = useState(roles[0] ?? "Test user");
  const [progress, setProgress] = useState("");
  const [livePages, setLivePages] = useState<Page[]>([]);
  const active = useRef<AbortController | null>(null);
  const accounts = target?.profile?.accounts ?? [];
  const [summaryEdited,setSummaryEdited] = useState(false);
  const remembered = useRef("");
  const guest = explore && !signIn;
  const testRole = guest ? guestRole.trim() || "Guest" : role.trim();
  const logins = accounts.filter(a=>a.credential_configured);
  function selectAccount(id:string) {
    const selected = accounts.find(a=>a.id===id);
    setExtra([]); setAccount(id);
    if (selected) {
      remembered.current = id;
      setRole(selected.role);
    }
  }
  function overview(pages:Page[], ids:number[], actor:string) {
    return (actor+" · "+pages.flatMap((page,i)=>ids.includes(i)
      ? [(page.role ? page.role+" · " : "")+(page.controls[0] || "Page "+(i+1))] : []).join(" → ")).slice(0,600);
  }
  async function cancelSession() {
    const session = sessionPath.current;
    sessionPath.current = "";
    if (!session) return true;
    try {
      await request(session + "/cancel", {}, "POST");
      return true;
    } catch {
      setError("Could not confirm cancellation. Close the browser on the runner and check your connection.");
      return false;
    }
  }
  useEffect(() => () => {
    active.current?.abort();
    if (!keepCheckpoint.current) void cancelSession();
  }, []);
  useEffect(() => {
    if (scope) return;
    let current = true;
    if (canExplore) request<Pending[]>(path+"/ai/pending-coverage").then(rows=>{
      if(current) setPending(rows.filter(p=>p.brief.environment===environment));
    }).catch(()=>{if(current) setHistoryError("Pending questions are unavailable.");});
    request<HistoryRow[]>(historyPath).then(rows => {
      if (current) {
        setHistory(rows.filter(entry => entry.environment === environment));
        setHistoryError("");
      }
    }).catch(() => { if (current) setHistoryError("Session history is unavailable."); });
    return () => { current = false; };
  }, [historyPath, environment, scope, canExplore]);
  async function onlineRunners() {
    const list = await request<Runner[]>(path + "/runners");
    return list.filter(r => !r.revoked_at && r.capabilities.includes("playwright_mcp")
      && r.last_seen && Date.parse(r.last_seen) > Date.now() - 45000);
  }
  useEffect(() => {
    if (!explore || !canExplore || busy || scope || showHistory) return;
    let stopped = false;
    async function refresh() {
      try {
        const online = await onlineRunners();
        if (!stopped) setRunners(online);
      } catch {
        if (!stopped) setError("Could not load runners. Check your connection.");
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 5000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [path, explore, canExplore, busy, scope, showHistory]);
  useEffect(() => {
    if (heading.current) {
      heading.current.focus({preventScroll:true});
      heading.current.closest("dialog")?.scrollTo(0,0);
    }
  }, [scope, preview, !!progress, clarify]);

  async function readRequirement(file: File) {
    setFileError("");
    setBusy(true);
    try {
      const content = await requirementText(file);
      setDocumentText(content);
      setFileName(file.name);
    } catch (e) { setFileError(e instanceof Error ? e.message : "Could not read the file."); }
    finally { setBusy(false); }
  }

  async function removeSession(entry: HistoryRow) {
    setBusy(true);
    try {
      await request(historyPath + "/" + entry.id + "?version=" + entry.version, {}, "DELETE");
      setHistory(rows => rows.filter(row => row.id !== entry.id));
      setConfirmDelete(""); setHistoryError("");
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : "Could not delete this session.");
    } finally { setBusy(false); }
  }

  async function resume(id: string) {
    setBusy(true); setHistoryError("");
    try {
      const session = await request<SavedSession>(historyPath + "/" + id);
      const {brief, batches, sources} = session;
      const prior: CaseSpec[] = [];
      const restored = batches.map(batch => {
        const cases = batch.cases.filter(item => {
          if (prior.some(c => repeatedDraft(c,item))) return false;
          prior.push(item);
          return true;
        });
        return {...batch, cases};
      });
      const inLibrary = new Set(existing.map(c => c.id));
      setSaved(prior.filter(c => inLibrary.has(c.id)).map(c => c.id));
      setSelected(prior.filter((c,i) => !inLibrary.has(c.id) && !matches(c,prior.slice(0,i))).map(c => c.id));
      setResumeFrom(session); setRetained({id, version:session.version});
      setGuestRole(brief.role); setRole(brief.role); setModule(brief.engine); setSources(sources); setKeep(true);
      const restoredMethod = brief.creation_method ?? (brief.count === 1 && !brief.requirement_text ? "objective" : "requirements");
      setMethod(restoredMethod); setShowHistory(false);
      setDocuments({[restoredMethod]:brief.requirement_text ?? ""}); setFileError(""); setFileNames({});
      setRequirementsByMethod({[restoredMethod]:refValue(brief.requirement)});
      setPrompts({[restoredMethod]:brief.instructions}); setFeatures({[restoredMethod]:brief.feature});
      setGuidance(brief.guidance ?? []); setChosen(brief.case_refs?.map(r => r.id) ?? []);
      setFocus(batches[0]?.focus ?? ""); setSignIn(false); setExtra([]); setAccount(""); setUrl(target?.base_url ?? "");
      setScope({draft:{...brief,keep_session:true}, rules:[], pages:[]});
      setBatches(restored); setConfirmDelete(""); setError("");
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : "Could not resume this session.");
    } finally { setBusy(false); }
  }

  async function prepare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!target || busy || editing || adding) return;
    const values = new FormData(event.currentTarget);
    setError(""); setMessage("");
    setBusy(true);
    const controller = new AbortController();
    active.current = controller;
    let ready = false;
    try {
      const imported = importing ? selectedCases : [];
      const linked = requirements.find(r => refValue(r) === requirement);
      const instructions = prompt.trim() || (importing ? "Refine each selected test into clear steps."
        : "Cover the main workflow, boundaries and exceptions in the requirement.");
      const feature = features[method]?.trim() || (importing ? imported.map(c => c.title).join(", ")
        : prompt.trim() || linked?.title || documentText.trim()).replace(/\s+/g," ").slice(0,160).trim();
      let runner = values.get("runner");
      let startPath: string | undefined;
      if (explore) {
        let start: URL;
        try { start = new URL(url); } catch { throw new Error("Enter a complete application URL."); }
        if (start.origin !== new URL(target.base_url).origin || start.username || start.password ||
            start.search || start.hash || !/^\/[a-zA-Z0-9_/-]*$/.test(start.pathname) || start.pathname.includes("//"))
          throw new Error("Use the configured application origin and a runner-approved path without a query or fragment.");
        startPath = start.pathname;
        if (signIn && !account) throw new Error("Select or add a test account, or choose Without sign-in.");
        const online = await onlineRunners();
        if (controller.signal.aborted) return;
        setRunners(online);
        if (!online.length) throw new Error("No Playwright runner is online. Start the explorer on your paired computer, then try again. Your brief is still here.");
        if (!runner && online.length === 1) runner = online[0].id;
        if (!online.some(r=>r.id===runner)) throw new Error("Choose an online runner and try again.");
      }
      const draft: Scope["draft"] = {
        creation_method:method, guidance:guidance.length ? guidance : undefined,
        case_refs: importing ? imported.map(c => ({id:c.id,revision:c.revision!})) : undefined,
        environment, environment_revision: target.revision,
        tenant: String(values.get("tenant") || "").trim(),
        business_module: String(values.get("business_module") || "").trim() || undefined,
        category: String(values.get("category") || "").trim() || undefined,
        keep_session: keep, requirement_text: withDocument ? documentText.trim() : "",
        feature, engine: explore ? "Web UI" : imported[0]?.engine ?? module,
        instructions, role: importing ? imported[0]?.actor || "Test user" : testRole,
        additional_roles: explore && !guest && account && extra.length ? extra.map(id=>accounts.find(a=>a.id===id)!.role) : undefined,
        count: importing ? imported.length : 0, requirement: parseRef(requirement),
      };
      const {rules,imports} = await request<{rules:Rule[]; imports?:ImportedCase[]}>(path + "/ai/draft-context", draft, "POST");
      if (controller.signal.aborted) return;
      let pages: Page[] = [];
      let expires: string | undefined;
      if (explore) {
        setFrame(undefined); setPaths([]);
        setProgress("Waiting for the paired runner…");
        const started = await request<{id:string}>(path + "/ai/explorations", {
          live_preview:true, runner_id: runner, account_id: guest ? null : account, additional_accounts: guest ? [] : extra, start_path:startPath, draft,
        }, "POST");
        draft.exploration_id = started.id;
        sessionPath.current = path + "/ai/explorations/" + started.id;
        while (!controller.signal.aborted) {
          await new Promise(resolve => setTimeout(resolve, 450));
          if (controller.signal.aborted) return;
          const status = await request<Exploration>(sessionPath.current);
          if (controller.signal.aborted) return;
          setLivePages(status.pages);
          setFrame(status.frame);
          setPaths(status.paths ?? []);
          if (status.state === "failed") throw new Error(status.error || "Exploration stopped.");
          if (status.state === "complete") {
            if(status.memory_proposal_id)setMessage("Discovery saved in Project memory under Proposed. Review it before future tests reuse it.");
            pages = status.pages;
            expires = status.expires_at;
            setSummaryEdited(false);
            setFocus(overview(pages,pages.map((_,i)=>i),draft.role));
            break;
          }
          if (status.state === "running" || status.active_role) setProgress("Exploring in Chromium · " + (status.active_role || draft.role) + " · " + status.pages.length + " pages inspected");
        }
        if (controller.signal.aborted) return;
        setProgress("");
      }
      setScope({draft, rules, pages, expires, imports, url:explore ? url : undefined});
      setSources(rules.map(r => r.source));
      setPageIds(pages.map((_,i) => i));
      ready = true;
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Could not review the scope.");
    } finally {
      if (!ready) {
        setFrame(undefined);
        if (await cancelSession() && controller.signal.aborted)
          setMessage("Exploration stopped. Your brief is ready to edit.");
      }
      setLivePages([]);
      setProgress("");
      active.current = null;
      setBusy(false);
    }
  }

  function edit() {
    keepCheckpoint.current = false;
    setClarify(undefined);
    if (scope?.pages.length) setFocus("");
    void cancelSession();
    setFrame(undefined); setPaths([]);
    setRetained(undefined);
    setScope(undefined);
    setBatches([]);
    setSaved([]);
    setSelected([]);
    setRecent([]);
    setMessage("");
    setFeedback("");
    setError("");
  }

  function openQuestions(entry:Pending) {
    const {brief} = entry;
    const method = brief.creation_method ?? "explore";
    setResumeFrom({id:entry.coverage_review.plan_id,version:0,brief,sources:brief.review.sources,batches:[]});
    setRetained(undefined); setKeep(true); setModule(brief.engine); setBrowser(true);
    setSignIn(false); setAccount(""); setExtra([]); setUrl(target?.base_url ?? "");
    setShowHistory(false); setMethod(method); setRole(brief.role); setGuestRole(brief.role);
    setPrompts({[method]:brief.instructions}); setFeatures({[method]:brief.feature});
    setRequirementsByMethod({[method]:refValue(brief.requirement)});
    setDocuments({[method]:brief.requirement_text ?? ""}); setGuidance(brief.guidance ?? []);
    setScope({draft:brief, rules:[], pages:[]});
    setSources(brief.review.sources); setFocus(brief.review.focus);
    sessionPath.current = path + "/ai/explorations/" + brief.exploration_id;
    keepCheckpoint.current = true;
    setClarify(entry);
  }

  async function generate(resolution?:Answers) {
    if (!scope || busy) return;
    setError("");
    setMessage("");
    setBusy(true);
    const controller = new AbortController();
    active.current = controller;
    try {
      const result = await request<Preview|Pending>(path + "/ai/case-drafts", clarify ? {
        ...clarify.brief, review:{...clarify.brief.review,resolution},
      } : {
        ...scope.draft,
        session_id: retained?.id, session_version: retained?.version,
        exploration_id: preview ? undefined : scope.draft.exploration_id,
        review: {
          sources,
          pages: preview ? [] : pageIds.slice().sort((a,b) => a-b),
          focus: preview ? feedback.trim() : focus.trim(),
          previous_titles: cases.slice(-20).map(c => c.title),
        },
      }, "POST");
      if (controller.signal.aborted) return;
      setFrame(undefined);
      if ("coverage_review" in result) {
        keepCheckpoint.current = !!result.brief.keep_session;
        setClarify(result);
        return;
      }
      sessionPath.current = ""; keepCheckpoint.current=false;
      setClarify(undefined);
      setRetained(result.session);
      const added = result.cases.filter((item,index,all) =>
        !cases.some(c => repeatedDraft(c,item)) && !all.slice(0,index).some(c => repeatedDraft(c,item)));
      const unique = added.filter((item,i) => !matches(item, [...cases,...added.slice(0,i)]));
      setBatches(prev => [...prev, {...result, cases:added, focus: preview ? feedback.trim() : focus.trim()}]);
      setSelected(ids => [...ids, ...unique.map(item => item.id)]);
      setRecent(preview ? added.map(item => item.id) : []);
      if (preview) {
        setMessage(added.length ? `Added ${added.length} new ${added.length === 1 ? "case" : "cases"}.`
          : "No new cases in this batch. Try a different condition.");
        if (added.length) setFeedback("");
      }
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Could not generate drafts.");
    } finally {
      active.current = null;
      setBusy(false);
    }
  }

  async function saveSelected() {
    if (!preview || busy || !selected.length) return;
    setError("");
    setBusy(true);
    setSaving(true);
    try {
      for (const draft of cases.filter(c => selected.includes(c.id))) {
        const {id, ...definition} = draft;
        const stored = await request<CaseSpec>(path + "/cases/" + id, {...definition, approved:false});
        onSaved(stored);
        setSaved(ids => [...ids, id]);
        setSelected(ids => ids.filter(value => value !== id));
      }
      const platforms = new Set(cases.filter(c => selected.includes(c.id)).map(c => c.engine));
      finish(platforms.size > 1 ? "All" : [...platforms][0], selected.length);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Check the connection and retry saving the remaining drafts.");
    } finally {
      setBusy(false);
      setSaving(false);
    }
  }

  return <div className="bn-generation bn-form" aria-busy={busy}>
    <div className="bn-scope">
      <Sparkles size={18} aria-hidden/><strong>{name}</strong> · {environment}
      {!scope && !progress && !adding && target && <button type="button" className="secondary" disabled={busy || editing}
        aria-expanded={showHistory} onClick={() => {setShowHistory(!showHistory); setConfirmDelete(""); setError("");}}>
        <History size={16} aria-hidden/>{showHistory ? "Back to brief" : "History (" + (history.length+pending.length) + ")"}
      </button>}
    </div>
    {!target ? <div className="bn-actions">
      <p>Set up an application for {environment} before generating cases.</p>
      <button className="secondary" onClick={settings}>Open settings</button>
    </div> : <>
      <div className="bn-studio" data-split={!!scope} data-live={!!progress}>
      {(scope || showHistory || progress) && <aside className="bn-history">
        {progress ? <>
          <h3 ref={heading} tabIndex={-1}><MonitorPlay size={18} aria-hidden/>Exploring</h3>
          <p>{role} · {url}</p>
          <p role="status">{progress}</p>
          {livePages.map((page,i) => <div key={i} className="bn-live-step">
            <strong>Page {i + 1} · {paths[i]}{page.role && " · "+page.role}</strong>
            <p>{page.controls.join(" · ") || "No control labels found"}</p>
            {page.followed && <p>Followed {page.followed}</p>}
          </div>)}
          <p>Filtered labels from the visible browser on your runner.</p>
          <button className="secondary" type="button" onClick={() => active.current?.abort()}>Stop exploration</button>
        </> : !scope ? <>
          <h3><History size={18} aria-hidden/>Your sessions</h3>
          {historyError && <p role="alert">{historyError}</p>}
          {!history.length && !pending.length && !historyError && <p>Generate drafts to start a private session in {environment}. Return here to review or extend it.</p>}
          <div className="bn-session-list">
          {pending.map(entry=><div key={entry.coverage_review.plan_id}>
            <button disabled={busy} onClick={()=>openQuestions(entry)}>
              <strong>{entry.brief.feature}</strong>
              <small>Resume questions · {entry.coverage_review.gaps.length} pending</small>
            </button>
          </div>)}
          {history.map(entry => <div key={entry.id}>
            {confirmDelete === entry.id ? <>
              <p>Delete “{entry.feature}” from history? Saved cases stay in the repository.</p>
              <button disabled={busy} onClick={() => setConfirmDelete("")}>Cancel</button>
              <button disabled={busy} onClick={() => void removeSession(entry)}>Delete</button>
            </> : <>
              <button disabled={busy} aria-label={"Resume " + entry.feature} onClick={() => void resume(entry.id)}>
                <strong>{entry.feature}</strong>
                <small>{new Date(entry.updated_at).toLocaleDateString()} · {entry.version} {entry.version === 1 ? "batch" : "batches"}</small>
              </button>
              <button disabled={busy} aria-label={"Delete session " + entry.feature} onClick={() => setConfirmDelete(entry.id)}>
                <Trash2 size={16}/>
              </button>
            </>}
          </div>)}
          </div>
        </> : <>
          <h3><Layers size={18} aria-hidden/>Session brief</h3>
          <strong>{scope.draft.feature}</strong>
          <p>{[scope.draft.business_module,scope.draft.category,scope.draft.case_refs ? "Repository import" : scope.draft.role,scope.draft.case_refs ? "" : scope.draft.engine].filter(Boolean).join(" · ")}</p>
          {scope.url && <p>{scope.url}</p>}
          {scope.draft.guidance?.map((g,i) => <details key={i}><summary>{g.name}</summary><p>{g.content}</p></details>)}
          {preview && <details><summary>View instructions</summary><p>{scope.draft.instructions}</p>
            {batches.map((b,i) => b.focus && <p key={i}>Batch {i+1} · {b.focus}</p>)}</details>}
          {scope.draft.requirement_text && <details><summary>Unreviewed requirement</summary>
            <p>{scope.draft.requirement_text}</p></details>}
          {retained && <p><History size={15} aria-hidden/> Saved privately · {retained.version} {retained.version === 1 ? "batch" : "batches"}</p>}
          {resumeFrom && preview && <p>Resumed from history. Browser pages and login sessions expire separately.</p>}
        </>}
      </aside>}
      {progress && <section className="bn-screen" aria-label="Browser session preview">
        <h3><MonitorPlay size={18} aria-hidden/>Live session</h3>
        {frame ? <img src={"data:image/jpeg;base64,"+frame} alt="Filtered Playwright browser view"/> :
          <p>Waiting for the first application page. Sign-in stays private.</p>}
        <p>Updates from your paired browser appear here. Form fields and images are hidden. Only filtered labels go to AI.</p>
      </section>}
      <div className="bn-studio-main" hidden={!!progress || showHistory}>
      {!progress && frame && <section className="bn-screen" aria-label="Browser session preview">
        <h3><MonitorPlay size={18} aria-hidden/>Last browser view</h3>
        <img src={"data:image/jpeg;base64,"+frame} alt="Final filtered browser view"/>
        <p>Exploration has stopped. This is the last captured view. Form fields and images are hidden.</p>
      </section>}
      {adding && <ExplorationAccount path={path} target={target} cancel={()=>setAdding(false)}
        saved={(result,id,role)=>{
          onTargetSaved(result); setSignIn(true); remembered.current=id; setExtra([]); setAccount(id); setRole(role); setAdding(false);
          setMessage("Test account saved and selected.");
        }}/>}
      <form key={resumeFrom?.id ?? "new"} hidden={adding || !!scope || !!progress || showHistory} onSubmit={prepare}>
        <fieldset disabled={busy} className="bn-compose">
          <div className="bn-methods" role="group" aria-label="Choose how to start">
            {methods.map(({id,label,hint,icon:Icon}) => <button key={id} type="button"
              aria-pressed={method === id} aria-label={label} disabled={editing}
              onClick={() => {
                if (method === id) return;
                setMethod(id); setError(""); setMessage(""); setFileError(""); setFocus("");
                setSignIn(false); setExtra([]); setAccount(""); setRunners([]);
              }}>
              <Icon size={21} aria-hidden/><span>{label}<small>{hint}</small></span>
              {method === id && <CheckCircle2 size={16} aria-hidden/>}
            </button>)}
          </div>
          {explore && !canExplore ? <p className="bn-warning">Only project maintainers can start a browser session. Ask a maintainer to explore this workflow.</p> : <>
            {importing && <RepositoryPicker cases={existing} catalog={catalog} ids={chosen} select={setChosen}/>}
            {objectiveWeb && <label className="bn-check"><input type="checkbox" checked={browser}
              onChange={e=>{setBrowser(e.target.checked); setSignIn(false); setExtra([]); setAccount("");}}/>Explore with Playwright before drafting</label>}
            {explore && <>
              <label>Application URL<input type="url" required value={url} maxLength={512} onChange={e => setUrl(e.target.value)}/></label>
              <div className="bn-explore">
                <div className="bn-access" role="group" aria-label="Application access">
                  <button type="button" aria-pressed={guest} onClick={()=>{
                    setSignIn(false); selectAccount(""); setError("");
                  }}>Without sign-in</button>
                  <button type="button" aria-pressed={signIn} onClick={()=>{
                    if (signIn) return;
                    setSignIn(true); setError("");
                    selectAccount(logins.find(a=>a.id===remembered.current)?.id ?? "");
                  }}>With sign-in</button>
                </div>
                <p>{guest ? "Explore public pages without sending a test account." : "Choose a saved account or add one for this project."}</p>
                <div className="bn-grid">
                  {runners.length ? <>
                  <label>Paired runner<select name="runner" required defaultValue={runners.length === 1 ? runners[0].id : ""}>
                    <option value="" disabled>Choose a runner</option>
                    {runners.map(r => <option value={r.id} key={r.id}>{r.name}</option>)}
                  </select></label>
                  </> : <p role="status">Waiting for an online Playwright runner.</p>}
                  {signIn && !!logins.length && <label>Sign in as<select required value={account} onChange={e=>selectAccount(e.target.value)}>
                    <option value="" disabled>Choose a test account</option>
                    {logins.map(a => <option key={a.id} value={a.id}>
                      {a.role}{accounts.some(other => other.id !== a.id && other.role === a.role) ? " · " + a.email : ""}
                    </option>)}
                  </select></label>}
                </div>
                {signIn && <div className="bn-account-tools">
                  <button type="button" className="secondary" disabled={editing} onClick={()=>{setAdding(true); setMessage(""); setError("");}}>
                    <Plus size={16} aria-hidden/>Add test account</button>
                </div>}
                <p>Use test data only. The preview hides form fields and images.</p>
                {account && accounts.some(a=>a.id!==account && a.credential_configured) && <div className="bn-guidance">
                  <strong>Continue with other roles</strong>
                  <p>Choose accounts in workflow order. Each starts a fresh browser session.</p>
                  {accounts.filter(a=>a.id!==account && a.credential_configured).map(a=>
                    <label key={a.id} className="bn-check"><input type="checkbox" checked={extra.includes(a.id)}
                      onChange={()=>setExtra(toggle(extra,a.id))}/>
                      {extra.includes(a.id) && (extra.indexOf(a.id)+2)+". "}{a.role} · {a.email}</label>)}
                </div>}
                {account && <p>{accounts.find(a => a.id === account)?.email} · Only the paired runner receives sign-in credentials. The model gets the role.</p>}
              </div>
            </>}
            {requirementsMode && !!requirements.length && <label>Reviewed requirement
              <select name="requirement" value={requirement} onChange={e => setRequirement(e.target.value)}>
                <option value="">Use a document or pasted text</option>
                {requirements.map(r => <option key={r.id} value={refValue(r)}>{r.title} · v{r.revision}</option>)}
              </select>
            </label>}
            {withDocument && <details className="bn-document bn-options" key={method} open={requirementsMode || !!documentText || undefined}>
              <summary><Paperclip size={16} aria-hidden/> {requirementsMode ? "Attach or paste requirements" : "Add requirements"}</summary>
              <p>Use a text PDF, DOCX, Markdown or TXT file up to 5 MB. For Jira or Confluence, paste the relevant text here. Links aren’t fetched.</p>
              <div className="bn-guide-row">
                <label className="bn-attach">
                  <Paperclip size={16} aria-hidden/>{fileName ? "Replace file" : "Choose file"}
                  <input type="file" accept=".txt,.md,.pdf,.docx" aria-label="Import requirements file" onChange={e => {
                    const file = e.target.files?.[0]; e.target.value = "";
                    if (file) void readRequirement(file);
                  }}/>
                </label>
                <span>{fileName}</span>
                {(fileError || documentText || fileName) && <button className="secondary" type="button"
                  onClick={() => {setDocumentText(""); setFileName(""); setFileError("");}}>Clear excerpt</button>}
              </div>
              {fileError && <p role="alert">{fileError}</p>}
              <label>Requirement excerpt<textarea rows={4} value={documentText}
                placeholder="Paste acceptance criteria or review the text from your document."
                onChange={e => {setDocumentText(e.target.value); setFileError("");}}/></label>
              <p role={documentText.length > 12000 ? "alert" : undefined}>{documentText.length.toLocaleString()} / 12,000 characters ·
                {documentText.length > 12000 ? " Shorten this excerpt before continuing." : " Remove sensitive information before continuing."}</p>
            </details>}
            <label>{method === "objective" ? "What should the test verify?" : importing ? "What should AI improve? (optional)"
              : explore ? "What should Playwright explore?" : "Coverage focus (optional)"}
              <textarea name="instructions" required={method === "objective" || explore} rows={method === "objective" ? 4 : 2}
                maxLength={2000} value={prompt} onChange={e => setPrompts({...prompts,[method]:e.target.value})}
                placeholder={method === "objective" ? "Add a product to the cart, refresh the page and verify the quantity stays the same."
                  : importing ? "For example, make the verification steps more specific."
                  : explore ? "Find the orders page and identify the available approval controls."
                  : "Include the approval boundary and permission checks."}/>
            </label>
            {!importing && <div className="bn-grid">
              <label>Test role
                <input name="role" required={!guest} maxLength={160} list="draft-roles" value={guest ? guestRole : role} readOnly={!!account} onChange={e => guest ? setGuestRole(e.target.value) : setRole(e.target.value)} placeholder={guest ? "Guest" : "Choose or enter a role"}/>
                <datalist id="draft-roles">{roles.map(role => <option key={role} value={role}/>)}</datalist>
              </label>
              {method === "objective" ? <label>Platform
                <select name="engine" value={module} onChange={e => {setModule(e.target.value); setSignIn(false); setExtra([]); setAccount("");}}>{engines.map(e => <option key={e}>{e}</option>)}</select>
              </label> : null}
            </div>}
            <div className="bn-tools">
              <Instructions restoreDefaults={!resumeFrom} path={path+"/ai/instructions"} selected={guidance} change={setGuidance} onEditing={setEditing}/>
              <details className="bn-options">
                <summary><SlidersHorizontal size={16} aria-hidden/> Test options</summary>
                <div className="bn-grid">
                  <label className={requirementsMode ? "" : "bn-wide"}>Feature or workflow
                    <input name="feature" maxLength={160} placeholder="Use the brief as the title" value={features[method] ?? ""}
                      onChange={e => setFeatures({...features,[method]:e.target.value})}/>
                  </label>
                  {requirementsMode && <label>Platform
                    <select name="engine" value={module} onChange={e => setModule(e.target.value)}>{engines.map(e => <option key={e}>{e}</option>)}</select>
                  </label>}
                  <label>Tenant scope (optional)<input name="tenant" defaultValue={resumeFrom?.brief.tenant??""} maxLength={160} placeholder="Tenant name for related tests" /></label>
            <ClassificationFields cases={existing} catalog={catalog} values={resumeFrom?.brief}/>
                  {!requirementsMode && !!requirements.length && <label className="bn-wide">Approved requirement (optional)
                    <select name="requirement" value={requirement} onChange={e => setRequirement(e.target.value)}><option value="">Use confirmed project rules</option>
                      {requirements.map(r => <option key={r.id} value={refValue(r)}>{r.title} · v{r.revision}</option>)}
                    </select>
                  </label>}
                </div>
              </details>
            </div>
            {message && <p role="status">{message}</p>}
            {editing && <p role="status">Save or cancel the open instruction before continuing.</p>}
            <div className="bn-actions bn-compose-footer">
              <div>
                <label className="bn-check"><input type="checkbox" checked={keep} onChange={e => setKeep(e.target.checked)}/>Save in my private history</label>
                <p>Keep passwords and keys out of the brief.</p>
              </div>
              {explore && !runners.length && <p className="bn-runner-help">Both options need an online Playwright runner. Start <code>python -m runner.explore</code> with your paired settings, then click Generate to check again.</p>}
              <button type="submit" disabled={editing || (importing && !selectedCases.length) ||
                (withDocument && (documentText.length > 12000 || !!fileError)) ||
                (!importing && !testRole) || (requirementsMode && !documentText.trim() && !requirement) ||
                (!requirementsMode && !importing && !prompt.trim())}
                className="primary">{busy ? "Preparing…" : explore ? "Generate exploration summary" : importing ? "Review import (" + selectedCases.length + ")" : "Review scope"}<ArrowRight size={16}/></button>
            </div>
          </>}
        </fieldset>
      </form>
      {scope && clarify && <section className="bn-review">
        <h3 tabIndex={-1} ref={heading}>Generation paused · {clarify.coverage_review.gaps.length} open {clarify.coverage_review.gaps.length===1 ? "question" : "questions"}</h3>
        {clarify.brief.keep_session && <p>Return through History before the deadline. Unsubmitted answers stay in this window.</p>}
        <CoverageReview plan={clarify.coverage_review} expires={clarify.expires_at}
          roles={[scope.draft.role,...(scope.draft.additional_roles ?? [])]} busy={busy}
          onResume={generate} onEdit={edit}/>
      </section>}
      {scope && !preview && !clarify && <section className="bn-review">
        <h3 tabIndex={-1} ref={heading}>{scope.pages.length ? "Review browser observations" : "Review scope"}</h3>
        <p>{scope.draft.instructions}</p>
        {scope.imports && <ImportReview items={scope.imports}/>}
        {scope.draft.requirement_text && <p>Using {scope.draft.requirement_text.length.toLocaleString()} characters of unreviewed text. Expected results still need reviewed rules.</p>}
        <fieldset disabled={busy}>
          {scope.pages.length > 0 && <>
            <details className="bn-results" open>
            <summary>Review &amp; edit exploration results</summary>
            <p><strong>Target URL</strong> · {scope.url}</p>
            <label>Overview
              <textarea rows={2} maxLength={600} value={focus} onChange={e=>{setFocus(e.target.value); setSummaryEdited(true);}}/>
            </label>
            {summaryEdited && <button type="button" className="secondary" onClick={()=>{
              setFocus(overview(scope.pages,pageIds,scope.draft.role)); setSummaryEdited(false);
            }}>Reset to selected pages</button>}
            {!frame && <p role="status">No browser image was received. The page observations below are still available.</p>}
            <h4><MonitorPlay size={17} aria-hidden/> Pages explored · {scope.pages.length} {scope.pages.length === 1 ? "page" : "pages"}</h4>
            <p>Include only relevant pages in the draft request. Labels describe navigation only.
              {scope.expires && <> Generate by {new Date(scope.expires).toLocaleTimeString()} or explore again.</>}</p>
            {scope.pages.map((page,i) => <label className="bn-pick" key={i}>
              <input type="checkbox" checked={pageIds.includes(i)} onChange={() => {
                  const ids=toggle(pageIds,i);
                  setPageIds(ids);
                  if (!summaryEdited) setFocus(overview(scope.pages,ids,scope.draft.role));
                }}/>
              <span><strong>Page {i+1} · {paths[i]}{page.role && " · "+page.role}</strong>{page.followed && <> · Followed {page.followed}</>}
                <small>Headings and controls · {page.controls.join(" · ") || "None"}</small>
                {!!page.buttons?.length && <small>Enabled buttons · {page.buttons.join(" · ")}</small>}
                {!!page.links.length && <small>Available links · {page.links.map((link,j)=>link+(page.earlier_links?.includes(j+1) ? " (earlier page)" : "")).join(" · ")}</small>}
                {page.limited && <small>Some labels were omitted. Check this page before continuing.</small>}</span>
            </label>)}
            </details>
          </>}
          <h4><BookOpenCheck size={17} aria-hidden/> Reviewed rules</h4>
          {scope.rules.map(r => <label className="bn-pick" key={r.source}>
            <input type="checkbox" checked={sources.includes(r.source)} onChange={() => setSources(toggle(sources,r.source))}/>
            <span>{r.rule}<small>{r.source}</small></span>
          </label>)}
          {!sources.length && <p className="bn-warning"><CircleHelp size={17} aria-hidden/>
            {scope.rules.length ? "Select a reviewed rule to ground expected results." : "No confirmed business rule matches this brief yet."} You can still generate draft scenarios. Expected results will stay blank where a business rule is needed, and the drafts will ask for clarification. Link an approved requirement in the brief or confirm a relevant rule in Project memory.</p>}
          {!scope.pages.length && <label>Additional focus (optional)
            <textarea rows={2} maxLength={600} value={focus} onChange={e=>setFocus(e.target.value)}
              placeholder="Check the exact limit. Ask whether tax counts toward it."/>
          </label>}
          {!!scope.pages.length && !pageIds.length && <p role="alert">Select at least one page to use for drafting.</p>}
          <div className="bn-actions">
            <button className="secondary" onClick={edit}>Edit brief</button>
            <button className="primary" disabled={!!scope.pages.length && !pageIds.length} onClick={()=>void generate()}><Sparkles size={16}/>{busy ? "Generating…" : scope.pages.length ? "Generate test cases" : "Generate drafts"}</button>
          </div>
        </fieldset>
      </section>}
      {preview && <section className="bn-preview">
        <h3 ref={heading} tabIndex={-1}>Review {cases.length} suggested {cases.length === 1 ? "case" : "cases"}</h3>
        <div className="bn-draft-stats">
          <span><BookOpenCheck size={16} aria-hidden/>{cases.filter(c => c.source).length} with a source</span>
          <span><CircleHelp size={16} aria-hidden/>Open questions · {cases.filter(c => c.question).length}</span>
          <span><Layers size={16} aria-hidden/>{units} units</span>
        </div>
        <details className="bn-explore">
          <summary>Sources and model usage</summary>
          {batches.flatMap((b,i)=>(b.knowledge ?? []).map(k=><p key={i+k.id}>Project knowledge used · {k.title} · v{k.revision}{k.module ? " · "+k.module : ""}</p>))}
          {batches.map((b,i) => <p key={i}>Batch {i+1} · {b.provider} · {b.model} · Policy v{b.policy_revision} · {b.rule_count} {b.rule_count === 1 ? "rule" : "rules"} · {b.input_units+b.output_units+(b.navigation_units??0)} units</p>)}
          {preview.observations?.map((p,i) => <p key={i}><b>Included page</b> · {[...p.controls,...p.links].join(" · ")}</p>)}
          {!preview.observations?.some(p => p.role) && preview.observations?.some(p => p.followed) && <p><strong>Suggested memory note</strong> · {account ? role : "The browser"} followed {preview.observations.map(p => p.followed).filter(Boolean).join(" → ")} to reach {preview.observations.at(-1)?.controls[0] || "the last page"}.</p>}
          <p>Confirm each step and expected result against the cited clause before approval. No test has run.</p>
        </details>
        {preview.coverage && <CoverageDetails coverage={preview.coverage}/>}
        {preview.coverage && batches.length>1 && <p>Step evidence covers the first batch. Additional drafts are text only and need manual review.</p>}
        <DraftReview cases={cases} saved={saved} selected={selected} recent={recent} select={setSelected}
          busy={busy} matches={matches}/>
        {scope?.draft.environment_revision !== target.revision ?
          <p className="bn-warning">This environment has changed. Review a new scope before adding scenarios.</p> :
          <details className="bn-more">
          <summary>Add more scenarios</summary>
          {preview.coverage ? <p>These extra drafts use text only and require manual confirmation. To check new controls in the browser, edit the instructions and explore again.</p>
            : <p>Keep these drafts and use your brief, selected rules and up to 20 recent draft titles.</p>}
          <label>What’s missing?
            <textarea disabled={busy} rows={2} maxLength={600} placeholder="Add cases for cancellations after partial delivery."
              value={feedback} onChange={e => setFeedback(e.target.value)}/>
          </label>
          <button className="secondary" disabled={busy || !feedback.trim()} onClick={()=>void generate()}><Plus size={16}/>{preview.coverage ? "Add text-only scenarios" : "Add scenarios"}</button>
        </details>}
        {message && <p role="status">{message}</p>}
        <div className="bn-actions">
          <button className="secondary" disabled={busy} onClick={edit}>Edit instructions</button>
          <button className="primary" disabled={busy || !selected.length} onClick={saveSelected}>
            {busy ? "Working…" : "Save selected drafts (" + selected.length + ")"}
          </button>
        </div>
      </section>}
      {error && <div className="bn-actions"><p role="alert">{error}</p>
        {!preview && <button className="secondary" onClick={settings}>Open settings</button>}
      </div>}
      </div>
      </div>
    </>}
  </div>;
}
