"use client";
import { useState, useEffect, useRef } from "react";
import { request, uploadEvidence } from "../lib/api";
import type { Run, Environment } from "../lib/workspace";
import type { CaseSpec } from "../lib/business-cases";
export type RetestPreview = {
  run_id?: string;
  token: string;
  expires_at: string;
  manifest: {
    mode: string;
    source_run_id: string;
    revision: number;
    environment: Environment;
    build: string;
    defect_id: string | null;
  };
  selected_case: CaseSpec;
  previous_case: CaseSpec;
};
export type Defect = {
  id: string;
  revision: number;
  title: string;
  description: string;
  state: string;
  source_run_id: string;
  verification_run_id?: string;
};
type Evidence = { id: string; mime: string; size: number; digest: string };
export function RunTools({
  run,
  project,
  canWrite,
  defects,
  changed,
  start,
}: {
  run: Run;
  project: string;
  canWrite: boolean;
  defects: Defect[];
  changed: () => Promise<void>;
  start: (preview: RetestPreview) => void;
}) {
  const [startId, setStartId] = useState(() => crypto.randomUUID());
  const [target, setTarget] = useState(""),
    [environment, setEnvironment] = useState<Environment>(run.environment),
    [defect, setDefect] = useState(""),
    [preview, setPreview] = useState<RetestPreview | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [evidence, setEvidence] = useState<Evidence[]>([]),
    [file, setFile] = useState<File | null>(null);
  const [draftId] = useState(
    () =>
      defects.find((d) => d.source_run_id === run.id.slice(4))?.id ??
      crypto.randomUUID(),
  );
  const input = useRef<HTMLInputElement>(null);
  const [fileId, setFileId] = useState(() => crypto.randomUUID());
  const path = "/projects/" + project,
    runId = run.id.slice(4),
    failed = run.checks.some((c) => !c.passed);
  useEffect(() => {
    let active = true;
    request<Evidence[]>(path + "/runs/" + runId + "/evidence")
      .then((data) => {
        if (active) setEvidence(data);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [path, runId]);
  async function prepare(mode: "reproduce" | "verify_fix") {
    if (!target.trim()) {
      setError("Enter the build you will test.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      setStartId(crypto.randomUUID());
      setPreview(
        await request<RetestPreview>(
          path + "/runs/" + runId + "/retest-preview",
          { mode, environment, build: target, defect_id: defect || null },
          "POST",
        ),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Preview unavailable.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="run-tools">
      {error && (
        <p role="status" className="hint">
          {error}
        </p>
      )}
      {run.context?.source_run_id && (
        <p className="hint">
          Linked {run.context.mode} run · source MAN-{run.context.source_run_id}
        </p>
      )}
      <h2>Retest this case</h2>
      <label>
        Target build
        <input
          value={target}
          maxLength={160}
          onChange={(e) => {
            setTarget(e.target.value);
            setPreview(null);
          }}
          placeholder="e.g. ERP 2.8.1"
        />
      </label>
      <label>
        Retest environment
        <select
          value={environment}
          onChange={(e) => {
            setEnvironment(e.target.value as Environment);
            setPreview(null);
          }}
        >
          <option>Staging</option>
          <option>Sandbox</option>
        </select>
      </label>
      <label>
        Linked defect (optional)
        <select
          value={defect}
          onChange={(e) => {
            setDefect(e.target.value);
            setPreview(null);
          }}
        >
          <option value="">Choose a defect</option>
          {defects
            .filter((d) => d.source_run_id === runId)
            .map((d) => (
              <option key={d.id} value={d.id}>
                {d.title}
              </option>
            ))}
        </select>
      </label>
      <div className="case-actions">
        <button
          className="secondary"
          disabled={busy || !canWrite}
          onClick={() => void prepare("reproduce")}
        >
          Reproduce original
        </button>
        <button
          className="secondary"
          disabled={busy || !canWrite}
          onClick={() => void prepare("verify_fix")}
        >
          Verify fix
        </button>
      </div>
      {preview && (
        <div className="case-context">
          <b>
            {preview.manifest.mode === "reproduce"
              ? "Original case"
              : "Current approved case"}{" "}
            · v{preview.selected_case.revision}
          </b>
          <p>
            Previously v{preview.previous_case.revision} ·{" "}
            {preview.manifest.build} · {preview.manifest.environment}
          </p>
          <p>{preview.selected_case.then}</p>
          <small>Source {preview.selected_case.source}</small>
          <button
            className="primary"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setError("");
              try {
                const begun = await request<{ run_id: string }>(
                  path + "/runs/" + runId + "/retest-start",
                  { preview_token: preview.token, run_id: startId },
                  "POST",
                );
                start({ ...preview, run_id: begun.run_id });
              } catch (e) {
                setError(
                  e instanceof Error ? e.message : "Could not start retest.",
                );
              } finally {
                setBusy(false);
              }
            }}
          >
            Start manual retest
          </button>
        </div>
      )}
      {failed && (
        <button
          className="secondary"
          disabled={busy || !canWrite || defects.some((d) => d.id === draftId)}
          onClick={async () => {
            setBusy(true);
            setError("");
            try {
              await request(path + "/defects/" + draftId, {
                source_run_id: runId,
                title: run.name,
                description: run.checks
                  .filter((c) => !c.passed)
                  .map(
                    (c) =>
                      c.name +
                      ": expected " +
                      c.expected +
                      "; observed " +
                      c.actual,
                  )
                  .join("\n")
                  .slice(0, 6000),
              });
              await changed();
              setDefect(draftId);
              setError("Defect draft saved for review.");
            } catch (e) {
              setError(
                e instanceof Error ? e.message : "Could not create defect.",
              );
            } finally {
              setBusy(false);
            }
          }}
        >
          Create defect draft
        </button>
      )}
      <h2>Result evidence</h2>
      <label>
        Attach screenshot or compact video
        <input
          ref={input}
          type="file"
          accept="image/png,image/jpeg,image/webp,video/webm"
          disabled={!canWrite || busy}
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setFileId(crypto.randomUUID());
          }}
        />
      </label>
      <small>Images up to 5 MiB. WebM up to 20 MiB.</small>
      <button
        className="secondary"
        disabled={!file || !canWrite || busy}
        onClick={async () => {
          if (!file) return;
          setBusy(true);
          setError("");
          try {
            await uploadEvidence(
              path + "/runs/" + runId + "/evidence/" + fileId,
              file,
            );
            setEvidence(
              await request<Evidence[]>(path + "/runs/" + runId + "/evidence"),
            );
            setFile(null);
            if (input.current) input.current.value = "";
          } catch (e) {
            setError(
              e instanceof Error
                ? e.message
                : "Upload failed. The result is retained.",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        Upload evidence
      </button>
      <ul>
        {evidence.map((item) => (
          <li key={item.id}>
            <a href={"/api/v1" + path + "/evidence/" + item.id + "/content"}>
              {item.mime} · {Math.ceil(item.size / 1024)} KiB
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}
