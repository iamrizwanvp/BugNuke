"use client";
import { useEffect, useState, type FormEvent } from "react";
import { request } from "../lib/api";
type Environment = {
  name: string;
  revision: number;
  base_url: string;
  credential_configured: boolean;
};
export function EnvironmentSettings({
  project,
  environment,
  editable,
}: {
  project: string;
  environment: string;
  editable: boolean;
}) {
  const [value, setValue] = useState<Environment | null>(null),
    [ready, setReady] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const path = "/projects/" + encodeURIComponent(project) + "/environments";
  useEffect(() => {
    let active = true;
    request<Environment[]>(path)
      .then((values) => {
        if (active) {
          setValue(values.find((v) => v.name === environment) ?? null);
          setReady(true);
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [path, environment]);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      data = new FormData(form);
    setBusy(true);
    setError("");
    try {
      const credential = String(data.get("credential") ?? "");
      const saved = await request<Environment>(path, {
        name: environment,
        revision: value?.revision ?? 0,
        base_url: String(data.get("base_url")),
        ...(data.get("clear")
          ? { credential: "" }
          : credential
            ? { credential }
            : {}),
      });
      setValue(saved);
      form.reset();
      setError("Environment saved.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save environment.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="settings-section environment-settings">
      <h2>{environment} environment</h2>
      {error && (
        <p role="status" className="hint">
          {error}
        </p>
      )}
      {ready && (
        <form onSubmit={submit}>
          <fieldset className="editor-fields" disabled={!editable || busy}>
            <label>
              ERP base URL
              <input
                type="url"
                name="base_url"
                required
                maxLength={2048}
                defaultValue={value?.base_url ?? ""}
              />
            </label>
            <label>
              New credential
              <input
                type="password"
                name="credential"
                autoComplete="off"
                maxLength={8192}
                placeholder="Leave empty to keep the existing credential"
              />
            </label>
            <small>
              {value?.credential_configured
                ? "A credential is configured."
                : "No credential configured."}
            </small>
            <label className="review-confirm">
              <input type="checkbox" name="clear" />
              Remove the saved credential
            </label>
            <button className="secondary">
              {busy ? "Saving…" : "Save environment"}
            </button>
          </fieldset>
        </form>
      )}
    </section>
  );
}
