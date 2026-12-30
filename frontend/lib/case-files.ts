import { strToU8, zipSync } from "fflate";
import type { CaseSpec } from "./business-cases";
import { refValue, type CatalogItem } from "./catalog";

// Prefixes also avoid Windows reserved filenames. Strip separators and control characters.
export function folderName(value: string) {
  return value.normalize("NFC").replace(/[<>:"/\\|?*\x00-\x1f\x7f]/g, "-")
    .replace(/\s+/g, " ").replace(/^[. ]+|[. ]+$/g, "").slice(0, 60).trim() || "Unassigned";
}

export function caseFiles(project: string, projectId: string, cases: CaseSpec[], catalog: CatalogItem[],
  classify: (item: CaseSpec) => {module: string; category: string}) {
  const files: Record<string, Uint8Array> = {};
  const root = "Project - " + folderName(project);
  const index: {id: string; revision?: number; title: string; path: string}[] = [];
  const links = new Map(catalog.map(item => [refValue(item), item]));
  const used = new Set<string>();
  for (const item of cases) {
    const {module, category} = classify(item);
    const requirement = links.get(refValue(item.requirement_ref));
    const workflow = links.get(refValue(item.workflow_ref ?? requirement?.workflow_ref))?.title || "Unassigned";
    const directory = `${root}/Module - ${folderName(module)}/Workflow - ${folderName(workflow)}/Category - ${folderName(category)}`;
    const stem = `Case - ${folderName(item.id)} - v${item.revision ?? 0} - ${folderName(item.title)}`;
    let path = directory + "/" + stem;
    let suffix = 1;
    while (used.has(path.toLowerCase())) path = directory + "/" + stem + " - " + ++suffix;
    used.add(path.toLowerCase());
    const status = item.approved ? "Approved" : item.question.trim() ? "Needs clarification" : "Draft";
    const sections = [
      ["Project", project], ["Module", module || "Unassigned"], ["Workflow", workflow],
      ["Category", category || "Unassigned"], ["Status", status], ["Case ID", item.id],
      ["Revision", String(item.revision ?? "Unsaved")], ["Platform", item.engine],
      ["Role", item.actor], ["Preconditions", item.given], ["Action", item.when],
      ["Expected outcome", item.then], ["Business rule", item.rule], ["Rule source", item.source],
      ["Open question", item.question],
    ];
    let markdown = "# " + item.title + "\n\n" + sections.map(([label, value]) =>
      `## ${label}\n\n${value || "Not supplied"}\n`).join("\n");
    if (item.steps?.length) markdown += "\n## Steps\n\n" + item.steps.map((step, i) =>
      `### Step ${i + 1}\n\nRole — ${step.actor}\n\n${step.action}\n\nExpected result — ${step.expected}\n`).join("\n");
    files[path + ".md"] = strToU8(markdown);
    files[path + ".json"] = strToU8(JSON.stringify({project: {id: projectId, name: project}, module, workflow, category, case: item}, null, 2));
    index.push({id: item.id, revision: item.revision, title: item.title, path: path.slice(root.length + 1) + ".md"});
  }
  files[root + "/index.json"] = strToU8(JSON.stringify({format_version: 1, project_id: projectId, cases: index}, null, 2));
  files[root + "/README.md"] = strToU8(`# ${project}\n\n${cases.length} exported test cases.\n\nFolders follow Module / Workflow / Category. Unassigned means the case has no saved classification. Each case has a readable Markdown file and a JSON record with its original fields and revision references.\n\nThis export is a snapshot of the visible cases. The BUGNUKE database retains the authoritative revision history. Editing these files does not update BUGNUKE.\n`);
  return files;
}

export function downloadCaseFiles(project: string, projectId: string, cases: CaseSpec[], catalog: CatalogItem[],
  classify: (item: CaseSpec) => {module: string; category: string}) {
  const bytes = zipSync(caseFiles(project, projectId, cases, catalog, classify));
  const url = URL.createObjectURL(new Blob([new Uint8Array(bytes)], {type: "application/zip"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = folderName(project) + "-test-cases.zip";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
