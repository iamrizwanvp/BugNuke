"use client";
import { useState, type FormEvent } from "react";
import { Globe, Plus, Users, Trash2 } from "lucide-react";
import { request } from "../lib/api";
import type { Environment } from "../lib/workspace";
import { newId } from "../lib/business-cases";

export type TestAccount = { id: string; role: string; email?: string; credential_configured: boolean };
export type Target = {
  name: Environment;
  revision: number;
  base_url: string;
  credential_configured: boolean;
  profile?: {
    project_type: string;
    description: string;
    login_url: string;
    accounts: TestAccount[];
  };
};

const types = ["ERP", "Ecommerce", "Banking"];
const emptyAccount = (): TestAccount => ({id: newId(), role: "", email: "", credential_configured: false});

export function EnvironmentSettings({
  project, environment, value, editable, onSaved, firstSetup = false, skip, onEnvironment,
}: {
  project: string;
  environment: Environment;
  value?: Target;
  editable: boolean;
  onSaved: (saved: Target) => void;
  firstSetup?: boolean;
  skip?: () => void;
  onEnvironment?: (name: Environment) => void;
}) {
  const profile = value?.profile;
  const initial = profile?.project_type ?? "ERP";
  const [type, setType] = useState(types.includes(initial) ? initial : "Custom");
  const [accounts, setAccounts] = useState<TestAccount[]>(() => profile?.accounts ?? []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !editable) return;
    const data = new FormData(event.currentTarget);
    const field = (key: string) => String(data.get(key) || "");
    const credential = field("credential");
    setBusy(true);
    setError("");
    try {
      const saved = await request<Target>("/projects/" + project + "/environments", {
        name: field("environment") || environment,
        revision: value?.revision ?? 0,
        base_url: field("base_url").trim(),
        ...(data.has("clear") ? {credential: ""} : credential ? {credential} : {}),
        profile: {
          project_type: type === "Custom" ? field("custom_type").trim() : type,
          description: field("description").trim(),
          login_url: field("login_url").trim(),
          accounts: accounts.map(({id}) => ({
            id, role: field("role-" + id).trim(), email: field("email-" + id).trim(),
            password: field("password-" + id) || undefined,
          })),
        },
      });
      onSaved(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save this configuration.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="bn-config bn-form" onSubmit={submit}>
      <fieldset disabled={busy || !editable}>
        <div className="bn-section-title"><Globe size={19}/><h2>Application</h2></div>
        <div className="bn-grid">
          <label>Project type
            <select value={type} onChange={e => setType(e.target.value)}>
              {[...types, "Custom"].map(t => <option key={t}>{t}</option>)}
            </select>
          </label>
          <label>Environment
            <select name="environment" defaultValue={environment}
              onChange={e => onEnvironment?.(e.target.value as Environment)}>
              <option>QA</option><option>Staging</option><option>Sandbox</option>
            </select>
          </label>
          {type === "Custom" && <label className="bn-wide">Custom project type
            <input name="custom_type" required maxLength={120} defaultValue={types.includes(initial) ? "" : initial} placeholder="School management"/>
          </label>}
          <label>Application URL
            <input name="base_url" type="url" required maxLength={2048} defaultValue={value?.base_url} placeholder="https://qa.example.com"/>
          </label>
          <label>Login URL (optional)
            <input name="login_url" type="url" maxLength={2048} defaultValue={profile?.login_url} placeholder="https://qa.example.com/login"/>
          </label>
          <label className="bn-wide">Project description
            <textarea aria-label="Project description" name="description" rows={2} maxLength={3000} defaultValue={profile?.description} placeholder="What does the application do? Which workflows matter most?"/>
          </label>
        </div>
        <div className="bn-section-title"><Users size={19}/><h2>Test accounts</h2>
          {editable && <button type="button" className="secondary" onClick={() => setAccounts([...accounts, emptyAccount()])}><Plus size={16}/> Add account</button>}
        </div>
        {!accounts.length && <p>For sign-in tests, add the accounts you use in this environment. Choose your own role names.</p>}
        {accounts.map((account, index) =>
          <div className="bn-account" key={account.id}>
            <label>Role
              <input required name={"role-" + account.id} defaultValue={account.role} maxLength={160} placeholder="Sales manager"/>
            </label>
            {editable ? <>
              <label>Username or email
                <input required type="text" autoComplete="off" name={"email-" + account.id} defaultValue={account.email} maxLength={254} placeholder="qa@example.com"/>
              </label>
              <label>{account.credential_configured ? "Change password" : "Password"}
                <input type="password" autoComplete="new-password" name={"password-" + account.id} required={!account.credential_configured} maxLength={8192} placeholder={account.credential_configured ? "Leave blank to keep" : "Test password"}/>
              </label>
              <button type="button" className="bn-remove" aria-label={"Remove account " + (index + 1)} onClick={() => setAccounts(accounts.filter(a => a.id !== account.id))}><Trash2 size={17}/></button>
            </> : <small>{account.credential_configured ? "Credential saved" : "No credential"}</small>}
          </div>
        )}
        {!firstSetup && editable && <details>
          <summary>Environment credential {value?.credential_configured && "· Saved"}</summary>
          <label>Shared credential
            <input name="credential" type="password" autoComplete="new-password" maxLength={8192} placeholder="Leave blank to keep the current value"/>
          </label>
          {value?.credential_configured && <label className="bn-check"><input type="checkbox" name="clear"/>Remove shared credential on save</label>}
        </details>}
        {error && <p role="alert">{error}</p>}
        {editable && <div className="bn-actions">
          {skip && <button className="secondary" type="button" onClick={skip}>Skip for now</button>}
          <button className="primary">{busy ? "Saving…" : firstSetup ? "Save and create tests" : "Save configuration"}</button>
        </div>}
      </fieldset>
    </form>
  );
}
