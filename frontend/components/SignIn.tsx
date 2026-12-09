"use client";
import { useState, type FormEvent } from "react";
import { Orbit } from "lucide-react";
import { signIn, type Session } from "../lib/api";

export function SignIn({ done }: { done: (session: Session) => void }) {
  const [register, setRegister] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      data = new FormData(form);
    setBusy(true);
    setError("");
    try {
      const session = await signIn(
        String(data.get("email")),
        String(data.get("password")),
        register ? String(data.get("name")) : undefined,
        register ? String(data.get("organization")) : undefined,
      );
      form.reset();
      done(session);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="app auth-shell">
      <section className="panel auth-panel">
        <div className="brand">
          <div className="brand-icon">
            <Orbit />
          </div>
          BugNuke
        </div>
        <h1>{register ? "Create your workspace" : "Welcome back"}</h1>
        <p className="hint">
          {register
            ? "Your account starts with a private organization and ERP project."
            : "Sign in to your testing workspace."}
        </p>
        <form onSubmit={submit}>
          <fieldset className="editor-fields" disabled={busy}>
            {register && (
              <>
                <label>
                  Your name
                  <input
                    name="name"
                    required
                    minLength={1}
                    maxLength={100}
                    autoComplete="name"
                  />
                </label>
                <label>
                  Organization
                  <input
                    name="organization"
                    required
                    maxLength={100}
                    autoComplete="organization"
                  />
                </label>
              </>
            )}
            <label>
              Email
              <input
                name="email"
                type="email"
                required
                autoComplete="username"
                maxLength={254}
              />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                required
                minLength={15}
                maxLength={128}
                autoComplete={register ? "new-password" : "current-password"}
              />
            </label>
            {register && (
              <small>Use a passphrase of at least 15 characters.</small>
            )}
            {error && (
              <p role="alert" className="hint">
                {error}
              </p>
            )}
            <button className="primary">
              {busy ? "Connecting…" : register ? "Create account" : "Sign in"}
            </button>
            <button
              type="button"
              className="text-link"
              onClick={() => {
                setRegister(!register);
                setError("");
              }}
            >
              {register
                ? "Already have an account? Sign in"
                : "Create an account"}
            </button>
          </fieldset>
        </form>
      </section>
    </main>
  );
}
