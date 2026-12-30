import {useState, type FormEvent} from "react";
import {request} from "../lib/api";
import {newId} from "../lib/business-cases";
import type {Target} from "./EnvironmentSettings";

export function ExplorationAccount({path, target, cancel, saved}: {
  path:string; target:Target; cancel:()=>void; saved:(target:Target,id:string,role:string)=>void;
}) {
  const [saving,setSaving] = useState(false);
  const [error,setError] = useState("");
  async function save(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    const fields = new FormData(event.currentTarget);
    const text = (key:string) => String(fields.get(key) ?? "").trim();
    const role = text("role");
    const email = text("identifier");
    const login_url = text("login");
    const profile = target.profile;
    const accounts = profile?.accounts.map(({id,role,email})=>({id,role,email})) ?? [];
    if (new URL(login_url).origin !== new URL(target.base_url).origin)
      return setError("Use a login page on the configured application origin.");
    if (accounts.some(a=>a.role.toLowerCase()===role.toLowerCase() && a.email===email))
      return setError("This role and login are already saved. Select the account or edit it in Settings.");
    setSaving(true);
    try {
      const id = newId();
      const result = await request<Target>(path+"/environments", {
        name:target.name, revision:target.revision, base_url:target.base_url,
        profile:{...profile,project_type:profile?.project_type || "Web", login_url,
          accounts:[...accounts,{id,role,email,password:fields.get("password")}]}
      });
      saved(result,id,role);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save this test account.");
      setSaving(false);
    }
  }
  return <form onSubmit={save}>
    <fieldset disabled={saving} className="bn-compose">
      <h3>Add test account</h3>
      <p>Save a test login for this project in {target.name}. Other maintainers can use it on paired runners.</p>
      <label>Login URL<input name="login" type="url" required maxLength={512}
        readOnly={!!target.profile?.login_url} defaultValue={target.profile?.login_url || ""} placeholder={new URL("/login",target.base_url).href}/></label>
      <div className="bn-grid">
        <label>Test role<input autoFocus name="role" required maxLength={160} placeholder="Approver"/></label>
        <label>Username or email<input name="identifier" autoComplete="off" required maxLength={254}/></label>
      </div>
      <label>Password<input name="password" type="password" required maxLength={8192} autoComplete="new-password"/></label>
      {error && <p role="alert">{error}</p>}
      <div className="bn-actions">
        <button type="button" className="secondary" onClick={cancel}>Cancel</button>
        <button className="primary">{saving ? "Saving…" : "Save and select"}</button>
      </div>
    </fieldset>
  </form>;
}
