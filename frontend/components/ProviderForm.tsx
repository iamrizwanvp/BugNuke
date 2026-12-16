"use client";

import { useEffect, useRef, useState, type FormEvent, type SyntheticEvent } from "react";
import { RefreshCw } from "lucide-react";
import { request } from "../lib/api";

export type Provider = {
  id: string;
  revision: number;
  provider: string;
  model: string;
  definition?: { credential_configured?: boolean; endpoint?: string | null };
};

const providers = {
  gemini: "Google Gemini",
  openai: "OpenAI (ChatGPT)",
  anthropic: "Anthropic Claude",
  openrouter: "OpenRouter",
  xai: "xAI (Grok)",
  ollama: "Ollama",
  custom: "Custom (OpenAI compatible)",
};

type Props = {
  base: string;
  saved: Provider[];
  lastSaved?: string;
  disabled: boolean;
  onSave: (event: FormEvent<HTMLFormElement>) => void;
};

function markPointer(e: SyntheticEvent) {
  if (!(e.target instanceof HTMLSelectElement)) return;
  if (e.type === "pointerdown") e.target.dataset.pointer = "true";
  else delete e.target.dataset.pointer;
}

export function ProviderForm({ base, saved, disabled, onSave, lastSaved }: Props) {
  const recent = saved.find(p => p.id === lastSaved);
  const [provider, setProvider] = useState(recent?.provider ?? "gemini");
  return <form className="ai-provider-form" onSubmit={onSave}
    onPointerDown={markPointer} onKeyDown={markPointer} onBlur={markPointer}>
    <fieldset disabled={disabled}>
      <h3>Add a model</h3>
      <label>Provider
        <select name="provider" value={provider} onChange={e => setProvider(e.target.value)}>
          {Object.entries(providers).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </label>
      <ModelFields key={provider} base={base} provider={provider}
        saved={saved.filter(p => p.provider === provider && p.definition?.credential_configured)}
        lastSaved={lastSaved}/>
    </fieldset>
  </form>;
}

function ModelFields({ base, provider, saved, lastSaved }: Pick<Props, "base" | "saved" | "lastSaved"> & { provider: string }) {
  const [source, setSource] = useState(saved.find(p => p.id === lastSaved)?.id ?? saved[0]?.id ?? "");
  const current = saved.find(p => p.id === source);
  const [endpoint, setEndpoint] = useState("");
  const [key, setKey] = useState("");
  const [models, setModels] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [manual, setManual] = useState(false);
  const [model, setModel] = useState("");
  const [filter, setFilter] = useState("");
  const sequence = useRef(0);
  const url = current?.definition?.endpoint || (current ? "" : endpoint.trim());
  const needsKey = !["ollama", "openrouter"].includes(provider);
  const ready = (!!current || !needsKey || !!key.trim()) && (provider !== "custom" || !!url);
  const matches = models.filter(m => m.toLowerCase().includes(filter.trim().toLowerCase()));

  function clearList() {
    sequence.current++;
    setLoading(false);
    setModels([]);
    setModel("");
    setFilter("");
    setError("");
  }

  async function load() {
    if (!ready) return;
    clearList();
    const id = sequence.current;
    setLoading(true);
    try {
      const response = await request<{ models: string[] }>(base + "/models", {
        provider, endpoint: url || null,
        ...(current
          ? { credential_id: current.id, credential_revision: current.revision }
          : { credential: key.trim() || null }),
      }, "POST");
      if (id !== sequence.current) return;
      setModels(response.models);
      if (!response.models.length) setError("No models returned. Check the provider or enter a model ID.");
    } catch (e) {
      if (id === sequence.current) setError(e instanceof Error ? e.message : "Could not load models.");
    } finally {
      if (id === sequence.current) setLoading(false);
    }
  }

  useEffect(() => {
    // Only saved credentials and keyless catalogs may load automatically.
    if (current || !needsKey) void load();
    return () => { sequence.current++; };
  }, [source]);

  return <>
    {saved.length > 0 && <label>Credential
      <select value={source} onChange={e => {
        clearList();
        setKey("");
        setEndpoint("");
        setManual(false);
        setSource(e.target.value);
      }}>
        {saved.map((p, i) => <option value={p.id} key={p.id}>Saved {i + 1} · {p.model}</option>)}
        <option value="">Use a new API key</option>
      </select>
    </label>}
    {current ? <>
      <input type="hidden" name="credential_id" value={current.id}/>
      <input type="hidden" name="credential_revision" value={current.revision}/>
      <input type="hidden" name="endpoint" value={url}/>
      {url && <small className="model-wide">Saved endpoint · {url}</small>}
    </> : <>
      <label>API credential{!needsKey && " (optional)"}
        <input name="credential" type="password" autoComplete="off" required={needsKey}
          placeholder="Enter an API key" value={key}
          onChange={e => { clearList(); setKey(e.target.value); }}/>
      </label>
      <label className="model-wide">Endpoint{provider !== "custom" && " (optional)"}
        <input name="endpoint" type="url" required={provider === "custom"}
          placeholder={provider === "custom" ? "https://your-provider.example/v1" : "Use the provider default"}
          value={endpoint} onChange={e => { clearList(); setEndpoint(e.target.value); }}/>
      </label>
    </>}
    <div className="model-tools model-wide">
      <button type="button" className="secondary" disabled={!ready || loading}
        onClick={() => { setManual(false); void load(); }}>
        <RefreshCw size={15} aria-hidden="true"/>
        {loading ? "Loading models…" : models.length ? "Refresh models" : "Load models"}
      </button>
      <small role="status" className={error ? "model-error" : ""}>
        {error || (loading ? "Checking the provider catalog…" : models.length
          ? models.length + " listed. Generation access may vary."
          : ready ? "Load the list or enter a model ID." : "Enter the connection details to load models.")}
      </small>
    </div>
    {models.length > 10 && !manual && <label className="model-wide">Filter models
      <input type="search" placeholder="Search model IDs" value={filter}
        onChange={e => { setFilter(e.target.value); setModel(""); }}/>
    </label>}
    <label className="model-wide">Model
      <select name={manual ? undefined : "model"} required value={manual ? "__manual" : model}
        onChange={e => { setManual(e.target.value === "__manual"); setModel(e.target.value); }}>
        <option value="" disabled>{filter && !matches.length ? "No matches" : "Select a model"}</option>
        {matches.map(m => <option key={m} value={m}>{m}</option>)}
        <option value="__manual">Enter a model ID manually</option>
      </select>
    </label>
    {!manual && model.length > 25 && <small className="model-wide">{model}</small>}
    {manual && <label className="model-wide">Model ID<input name="model" required maxLength={200} pattern=".*\S.*"/></label>}
    <label className="model-wide">Capabilities (optional)
      <input name="capabilities" placeholder="text_generation"/>
    </label>
    <button className="primary" disabled={!ready || (!manual && !model)}>Save provider</button>
  </>;
}
