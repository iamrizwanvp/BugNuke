"use client";
import { useEffect, useState, type FormEvent } from "react";
import { request } from "../lib/api";
import { ProviderForm, type Provider } from "./ProviderForm";
type Policy = { id: string; agent: string; monthly_budget_units: number; data_sharing: string };
type Usage = { input_units: number; output_units: number; estimated_cost: string };
const csv = (v: FormDataEntryValue | null) => String(v || "").split(",").map((x) => x.trim()).filter(Boolean);
export function AISettings({ project, editable }: { project: string; editable: boolean }) {
  const [lastSaved, setLastSaved] = useState<string>();
  const base = "/projects/" + encodeURIComponent(project) + "/ai"; const [providers, setProviders] = useState<Provider[]>([]); const [loaded, setLoaded] = useState(false); const [policies, setPolicies] = useState<Policy[]>([]); const [usage, setUsage] = useState<Usage | null>(null); const [message, setMessage] = useState(""); const [busy, setBusy] = useState(false); const [testing, setTesting] = useState<string | null>(null); const [testResults, setTestResults] = useState<Record<string, { status: string; message: string }>>({});
  async function reload() { const [p, a, u] = await Promise.all([request<Provider[]>(base + "/providers"), request<Policy[]>(base + "/policies"), request<Usage>(base + "/usage")]); setLoaded(true); setProviders(p); setPolicies(a); setUsage(u); }
  useEffect(() => { reload().catch((e) => { setMessage(e.message); setLoaded(true); }); }, [base]);
  async function saveProvider(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = new FormData(e.currentTarget);
    setBusy(true);
    setMessage("");
    try {
      const result = await request<{ id: string }>(base + "/providers/configure", {
        provider: d.get("provider"), model: String(d.get("model")).trim(),
        endpoint: String(d.get("endpoint") || "").trim() || null,
        credential: String(d.get("credential") || "").trim() || null,
        credential_id: d.get("credential_id"),
        credential_revision: Number(d.get("credential_revision")) || null,
        capabilities: csv(d.get("capabilities")), agent: "bugnuke",
      });
      setLoaded(false);
      setLastSaved(result.id);
      try {
        await reload();
        setMessage("Model saved. Select it in the agent policy to use it.");
      } catch {
        setMessage("Model saved. Refresh Settings to see it.");
        setLoaded(true);
      }
    } catch (x) {
      setMessage(x instanceof Error ? x.message : "Provider could not be saved.");
    } finally {
      setBusy(false);
    }
  }
  async function savePolicy(e: FormEvent<HTMLFormElement>) { e.preventDefault(); setBusy(true); const d = new FormData(e.currentTarget); try { await request(base + "/policies/configure", { agent: String(d.get("agent")), provider_config_id: String(d.get("provider_config_id")), fallback_config_ids: csv(d.get("fallback_config_ids")), allowed_tools: csv(d.get("allowed_tools")), monthly_budget_units: Number(d.get("monthly_budget_units") || 0), data_sharing: String(d.get("data_sharing")) }); await reload(); setMessage("Agent policy saved."); } catch (x) { setMessage(x instanceof Error ? x.message : "Policy could not be saved."); } finally { setBusy(false); } }
  async function test(id: string) { setTesting(id); try { const r = await request<{ status: string; message: string }>(base + "/providers/" + id + "/test", {}, "POST"); setTestResults((old) => ({ ...old, [id]: r })); setMessage(r.status + ": " + r.message); } catch (x) { const message = x instanceof Error ? x.message : "Connection test failed."; setTestResults((old) => ({ ...old, [id]: { status: "failed", message } })); setMessage(message); } finally { setTesting(null); } }
  return <section className="panel full ai-settings"><div className="panel-title"><div><h2>AI providers and policies</h2><small>Provider-neutral configuration for BUGNUKE and ARTEMIS agents</small></div></div>{message && <p className="hint" role="status">{message}</p>}
    {loaded && editable && <ProviderForm base={base} saved={providers} lastSaved={lastSaved} disabled={busy} onSave={saveProvider}/>}
    <div className="ai-provider-list">{providers.map((p) => <div className="ai-provider-row" key={p.id}><span><b>{p.provider} / {p.model}</b><small>{p.definition?.credential_configured ? "Credential configured" : "No credential configured"} · revision {p.revision}{testResults[p.id] ? ` · ${testResults[p.id].status}: ${testResults[p.id].message}` : ""}</small></span><button type="button" className="secondary" disabled={testing === p.id} onClick={() => test(p.id)}>{testing === p.id ? "Testing…" : "Test connection"}</button></div>)}</div><form className="ai-provider-form" onSubmit={savePolicy}><fieldset disabled={!editable || busy}><h3>Agent policy editor</h3><label>Agent<select name="agent" defaultValue="bugnuke"><option value="bugnuke">BUGNUKE</option><option value="artemis">ARTEMIS</option></select></label><label>Primary provider<select name="provider_config_id" required defaultValue=""><option value="" disabled>Select provider</option>{providers.map((p) => <option key={p.id} value={p.id}>{p.provider} / {p.model}</option>)}</select></label><label>Fallback provider IDs<input name="fallback_config_ids" placeholder="Optional comma-separated IDs" /></label><label>Allowed MCP tools<input name="allowed_tools" placeholder="device.list, screenshot" /></label><label>Monthly budget units<input name="monthly_budget_units" type="number" min="0" defaultValue="0" /></label><label>Data sharing<select name="data_sharing" defaultValue="project_scoped"><option value="project_scoped">Project scoped</option><option value="local_only">Local only</option><option value="approved_external">Approved external</option></select></label><button className="primary">Save policy</button></fieldset></form><div className="ai-policy-list"><h3>Current policies</h3>{policies.map((p) => <div className="ai-provider-row" key={p.id}><span><b>{p.agent}</b><small>Budget {p.monthly_budget_units || "unlimited"} units · {p.data_sharing}</small></span></div>)}</div>{usage && <p className="hint">Usage this project: {usage.input_units} input units, {usage.output_units} output units, estimated cost {usage.estimated_cost}.</p>}</section>;
}
