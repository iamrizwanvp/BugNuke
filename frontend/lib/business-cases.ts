import type { Reference } from "./catalog";
import { isEngine, type Engine } from "./workspace";

export type CaseSpec = {
  tenant?: string;
  memory_refs?: Reference[];
  business_module?: string;
  category?: string;
  custom_columns?: { name: string; value: string }[];
  revision?: number;
  steps?: { actor: string; action: string; expected: string }[];
  module_ref?: Reference;
  workflow_ref?: Reference;
  requirement_ref?: Reference;
  dataset_ref?: Reference;
  automation_ref?: Reference;
  id: string;
  title: string;
  engine: Engine;
  actor: string;
  given: string;
  when: string;
  then: string;
  rule: string;
  source: string;
  question: string;
  approved: boolean;
};
type Example = Omit<CaseSpec, "id" | "engine" | "approved">;
const policy = {
  actor: "Purchasing clerk",
  source: "Demo purchasing policy · PUR-04 v1",
  rule: "On submission, an order above ₹50,000 requires manager approval and stays Pending approval. An order of ₹50,000 or less is Approved.",
  when: "Submit once, capture the order ID, and reopen that order.",
  question: "",
};
export const examples: Record<string, Example> = {
  above: {
    ...policy,
    title: "High-value purchase requires approval",
    given: "A draft purchase order totals ₹50,001.",
    then: "The same order is Pending approval.",
  },
  boundary: {
    ...policy,
    title: "Purchase at the approval threshold",
    given: "A draft purchase order totals exactly ₹50,000.",
    then: "The same order is Approved.",
  },
  unknown: {
    title: "Purchase approval with a discount",
    actor: "Purchasing clerk",
    given: "A draft totals ₹51,000 before discount and ₹49,000 after discount.",
    when: policy.when,
    source: policy.source,
    rule: policy.rule,
    then: "",
    question:
      "Does the approval threshold use the total before or after discounts?",
  },
  custom: {
    title: "",
    actor: "",
    given: "",
    when: "",
    then: "",
    rule: "",
    source: "",
    question: "",
  },
};
const key = "bugnuke:business-cases:v1";
export function readCases(): CaseSpec[] {
  const data: unknown = JSON.parse(localStorage.getItem(key) ?? "[]");
  if (!Array.isArray(data)) return [];
  return data.filter(
    (c): c is CaseSpec =>
      c &&
      isEngine(c.engine) &&
      typeof c.approved === "boolean" &&
      [
        "id",
        "title",
        "actor",
        "given",
        "when",
        "then",
        "rule",
        "source",
        "question",
      ].every((field) => typeof c[field] === "string"),
  );
}
export function persistCase(c: CaseSpec): CaseSpec[] {
  const next = [c, ...readCases().filter((old) => old.id !== c.id)];
  localStorage.setItem(key, JSON.stringify(next));
  return next;
}

export const newId = () =>
    globalThis.crypto?.randomUUID?.() ??
    "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
      const r = (Math.random() * 16) | 0;
      const v = c === "x" ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
