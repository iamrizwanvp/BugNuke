"use client";
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  Activity,
  Box,
  Braces,
  Bug,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  FileText,
  Gauge,
  Layers3,
  LayoutGrid,
  Menu,
  Monitor,
  Orbit,
  Play,
  Plus,
  Search,
  Settings2,
  Smartphone,
  Sparkles,
  X,
} from "lucide-react";
import {
  engines,
  fixtures,
  isRun,
  suites,
  type Engine,
  type Environment,
  type Run,
} from "../lib/workspace";

import { loadWorkspace, saveCase, saveManualRun } from "../lib/api";
import { CaseAuthor } from "./CaseAuthor";
import { OrderDecisions } from "./OrderDecisions";
import { CaseList } from "./CaseList";
import { selectFocus } from "../lib/select-focus";
import { GenerateCases } from "./GenerateCases";
import { newId, readCases, persistCase, type CaseSpec } from "../lib/business-cases";

import {
  loadSession,
  selectProject,
  signOut,
  ApiError,
  request,
  type Session,
} from "../lib/api";
import { SignIn } from "./SignIn";
import { RunnerSettings } from "./RunnerSettings";
import { EnvironmentSettings, type Target } from "./EnvironmentSettings";
import { APISettings } from "./APISettings";
import { Catalog } from "./Catalog";
import type { CatalogItem } from "../lib/catalog";
import { Memory } from "./Memory";
import { RunTools, type RetestPreview, type Defect } from "./RunTools";
import { Defects } from "./Defects";
import { AISettings } from "./AISettings";
import { Onboarding } from "./Onboarding";
const engineInfo = {
  "Web UI": { icon: Monitor, tool: "Playwright", shade: "blue" },
  "Mobile App": { icon: Smartphone, tool: "Appium", shade: "orchid" },
  API: { icon: Braces, tool: "HTTP assertions", shade: "mint" },
  Performance: { icon: Gauge, tool: "JMeter", shade: "amber" },
};
const sections = [
  { name: "Overview", icon: LayoutGrid },
  { name: "Test library", icon: Layers3 },
  { name: "Project catalog", icon: Box },
  { name: "Test runs", icon: Activity },
  { name: "Defects", icon: Bug },
  { name: "Reports", icon: FileText },
  { name: "Project memory", icon: Orbit },
] as const;
type Section = (typeof sections)[number]["name"] | "Settings";
const sectionLabel = (name: Section) =>
  name === "Test library" ? "Test repository" :
  name === "Test runs" ? "Execution center" : name;
type Sheet =
  | { type: "run"; run: Run }
  | {
      type: "new";
      queue?: CaseSpec[];
      total?: number;
      build?: string;
      suite?: string;
      engine?: Engine;
      spec?: CaseSpec;
      preview?: RetestPreview;
    }
  | { type: "author"; existing?: CaseSpec }
  | { type: "generate" }
  | { type: "search" }
  | null;
const seed = fixtures();
const storageKey = "bugnuke:manual-runs:v1";
const isPassing = (r: Run) => r.checks.every((c) => c.passed);
const formatTime = (value: string) =>
  new Intl.DateTimeFormat("en", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "UTC",
  }).format(new Date(value));
function EngineIcon({ engine }: { engine: Engine }) {
  const e = engineInfo[engine];
  return (
    <span className={"symbol " + e.shade}>
      <e.icon size={20} />
    </span>
  );
}
function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current;
    el?.showModal();
    return () => el?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
      aria-labelledby="dialog-title"
    >
      <div className="dialog-inner">
        <header>
          <h2 id="dialog-title">{title}</h2>
          <button className="icon" aria-label="Close dialog" onClick={close}>
            <X />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}
