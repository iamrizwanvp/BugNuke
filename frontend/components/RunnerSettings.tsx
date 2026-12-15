"use client";
import { useEffect, useState } from "react";
import { request } from "../lib/api";
type Runner = {
  id: string;
  name: string;
  platform: string;
  protocol: number;
  last_seen: string | null;
  revoked_at: string | null;
  credential_expires_at: string;
};
export function RunnerSettings({
  project,
  editable,
}: {
  project: string;
  editable: boolean;
}) {
  const [runners, setRunners] = useState<Runner[]>([]),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [pair, setPair] = useState<{ token: string; expires_at: string } | null>(
      null,
    );
  const path = "/projects/" + project + "/runners";
  useEffect(() => {
    let active = true;
    request<Runner[]>(path)
      .then((data) => {
        if (active) setRunners(data);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [path]);
  async function action(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Runner settings unavailable.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="workspace-access runner-settings">
      <div className="runner-hero"><div><span className="runner-eyebrow">Execution settings</span><h2>Connect a Windows or Linux runner</h2>
      <p className="hint">
        A runner is the computer that opens browsers and captures test evidence.
        Pair it once; its private credential stays on that computer.
      </p></div><span className="runner-hero-mark">↗</span></div>
      {error && (
        <p role="status" className="hint">
          {error}
        </p>
      )}
      {editable && (
        <div className="case-actions">
          <button
            className="secondary"
            disabled={busy}
            onClick={() =>
              void action(async () =>
                setPair(await request(path + "/pairing-tokens", {}, "POST")),
              )
            }
          >
            Issue pairing token
          </button>
          <button
            className="secondary"
            disabled={busy}
            onClick={() =>
              void action(async () => {
                await request(path + "/pairing-tokens/revoke", {}, "POST");
                setPair(null);
              })
            }
          >
            Revoke unused pairing tokens
          </button>
        </div>
      )}
      {pair && (
        <div className="runner-token-card">
          <p>
            One-time token · expires{" "}
            {new Date(pair.expires_at).toLocaleTimeString()}
          </p>
          <div className="runner-token">{pair.token}</div>
          <p>On the Windows or Linux computer, run this from your BugNuke checkout:</p>
          <div className="runner-command"><code>
            python -m runner pair --server{" "}
            {typeof window !== "undefined"
              ? window.location.origin
              : "https://your-bugnuke-server"}{" "}
            --project {project}
          </code></div>
          <p className="hint">
            Enter the token when prompted. It expires in five minutes and is
            shown only until you leave this screen. For the temporary HTTP test
            server, set BUGNUKE_ALLOW_INSECURE_REMOTE_HTTP=1 before pairing.
          </p>
          <button className="secondary" onClick={() => setPair(null)}>
            Hide token
          </button>
        </div>
      )}
      <button
        className="secondary"
        disabled={busy}
        onClick={() =>
          void action(async () => setRunners(await request<Runner[]>(path)))
        }
      >
        Refresh runners
      </button>
      {!runners.length && <p className="hint">No runners paired yet.</p>}
      {runners.map((r) => (
        <div className="runner-card" key={r.id}>
          <b>{r.name}</b>
          <p>
            {r.platform} · protocol {r.protocol} ·{" "}
            {r.revoked_at
              ? "Revoked"
              : new Date(r.credential_expires_at).getTime() < Date.now()
                ? "Credential expired"
                : "Enrolled"}
          </p>
          <small>
            Last contact:{" "}
            {r.last_seen
              ? new Date(r.last_seen).toLocaleString()
              : "Not connected yet"}
          </small>
          {editable && !r.revoked_at && (
            <button
              className="secondary"
              disabled={busy}
              onClick={() =>
                void action(async () => {
                  await request(path + "/" + r.id + "/revoke", {}, "POST");
                  setRunners(await request<Runner[]>(path));
                })
              }
            >
              Revoke runner
            </button>
          )}
        </div>
      ))}
    </section>
  );
}
