"use client";
import { EnvironmentSettings, type Target } from "./EnvironmentSettings";
import type { Project } from "../lib/api";

export function Onboarding({ project, done }: { project: Project; done: (target?: Target) => void }) {
  return <main className="bn-setup">
    <section>
      <small>Project configuration</small>
      <h1>Configure {project.name}</h1>
      <p>Set up your first environment. You can add more in Settings.</p>
      <EnvironmentSettings project={project.id} environment="QA" firstSetup editable
        onSaved={done} skip={() => done()} />
    </section>
  </main>;
}