function Sculpture() {
  return (
    <div className="sculpture" aria-hidden="true">
      <div className="halo" />
      <div className="orbit-body">
        {Array.from({ length: 32 }, (_, i) => (
          <i
            key={i}
            style={{
              transform:
                "rotate(" +
                (-42 + i * 1.9) +
                "deg) translate(" +
                Math.sin((i / 31) * Math.PI) * 9 +
                "px," +
                (i * 0.45 - 8) +
                "px)",
              opacity: 0.74 + i * 0.006,
            }}
          />
        ))}
      </div>
      <span className="satellite one" />
      <span className="satellite two" />
    </div>
  );
}
function RunRows({ runs, open }: { runs: Run[]; open: (r: Run) => void }) {
  return (
    <div className="run-rows">
      {runs.map((r) => (
        <button className="run-row" key={r.id} onClick={() => open(r)}>
          <EngineIcon engine={r.engine} />
          <span className="run-name">
            <b>{r.name}</b>
            <small>
              {r.id} <span>·</span> {r.engine}
            </small>
          </span>
          <span className={"status " + (isPassing(r) ? "passed" : "failed")}>
            <i />
            {isPassing(r) ? "Passed" : "Failed"}
          </span>
          <time dateTime={r.time}>{formatTime(r.time)}</time>
          <ChevronRight className="row-end" size={15} />
        </button>
      ))}
      {!runs.length && <p className="empty">No runs match this selection.</p>}
    </div>
  );
}
function ManualForm({
  environment,
  live,
  initial,
  save,
}: {
  environment: Environment;
  live: boolean;
  initial: {
    queue?: CaseSpec[];
    build?: string;
    suite?: string;
    engine?: Engine;
    spec?: CaseSpec;
    preview?: RetestPreview;
  };
  save: (r: Run) => void;
}) {
  const [engine, setEngine] = useState<Engine>(initial.engine ?? "Web UI");
  const [name, setName] = useState(initial.suite ?? suites[engine][0]);
  const effectiveEnvironment =
    initial.preview?.manifest.environment ?? environment;
  const [runId] = useState(
    () => "MAN-" + (initial.preview?.run_id ?? newId()),
  );
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const detailed = initial.spec?.steps;
    const expected = initial.spec?.then ?? String(data.get("expected")).trim();
    const actual = detailed?.length
      ? "Step outcomes recorded"
      : String(data.get("actual")).trim();
    if (!expected || !actual) return;
    const recordedChecks = detailed?.length
      ? detailed.map((step, index) => ({
          name: step.action,
          expected: step.expected,
          actual: String(data.get("observed-" + index)).trim(),
          passed: data.get("outcome-" + index) === "Passed",
        }))
      : [
          {
            name: initial.spec?.when ?? "Manual verification",
            expected,
            actual,
            passed: data.get("verdict") === "Passed",
          },
        ];
    save({
      id: runId,
      name,
      engine,
      environment: effectiveEnvironment,
      preview_token: initial.preview?.token,
      build: live
        ? String(data.get("build")).trim()
        : environment === "Staging"
          ? "2.8.0"
          : "2.9.0-dev",
      time: new Date().toISOString(),
      businessCase: initial.spec,
      checks: recordedChecks,
    });
  }
  return (
    <form className="bn-form bn-manual" onSubmit={submit}>
      <p className="hint">
        Record a manual check in {effectiveEnvironment}.{" "}
        {live
          ? "The server stores the observation with the approved case revision."
          : "Results are saved in this browser."}
      </p>
      <div className="bn-grid">
      <label>
        Platform
        <select
          disabled={!!initial.spec}
          value={engine}
          onChange={(e) => {
            const m = e.target.value as Engine;
            setEngine(m);
            setName(suites[m][0]);
          }}
        >
          {engines.map((m) => (
            <option key={m}>{m}</option>
          ))}
        </select>
      </label>
      <label>
        Test case
        <select
          disabled={!!initial.spec}
          value={name}
          onChange={(e) => setName(e.target.value)}
        >
          {(initial.spec ? [initial.spec.title] : suites[engine]).map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </label>
      {live && (
        <label>
          Build under test
          <input
            name="build"
            defaultValue={initial.preview?.manifest.build ?? initial.build}
            readOnly={!!initial.preview}
            maxLength={160}
            required
            pattern=".*\S.*"
            placeholder="e.g. ERP 2.8.1"
          />
        </label>
      )}
      </div>
      {initial.spec && (
        <div className="case-context">
          <b>{initial.spec.title}{initial.spec.revision && " · v" + initial.spec.revision}</b>
          <p>{initial.spec.actor}</p>
          <p>{initial.spec.given}</p>
          <p>{initial.spec.when}</p>
          <small>
            {initial.spec.source} · {initial.spec.rule}
          </small>
        </div>
      )}
      {initial.spec?.steps?.length ? (
        initial.spec.steps.map((step, index) => (
          <fieldset className="manual-step" key={index}>
            <legend>
              Step {index + 1} · {step.actor || initial.spec?.actor}
            </legend>
            <b>{step.action}</b>
            <p>Expected {step.expected}</p>
            <label>
              Observed result for step {index + 1}
              <input
                name={"observed-" + index}
                required
                maxLength={600}
                pattern=".*\S.*"
              />
            </label>
            <label>
              Outcome for step {index + 1}
              <select name={"outcome-" + index} required defaultValue="">
                <option value="" disabled>
                  Choose outcome
                </option>
                <option>Passed</option>
                <option>Failed</option>
              </select>
            </label>
          </fieldset>
        ))
      ) : (
        <>
          <label>
            Expected result
            <input
              name="expected"
              defaultValue={initial.spec?.then}
              readOnly={!!initial.spec}
              required
              maxLength={300}
              pattern=".*\S.*"
              placeholder="What should happen?"
            />
          </label>
          <label>
            Observed result
            <input
              name="actual"
              required
              maxLength={300}
              pattern=".*\S.*"
              placeholder="What did you observe?"
            />
          </label>
          <label>
            Outcome
            <select name="verdict" required defaultValue="">
              <option value="" disabled>Choose outcome</option>
              <option>Passed</option>
              <option>Failed</option>
            </select>
          </label>
        </>
      )}
      <button className="primary" type="submit">
        <Check size={16} />
        {initial.queue?.length ? "Save and continue" : "Save result"}
      </button>
    </form>
  );
}
export function Workspace() {
  const [section, setSection] = useState<Section>("Overview"),
    [env, setEnv] = useState<Environment>("Staging"),
    [sheet, setSheet] = useState<Sheet>(null),
    [menu, setMenu] = useState(false),
    [module, setModule] = useState<Engine | "All">("All"),
    [search, setSearch] = useState(""),
    [defects, setDefects] = useState<Defect[]>([]),
    [catalog, setCatalog] = useState<CatalogItem[]>([]),
    [businessCases, setBusinessCases] = useState<CaseSpec[]>([]),
    [session, setSession] = useState<Session | null>(null),
    [projectId, setProjectId] = useState(""),
    [mode, setMode] = useState<
      "loading" | "live" | "demo" | "offline" | "auth"
    >("loading"),
    [saving, setSaving] = useState(false),
    [manual, setManual] = useState<Run[]>([]),
    [motion, setMotion] = useState(true),
    [notice, setNotice] = useState("");
  const [targets, setTargets] = useState<Target[]>([]);
  const [onboarding, setOnboarding] = useState(false);
  function chooseEnvironment(id: string, name: Environment) {
    setEnv(name);
    try { localStorage.setItem("bugnuke:environment:" + id, name); } catch {}
  }
  function applyTargets(id: string, values: Target[]) {
    setTargets(values);
    let preferred = "";
    let skipped = false;
    try {
      preferred = localStorage.getItem("bugnuke:environment:" + id) ?? "";
      skipped = localStorage.getItem("bugnuke:onboarding:" + id) === "complete";
      localStorage.setItem("bugnuke:project", id);
    } catch {}
    setEnv(values.find(t => t.name === preferred)?.name ?? values.find(t => t.name === "QA")?.name ?? values[0]?.name ?? "QA");
    setOnboarding(!skipped && values.length === 0);
  }
  function savedTarget(saved: Target) {
    setTargets(prev => [...prev.filter(t => t.name !== saved.name), saved]);
    chooseEnvironment(projectId, saved.name);
    setNotice(saved.name + " configuration saved.");
  }
  useEffect(() => {
    let active = true;
    try {
      setMotion(localStorage.getItem("bugnuke:motion") !== "off");
    } catch {}
    if (document.querySelector('meta[name="bugnuke-api"]')) {
      loadSession()
        .then(async (current) => {
          if (!active) return;
          let remembered = "";
          try { remembered = localStorage.getItem("bugnuke:project") ?? ""; } catch {}
          const chosen = current.projects.find(p => p.id === remembered)?.id ?? current.projects[0]?.id;
          if (!chosen) throw new Error("No project membership available.");
          selectProject(chosen);
          const data = await loadWorkspace();
          const entries = await request<CatalogItem[]>(
            "/projects/" + chosen + "/catalog",
          );
          const defectEntries = await request<Defect[]>(
            "/projects/" + chosen + "/defects",
          );
          if (active) {
            setSession(current);
            setProjectId(chosen);
            setDefects(defectEntries);
            setCatalog(entries);
            setBusinessCases(data.cases);
            setManual(data.runs);
            const environments = await request<Target[]>("/projects/" + chosen + "/environments");
            if (!active) return;
            applyTargets(chosen, environments);
            setMode("live");
          }
        })
        .catch((error) => {
          if (active)
            setMode(
              error instanceof ApiError && error.status === 401
                ? "auth"
                : "offline",
            );
        });
      return () => {
        active = false;
      };
    }
    setMode("demo");
    try {
      setBusinessCases(readCases());
      const raw = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
      if (Array.isArray(raw)) setManual(raw.filter(isRun));
    } catch {
      setNotice("Saved preferences could not be loaded.");
    }
  }, []);
  useEffect(() => {
    function expired() {
      setSession(null);
      setSheet(null);
      setBusinessCases([]);
      setManual([]);
      setMode("auth");
    }
    window.addEventListener("bugnuke:session-expired", expired);
    function key(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearch("");
        setSheet({ type: "search" });
      }
      if (e.key === "Escape") setMenu(false);
    }
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("keydown", key);
      window.removeEventListener("bugnuke:session-expired", expired);
    };
  }, []);
  async function openProject(id: string, current = session) {
    setMode("loading");
    setNotice("");
    setSheet(null);
    setMenu(false);
    setSection("Overview");
    setModule("All");
    selectProject(id);
    try {
      const data = await loadWorkspace();
      const entries = await request<CatalogItem[]>(
        "/projects/" + id + "/catalog",
      );
      setSession(current);
      setProjectId(id);
      setDefects(await request<Defect[]>("/projects/" + id + "/defects"));
      setCatalog(entries);
      setBusinessCases(data.cases);
      setManual(data.runs);
      const environments = await request<Target[]>("/projects/" + id + "/environments");
      applyTargets(id, environments);
      setMode("live");
    } catch (e) {
      setMode(e instanceof ApiError && e.status === 401 ? "auth" : "offline");
    }
  }
  const selected = session?.projects.find((p) => p.id === projectId);
  const canWrite = !session || selected?.role !== "viewer";
  const canApprove =
    !session ||
    selected?.role === "maintainer" ||
    selected?.role === "reviewer";
  const live = mode === "live";
  const runs = [...manual, ...(live ? [] : seed)]
      .filter((r) => r.environment === env)
      .sort((a, b) => b.time.localeCompare(a.time)),
    checks = runs.flatMap((r) => r.checks),
    passed = checks.filter((c) => c.passed).length,
    failures = runs.filter((r) => !isPassing(r));
  const build = live ? "All builds" : env === "Staging" ? "2.8.0" : "2.9.0-dev",
    rate = checks.length ? ((100 * passed) / checks.length).toFixed(1) : "—";
  const navigate = (s: Section) => {
    setSection(s);
    setMenu(false);
    setModule("All");
    window.scrollTo({ top: 0 });
  };
  const open = (r: Run) => setSheet({ type: "run", run: r });
  async function save(r: Run) {
    if (saving) return;
    setSaving(true);
    setNotice("");
    try {
      if (live) {
        const saved = await saveManualRun(r);
        setManual((previous) => [
          saved,
          ...previous.filter((item) => item.id !== saved.id),
        ]);
        advance(saved);
      } else {
        const stored = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
        const prev: Run[] = Array.isArray(stored) ? stored.filter(isRun) : [];
        const next = [r, ...prev.filter((item) => item.id !== r.id)];
        localStorage.setItem(storageKey, JSON.stringify(next));
        setManual(next);
        advance(r);
      }
    } catch (err) {
      setNotice(
        err instanceof Error ? err.message : "The result could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  }
  function advance(saved: Run) {
    const spec = sheet?.type === "new" && sheet.queue?.[0];
    if (sheet?.type === "new" && spec) {
      setSheet({...sheet, spec, suite: spec.title, engine: spec.engine,
        build: saved.build, queue: sheet.queue?.slice(1)});
    } else {
      if (sheet?.type === "new" && sheet.total) setNotice(sheet.total + " manual results recorded.");
      setSheet({ type: "run", run: saved });
    }
  }
  async function recordCase(c: CaseSpec) {
    if (saving) return;
    setSaving(true);
    setNotice("");
    try {
      if (live) {
        const saved = await saveCase(c);
        setBusinessCases((prev) => [
          saved,
          ...prev.filter((x) => x.id !== saved.id),
        ]);
      } else setBusinessCases(persistCase(c));
      setModule(c.engine);
      setNotice(c.approved ? "Case approved." : "Draft saved.");
      setSheet(null);
    } catch (err) {
      setNotice(
        err instanceof Error ? err.message : "The case could not be saved.",
      );
    } finally {
      setSaving(false);
    }
  }
  if (mode === "auth")
    return (
      <SignIn
        done={(current) => void openProject(current.projects[0].id, current)}
      />
    );
  if (mode === "loading" || mode === "offline")
    return (
      <main className="app">
        <section className="panel">
          <h1>BugNuke</h1>
          <p role="status" className="hint">
            {mode === "loading"
              ? "Opening workspace…"
              : "The workspace is unavailable. Check the API and database connection."}
          </p>
          {mode === "offline" && (
            <button
              className="secondary"
              onClick={() => window.location.reload()}
            >
              Reconnect
            </button>
          )}
        </section>
      </main>
    );
  const target = targets.find(t => t.name === env);
  if (live && onboarding && selected?.role === "maintainer") {
    return <Onboarding project={selected} done={(saved) => {
      if (saved) savedTarget(saved);
      setOnboarding(false);
      try { localStorage.setItem("bugnuke:onboarding:" + projectId, "complete"); } catch {}
      navigate("Test library");
    }}/>;
  }
  const nav = (
    <>
      <div className="nav-label">Workspace</div>
      {sections.filter((s) => s.name === "Overview").map((s) => (
        <button className={"nav-item " + (s.name === section ? "active" : "")} key={s.name} onClick={() => navigate(s.name)} aria-current={s.name === section ? "page" : undefined}>
          <s.icon size={19} />{sectionLabel(s.name)}
        </button>
      ))}
      <div className="nav-label">Quality management</div>
      {sections.filter((s) => ["Test runs", "Test library", "Project catalog", "Defects", "Reports"].includes(s.name)).map((s) => (
        <button
          className={"nav-item " + (s.name === section ? "active" : "")}
          key={s.name}
          onClick={() => navigate(s.name)}
          aria-current={s.name === section ? "page" : undefined}
        >
          <s.icon size={19} />
          {sectionLabel(s.name)}
          {s.name === "Defects" &&
            (live
              ? defects.filter((d) => !["closed", "rejected"].includes(d.state))
                  .length
              : failures.length) > 0 && (
              <span className="count">
                {live
                  ? defects.filter(
                      (d) => !["closed", "rejected"].includes(d.state),
                    ).length
                  : failures.length}
              </span>
            )}
        </button>
      ))}
      <div className="nav-label">Intelligence</div>
      {sections.filter((s) => s.name === "Project memory").map((s) => (
        <button className={"nav-item " + (s.name === section ? "active" : "")} key={s.name} onClick={() => navigate(s.name)} aria-current={s.name === section ? "page" : undefined}>
          <s.icon size={19} />{sectionLabel(s.name)}
        </button>
      ))}
      <div className="nav-base">
        <div className="nav-label">Infrastructure</div>
        <button
          className={"nav-item " + (section === "Settings" ? "active" : "")}
          onClick={() => navigate("Settings")}
        >
          <Settings2 size={19} />
          Settings
        </button>
        <div className="profile">
          <span>
            {session ? session.user.name.slice(0, 2).toUpperCase() : "AP"}
          </span>
          <div>
            <b>{session?.user.name ?? "Aparna"}</b>
            <small>{selected?.role ?? "QA workspace"}</small>
          </div>
        </div>
        {session && (
          <button
            className="text-link"
            onClick={async () => {
              try {
                await signOut();
                setSession(null);
                setSheet(null);
                setMode("auth");
              } catch (e) {
                setNotice(
                  e instanceof Error ? e.message : "Could not sign out.",
                );
              }
            }}
          >
            Sign out
          </button>
        )}
      </div>
    </>
  );
  const title = section === "Overview" ? `Good morning, ${session?.user.name.split(" ")[0] ?? "QA team"}` : sectionLabel(section);
  return (
    <div className={"app " + (!motion ? "still" : "")}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className="demo-titlebar" aria-label="BugNuke workspace window">
        <span className="window-dots" aria-hidden="true"><i/><i/><i/></span>
        <strong>BUGNUKE</strong>
        <span className="window-caption">Quality workspace</span>
        <span className="window-state">{live ? "Live workspace" : "Demo workspace"}</span>
      </div>
      <div className="shell">
        <aside className="sidebar">
          <div className="side-brand"><span className="side-brand-mark">B</span><span><b>BUGNUKE</b><small>QUALITY COMMAND CENTER</small></span></div>
          <div className="workspace-switch"><span className="workspace-mark">{selected?.name?.slice(0,1).toUpperCase() ?? "E"}</span><span><b>{selected?.name ?? "ERP workspace"}</b><small>{selected?.organization ?? "Local demo"}</small></span></div>
          {nav}
        </aside>
        {menu && <nav className="mobile-nav">{nav}</nav>}
        <main id="main">
      <header className="topbar">
        <div className="top-breadcrumb">
          <span>{selected?.organization ?? "Workspace"}</span><ChevronRight size={13}/><b>{sectionLabel(section)}</b>
        </div>
        <div className="project toolbar-picker">
          {session && <>
            <select
              aria-label="Project"
              value={projectId}
              onPointerDown={(e) => { e.currentTarget.dataset.pointer = "true"; }}
              onKeyDown={(e) => { delete e.currentTarget.dataset.pointer; }}
              onBlur={(e) => { delete e.currentTarget.dataset.pointer; }}
              onChange={(e) => void openProject(e.target.value)}
            >
              {session.projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
            <ChevronDown size={14} aria-hidden="true" />
          </>}
        </div>
        <div className="top-actions">
          <button
            className="search-button"
            onClick={() => {
              setSearch("");
              setSheet({ type: "search" });
            }}
            aria-label="Search runs"
          >
            <Search size={16} />
            <span>Search runs</span>
            <kbd>Ctrl K</kbd>
          </button>
          <div className="env toolbar-picker">
            <i />
            <select
              aria-label="Environment"
              value={env}
              onPointerDown={(e) => { e.currentTarget.dataset.pointer = "true"; }}
              onKeyDown={(e) => { delete e.currentTarget.dataset.pointer; }}
              onBlur={(e) => { delete e.currentTarget.dataset.pointer; }}
              onChange={(e) => chooseEnvironment(projectId, e.target.value as Environment)}
            >
              {live && <option>QA</option>}
              <option>Staging</option>
              <option>Sandbox</option>
            </select>
            <ChevronDown size={13} />
          </div>
          <button
            className="icon menu-toggle"
            aria-label="Open navigation"
            aria-expanded={menu}
            onClick={() => setMenu(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
        </div>
      </header>

          <div className="page-heading">
            <div>
              <div className="crumb">
                Workspace <ChevronRight size={12} /> {section}
              </div>
              <h1>{title}</h1>
              {section === "Overview" && <p className="heading-subtitle">Here’s what’s happening across your quality workspace today.</p>}
            </div>
            {live && section === "Test library" && canWrite && <button
              className="bn-generate-button" onClick={() => { setNotice(""); setSheet({type:"generate"}); }}>
              <Sparkles size={17}/> Generate with AI
            </button>}
            {(section === "Overview" || section === "Test runs" || section === "Test library") && <button
              className="primary"
              disabled={!canWrite}
              onClick={() => {
                setNotice("");
                if (live && section !== "Test library") {
                  navigate("Test library");
                  return;
                }
                setSheet(
                  section === "Test library"
                    ? { type: "author" }
                    : { type: "new" },
                );
              }}
            >
              <Plus size={16} />
              {section === "Test library" ? "Create case" : "New run"}
            </button>}
          </div>
          {section === "Overview" && (
            <div className="command-overview">
              <div className="project-strip">
                <span className="strip-mark">{selected?.name?.slice(0,1).toUpperCase() ?? "E"}</span>
                <span><b>{selected?.name ?? "ERP workspace"}</b><small>{selected?.organization ?? "Local demo"} / {env}</small></span>
                <span className="strip-state">{live ? "Workspace connected" : "Demo data"}</span>
                <button className="secondary" onClick={() => navigate("Settings")}>Manage project <ChevronRight size={14}/></button>
              </div>
              <div className="overview-stats">
                <div className="panel stat-card"><span>Total test cases <Layers3 size={17}/></span><strong>{businessCases.length}</strong><small>{businessCases.filter(c => c.approved).length} approved</small></div>
                <div className="panel stat-card"><span>Execution pass rate <CheckCircle2 size={17}/></span><strong>{rate}{checks.length ? "%" : ""}</strong><small>{passed} of {checks.length} checks passed</small></div>
                <div className="panel stat-card"><span>Open defects <Bug size={17}/></span><strong>{live ? defects.filter(d => !["closed", "rejected"].includes(d.state)).length : failures.length}</strong><small>Need review or verification</small></div>
                <div className="panel stat-card"><span>Recorded runs <Activity size={17}/></span><strong>{runs.length}</strong><small>{env} environment</small></div>
              </div>
              <div className="overview-middle">
                <section className="panel activity-chart">
                  <div className="panel-title"><div><h2>Execution health</h2><small>Latest recorded test results</small></div></div>
                  {runs.length ? <div className="result-bars" role="img" aria-label={`${runs.slice(0, 14).filter(isPassing).length} passed of ${Math.min(runs.length,14)} latest runs`}>
                    {runs.slice(0, 14).reverse().map(r => <span key={r.id} className={isPassing(r) ? "bar-pass" : "bar-fail"} title={`${r.name}: ${isPassing(r) ? "passed" : "failed"}`}/>)}
                  </div> : <p className="empty">Record a test run to see execution health.</p>}
                  <div className="chart-legend"><span><i className="legend-pass"/>Passed</span><span><i className="legend-fail"/>Needs attention</span></div>
                </section>
                <section className="panel workflow-card">
                  <div className="panel-title"><div><h2>Your QA workflow</h2><small>Project progress at a glance</small></div></div>
                  <div className="workflow-steps">
                    <button onClick={() => navigate("Settings")}><span className="step-dot">1</span>Setup<small>{selected ? "Ready" : "Review"}</small></button>
                    <button onClick={() => navigate("Test library")}><span className="step-dot">2</span>Plan<small>{businessCases.length} cases</small></button>
                    <button onClick={() => navigate("Test runs")}><span className="step-dot">3</span>Execute<small>{runs.length} runs</small></button>
                    <button onClick={() => navigate("Defects")}><span className="step-dot">4</span>Review<small>{live ? defects.length : failures.length} defects</small></button>
                    <button onClick={() => navigate("Reports")}><span className="step-dot">5</span>Report<small>View results</small></button>
                  </div>
                </section>
              </div>
              <div className="overview-bottom">
                <section className="panel recent"><div className="panel-title"><div><h2>Recent test activity</h2><small>Latest test executions across your project</small></div><button className="text-link" onClick={() => navigate("Test runs")}>View all <ChevronRight size={14}/></button></div><RunRows runs={runs.slice(0, 5)} open={open}/></section>
                <section className="panel modules"><div className="panel-title"><div><h2>Testing modules</h2><small>Choose a platform to inspect cases</small></div></div>{engines.map(m => <button className="module-row" key={m} onClick={() => {navigate("Test library");setModule(m)}}><EngineIcon engine={m}/><span><b>{m}</b><small>{engineInfo[m].tool}</small></span><ChevronRight size={16}/></button>)}</section>
              </div>
            </div>
          )}
          {(section === "Test runs" || section === "Test library") && (
            <section className={section === "Test library" ? "bn-library" : "panel full settings-page"}>
              {section === "Test runs" && <div className="execution-engines">{engines.map(m => <button key={m} onClick={() => setModule(m)} aria-pressed={module === m}><EngineIcon engine={m}/><span><b>{m}</b><small>{engineInfo[m].tool}</small></span></button>)}</div>}
              {section === "Test runs" && <div className="panel-title execution-title"><div><h2>Recent executions</h2><small>Recorded results remain linked to their case revision</small></div></div>}
              <div className="tabs" aria-label="Filter by platform">
                {(["All", ...engines] as const).map((m) => (
                  <button
                    aria-pressed={module === m}
                    key={m}
                    onClick={() => setModule(m)}
                  >
                    {m}
                  </button>
                ))}
              </div>
              {section === "Test runs" ? (
                <RunRows
                  runs={runs.filter(
                    (r) => module === "All" || r.engine === module,
                  )}
                  open={open}
                />
              ) : (
                <div className="library repository-list">
                  {live && selected && canWrite && <OrderDecisions key={selected.id} project={selected.id}
                    catalog={catalog} cases={businessCases} openCatalog={() => navigate("Project catalog")}
                    onSaved={item => {
                      setModule("All");
                      setBusinessCases(prev => [item, ...prev.filter(c => c.id !== item.id)]);
                    }}/>}
                  <CaseList
                    key={projectId}
                    project={projectId}
                    projectName={selected?.name ?? "ERP workspace"}
                    catalog={catalog}
                    onSuite={entry => {setNotice(""); setCatalog(prev => [entry, ...prev]);}}
                    cases={businessCases}
                    platform={module}
                    resetPlatform={() => setModule("All")}
                    live={live}
                    canWrite={canWrite}
                    edit={existing => {setNotice(""); setSheet({type: "author", existing});}}
                    record={([spec,...queue]) => {
                      setNotice("");
                      setSheet({type: "new", suite: spec.title, engine: spec.engine, spec,
                        queue, total: queue.length ? queue.length + 1 : undefined});
                    }}
                  />
                  {!live &&
                    engines
                      .filter((e) => module === "All" || module === e)
                      .flatMap((m) =>
                        suites[m].map((n) => (
                          <button
                            className="suite"
                            key={n}
                            onClick={() =>
                              setSheet({ type: "new", engine: m, suite: n })
                            }
                          >
                            <EngineIcon engine={m} />
                            <span>
                              <b>{n}</b>
                              <small>
                                {m} · {engineInfo[m].tool}
                              </small>
                            </span>
                            <Play size={16} />
                          </button>
                        )),
                      )}
                </div>
              )}
            </section>
          )}
          {section === "Defects" &&
            (selected ? (
              <Defects
                project={selected}
                items={defects}
                runs={manual}
                reload={async () =>
                  setDefects(
                    await request<Defect[]>(
                      "/projects/" + selected.id + "/defects",
                    ),
                  )
                }
                open={open}
              />
            ) : (
              <>
                {section === "Defects" && (
                  <section className="panel full">
                    <h2>Failures to investigate</h2>
                    <p className="hint">
                      Open a failed run to compare its expected and observed
                      results.
                    </p>
                    <RunRows runs={failures} open={open} />
                  </section>
                )}
              </>
            ))}
          {section === "Reports" && (
            <section className="panel full">
              <div className="report-heading"><div><h2>{selected?.name ?? "ERP workspace"} · QA health report</h2><p className="hint">{env} · {runs.length} recorded runs · {build}</p></div></div>
              <div className="report-stats">
                <div><small>Execution pass rate</small><strong>{rate}{checks.length ? "%" : ""}</strong><span>{passed} of {checks.length} checks passed</span></div>
                <div><small>Approved test cases</small><strong>{businessCases.filter(c => c.approved).length}</strong><span>of {businessCases.length} cases</span></div>
                <div><small>Open defects</small><strong>{live ? defects.filter(d => !["closed", "rejected"].includes(d.state)).length : failures.length}</strong><span>Require review</span></div>
                <div><small>Recorded runs</small><strong>{runs.length}</strong><span>{env} environment</span></div>
              </div>
              <h2 className="report-section-title">Results by testing module</h2>
              {engines.map((m) => {
                const group = runs.filter((r) => r.engine === m);
                return (
                  <div className="report-line" key={m}>
                    <EngineIcon engine={m} />
                    <b>{m}</b>
                    <span>
                      {group.filter(isPassing).length} of {group.length} runs
                      passed
                    </span>
                  </div>
                );
              })}
              <button
                className="secondary"
                onClick={() => {
                  const url = URL.createObjectURL(
                    new Blob(
                      [
                        JSON.stringify(
                          {
                            project: selected?.name ?? "ERP workspace",
                            environment: env,
                            build,
                            generatedAt: new Date().toISOString(),
                            runs,
                          },
                          null,
                          2,
                        ),
                      ],
                      { type: "application/json" },
                    ),
                  );
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = "BugNuke-" + env + "-report.json";
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(url), 1000);
                }}
              >
                <FileText size={16} />
                Export report
              </button>
            </section>
          )}
          {section === "Project catalog" &&
            (selected ? (
              <Catalog
                project={selected}
                items={catalog}
                cases={businessCases}
                reload={async () =>
                  setCatalog(
                    await request<CatalogItem[]>(
                      "/projects/" + selected.id + "/catalog",
                    ),
                  )
                }
              />
            ) : (
              <section className="panel">
                <p>Project catalog is available in the server workspace.</p>
              </section>
            ))}
          {section === "Project memory" &&
            (selected ? (
              <Memory key={selected.id} project={selected} catalog={catalog} />
            ) : (
              <section className="panel">
                <p>Project memory is available in the server workspace.</p>
              </section>
            ))}
          {section === "Settings" && (
            <section className="panel full">
              <h2>Workspace preferences</h2>
              {selected && (
                <EnvironmentSettings
                  key={selected.id + env + (target?.revision ?? 0)}
                  value={target}
                  onSaved={savedTarget}
                  onEnvironment={name => chooseEnvironment(projectId, name)}
                  project={selected.id}
                  environment={env}
                  editable={selected.role === "maintainer"}
                />
              )}
              {selected && (
                <RunnerSettings
                  key={selected.id}
                  project={selected.id}
                  editable={selected.role === "maintainer"}
                />
              )}
              {selected && <APISettings project={selected.id} editable={selected.role !== "viewer"} />}
              {session && selected && (
                <div className="workspace-access">
                  <p className="hint">
                    {selected.organization} · {selected.role}
                  </p>
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const form = e.currentTarget;
                      const data = new FormData(form);
                      try {
                        const created = await request<{ id: string }>(
                          "/organizations/" +
                            selected.organization_id +
                            "/projects",
                          { name: String(data.get("name")) },
                          "POST",
                        );
                        const current = await loadSession();
                        await openProject(created.id, current);
                      } catch (err) {
                        setNotice(
                          err instanceof Error
                            ? err.message
                            : "Could not create project.",
                        );
                      }
                    }}
                  >
                    <label>
                      New project name
                      <input name="name" required maxLength={100} />
                    </label>
                    <button className="secondary">Create project</button>
                  </form>
                  {selected.role === "maintainer" && (
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        const form = e.currentTarget;
                        const data = new FormData(form);
                        try {
                          await request(
                            "/projects/" + selected.id + "/members",
                            {
                              email: String(data.get("email")),
                              role: String(data.get("role")),
                            },
                          );
                          setNotice("Project access updated.");
                          form.reset();
                        } catch (err) {
                          setNotice(
                            err instanceof Error
                              ? err.message
                              : "Could not change access.",
                          );
                        }
                      }}
                    >
                      <label>
                        Registered team member
                        <input name="email" type="email" required />
                      </label>
                      <label>
                        Project role
                        <select name="role">
                          <option value="viewer">Viewer</option>
                          <option value="author">Author</option>
                          <option value="reviewer">Reviewer</option>
                          <option value="maintainer">Maintainer</option>
                        </select>
                      </label>
                      <button className="secondary">Update access</button>
                    </form>
                  )}
                </div>
              )}
              <div className="setting">
                <div>
                  <b>Interface motion</b>
                  <small>
                    Animate the release health visual and panel transitions.
                  </small>
                </div>
                <button
                  className="secondary"
                  aria-pressed={motion}
                  onClick={() => {
                    setMotion(!motion);
                    try {
                      localStorage.setItem(
                        "bugnuke:motion",
                        motion ? "off" : "on",
                      );
                    } catch {
                      setNotice("Preference applies to this visit only.");
                    }
                  }}
                >
                  {motion ? "Enabled" : "Disabled"}
                </button>
              </div>
              <p className="hint">
                Your device’s reduced-motion preference takes priority.
              </p>
            </section>
          )}
          {section === "Settings" && selected && <AISettings key={selected.id} project={selected.id} editable={selected.role === "maintainer"} />}
          <footer>
            <span>
              <span className="footer-dot" />
              {live ? "Local development workspace" : "Demo workspace"}
            </span>
            <span>
              {live ? build : "Build " + build} <i /> {env}
            </span>
          </footer>
        </main>
      </div>
      {notice && !sheet && (
        <div className="notice" role="alert">
          {notice}
          <button
            className="icon"
            onClick={() => setNotice("")}
            aria-label="Dismiss message"
          >
            <X size={15} />
          </button>
        </div>
      )}
      {sheet && (
        <Dialog
          key={sheet.type === "new" ? sheet.queue?.length : sheet.type}
          title={
            sheet.type === "generate" ? "Create tests with AI" : sheet.type === "author"
              ? sheet.existing?.revision ? "Review test case" : "Create test case"
              : sheet.type === "new"
                ? sheet.total ? "Manual retest · " + (sheet.total - (sheet.queue?.length ?? 0)) + " of " + sheet.total : "New manual run"
                : sheet.type === "search"
                  ? "Search runs"
                  : sheet.run.name
          }
          close={() => {
            if (!saving) {
              setNotice("");
              setSheet(null);
            }
          }}
        >
          {notice && <p role="alert">{notice}</p>}
          <fieldset className="editor-fields" disabled={saving} {...selectFocus}>
            {sheet.type === "generate" && selected && (
              <GenerateCases onTargetSaved={saved => setTargets(prev => [...prev.filter(t => t.name !== saved.name), saved])} key={projectId + env} canExplore={selected.role === "maintainer"} project={projectId} name={selected.name} target={target}
                environment={env} engine={module === "All" ? "Web UI" : module}
                catalog={catalog} existing={businessCases} setSaving={setSaving}
                settings={() => { setSheet(null); navigate("Settings"); }}
                onSaved={draft => setBusinessCases(prev => [draft, ...prev.filter(c => c.id !== draft.id)])}
                finish={(engine, count) => {
                  setModule(engine);
                  setSheet(null);
                  setNotice(count === 1 ? "Draft saved for review." : count + " drafts saved for review.");
                }}
              />
            )}
            {sheet.type === "author" && (
              <CaseAuthor project={mode === "live" ? projectId : undefined}
                cases={businessCases}
                roles={Array.from(new Set(target?.profile?.accounts.map(a => a.role) ?? []))}
                environment={env}
                columnNames={Array.from(new Set(businessCases.flatMap(c => c.custom_columns?.map(col => col.name) ?? [])))}
                demo={!live}
                catalog={catalog}
                allowApproval={canApprove}
                readOnly={!canWrite || (!!sheet.existing?.revision && !businessCases.some(c =>
                  c.id === sheet.existing?.id && c.revision === sheet.existing.revision))}
                existing={sheet.existing}
                engine={module === "All" ? "Web UI" : module}
                save={recordCase}
              />
            )}
            {sheet.type === "new" && (
              <ManualForm
                live={live}
                initial={sheet}
                environment={env}
                save={save}
              />
            )}
          </fieldset>
          {sheet.type === "search" && (
            <>
              <input
                autoFocus
                className="search-input"
                placeholder="Search by case, module or run ID"
                aria-label="Search by case, module or run ID"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <RunRows
                runs={runs.filter((r) =>
                  (r.name + " " + r.engine + " " + r.id)
                    .toLowerCase()
                    .includes(search.toLowerCase()),
                )}
                open={open}
              />
            </>
          )}
          {sheet.type === "run" && (
            <>
              <p className="hint">
                {sheet.run.engine} · {sheet.run.environment} · Build{" "}
                {sheet.run.build}
              </p>
              {sheet.run.businessCase && (
                <div className="case-context">
                  <b>Business rule</b>
                  <p>{sheet.run.businessCase.rule}</p>
                  <small>{sheet.run.businessCase.source}</small>
                </div>
              )}
              <div className="check-list">
                {sheet.run.checks.map((c, i) => (
                  <div className="check-item" key={i}>
                    {c.passed ? (
                      <CheckCircle2 className="good" size={18} />
                    ) : (
                      <CircleAlert className="bad" size={18} />
                    )}
                    <div>
                      <b>
                        {c.name} · {c.passed ? "Passed" : "Failed"}
                      </b>
                      <small>Expected: {c.expected}</small>
                      <small>Observed: {c.actual}</small>
                    </div>
                  </div>
                ))}
              </div>
              {live && selected && (
                <RunTools
                  key={sheet.run.id}
                  run={sheet.run}
                  project={selected.id}
                  canWrite={canWrite}
                  defects={defects}
                  changed={async () =>
                    setDefects(
                      await request<Defect[]>(
                        "/projects/" + selected.id + "/defects",
                      ),
                    )
                  }
                  start={(preview) =>
                    setSheet({
                      type: "new",
                      spec: preview.selected_case,
                      engine: preview.selected_case.engine,
                      suite: preview.selected_case.title,
                      preview,
                    })
                  }
                />
              )}
              <p className="hint break">
                {sheet.run.id} · {new Date(sheet.run.time).toLocaleString()}
              </p>
            </>
          )}
        </Dialog>
      )}
    </div>
  );
}
