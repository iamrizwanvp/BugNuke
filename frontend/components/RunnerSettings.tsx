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
    <section className="workspace-access">
      <h2>Linux runner enrollment</h2>
      <p className="hint">
        Pair a runner once, then reconnect with its private identity. This
        milestone checks enrollment; test dispatch is being implemented
        separately.
      </p>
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
            Issue five-minute pairing token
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
        <div className="case-context">
          <p>
            One-time token · expires{" "}
            {new Date(pair.expires_at).toLocaleTimeString()}
          </p>
          <code style={{ overflowWrap: "anywhere" }}>{pair.token}</code>
          <p>Run from your BugNuke checkout on Linux:</p>
          <code style={{ overflowWrap: "anywhere" }}>
            python -m runner pair --server{" "}
            {typeof window !== "undefined"
              ? window.location.origin
              : "https://your-bugnuke-server"}{" "}
            --project {project}
          </code>
          <p className="hint">
            Enter the token at the hidden prompt. Remote connections require
            HTTPS. The token is shown here only until you leave this screen.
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
      {!runners.length && <p className="hint">No enrolled Linux runners.</p>}
      {runners.map((r) => (
        <div className="case-context" key={r.id}>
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
