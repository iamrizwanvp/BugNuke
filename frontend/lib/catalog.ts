export type Reference = { id: string; revision: number };
export type CatalogKind =
  | "module"
  | "workflow"
  | "requirement"
  | "dataset"
  | "suite"
  | "automation";
export type CatalogItem = {
  id: string;
  revision: number;
  kind: CatalogKind;
  title: string;
  content: string;
  source: string;
  approved: boolean;
  module_ref?: Reference;
  workflow_ref?: Reference;
  case_refs?: Reference[];
  rows?: Record<string, string>[];
  engine?: string;
  digest?: string;
  code?: string;
};
export function refValue(ref?: Reference) {
  return ref ? ref.id + "@" + ref.revision : "";
}
export function parseRef(value: string): Reference | undefined {
  if (!value) return;
  const [id, revision] = value.split("@");
  return { id, revision: Number(revision) };
}
