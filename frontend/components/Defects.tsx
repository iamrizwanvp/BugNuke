"use client";
import { useState } from "react";
import { request, type Project } from "../lib/api";
import type { Run } from "../lib/workspace";
import type { Defect } from "./RunTools";
export function Defects({
  items,
  runs,
  project,
  reload,
  open,
}: {
  items: Defect[];
  runs: Run[];
  project: Project;
  reload: () => Promise<void>;
  open: (run: Run) => void;
}) {
  const [chosen, setChosen] = useState<Record<string, string>>({}),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [history, setHistory] = useState<Defect[]>([]);
  const canReview = ["maintainer", "reviewer"].includes(project.role),
    path = "/projects/" + project.id + "/defects";
  async function decide(item: Defect, state: string) {
    setBusy(true);
    setError("");
    try {
      await request(
        path + "/" + item.id + "/review",
        {
          revision: item.revision,
          state,
          ...(state === "verified"
            ? { verification_run_id: chosen[item.id] }
            : {}),
        },
        "POST",
      );
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not review defect.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel full">
      <h2>Defects and fix verification</h2>
      {error && <p role="status">{error}</p>}
      {!items.length && (
        <p className="empty">
          Create a defect draft from a failed run to track its fix.
        </p>
      )}
      <div className="memory-list">
        {items.map((item) => {
          const source = runs.find((r) => r.id === "MAN-" + item.source_run_id),
            eligible = runs.filter(
              (r) =>
                r.context?.defect_id === item.id &&
                r.context?.mode === "verify_fix" &&
                r.checks.every((c) => c.passed),
            );
          return (
            <article key={item.id}>
              <b>{item.title}</b>
              <small>
                {item.state} · v{item.revision}
              </small>
              <p>{item.description}</p>
              <div className="case-actions">
                {source && (
                  <button className="secondary" onClick={() => open(source)}>
                    Open original failure
                  </button>
                )}
                {canReview && (
                  <>
                    {item.state === "draft" && (
                      <>
                        <button
                          disabled={busy}
                          className="primary"
                          onClick={() => void decide(item, "open")}
                        >
                          Accept defect
                        </button>
                        <button
                          disabled={busy}
                          className="secondary"
                          onClick={() => void decide(item, "rejected")}
                        >
                          Reject draft
                        </button>
                      </>
                    )}
                    {item.state === "open" && (
                      <>
                        <label>
                          Passing fix-verification run
                          <select
                            value={chosen[item.id] ?? ""}
                            onChange={(e) =>
                              setChosen({
                                ...chosen,
                                [item.id]: e.target.value,
                              })
                            }
                          >
                            <option value="">Choose evidence</option>
                            {eligible.map((r) => (
                              <option key={r.id} value={r.id.slice(4)}>
                                {r.build} · {r.id}
                              </option>
                            ))}
                          </select>
                        </label>
                        <button
                          disabled={busy || !chosen[item.id]}
                          className="primary"
                          onClick={() => void decide(item, "verified")}
                        >
                          Confirm verification
                        </button>
                      </>
                    )}
                    {item.state === "verified" && (
                      <button
                        disabled={busy}
                        className="primary"
                        onClick={() => void decide(item, "closed")}
                      >
                        Close defect
                      </button>
                    )}
                    {["closed", "verified", "rejected"].includes(
                      item.state,
                    ) && (
                      <button
                        disabled={busy}
                        className="secondary"
                        onClick={() => void decide(item, "open")}
                      >
                        Reopen
                      </button>
                    )}
                  </>
                )}
                <button
                  className="text-link"
                  onClick={async () => {
                    try {
                      setHistory(
                        await request<Defect[]>(
                          path + "/" + item.id + "/revisions",
                        ),
                      );
                    } catch (e) {
                      setError(
                        e instanceof Error ? e.message : "History unavailable.",
                      );
                    }
                  }}
                >
                  History
                </button>
              </div>
            </article>
          );
        })}
      </div>
      {history.length > 0 && (
        <div className="case-context">
          <h2>Review history</h2>
          {history.map((d) => (
            <p key={d.revision}>
              v{d.revision} · {d.state} · {d.title}
            </p>
          ))}
        </div>
      )}
    </section>
  );
}
