import { useId } from "react";
import type { CaseSpec } from "../lib/business-cases";
import { refValue, type CatalogItem } from "../lib/catalog";

export const normalized = (s: string) => s.trim().replace(/\s+/g, " ").toLowerCase();
export function labels(values: string[]) {
  const seen = new Map<string, string>();
  for (const raw of values) {
    const value = raw.trim().replace(/\s+/g, " ");
    if (value && !seen.has(normalized(value))) seen.set(normalized(value), value);
  }
  return [...seen.values()].sort((a, b) => a.localeCompare(b));
}

export function classification(catalog: CatalogItem[]) {
  const links = new Map(catalog.map(item => [refValue(item), item]));
  return (item: CaseSpec) => {
    const column = (name: string) =>
      item.custom_columns?.find(col => normalized(col.name) === name)?.value.trim();
    const rule = links.get(refValue(item.requirement_ref));
    const workflow = links.get(refValue(item.workflow_ref ?? rule?.workflow_ref));
    const linked = links.get(refValue(item.module_ref ?? rule?.module_ref ?? workflow?.module_ref));
    return {
      module: item.business_module?.trim() || linked?.title.trim() || column("module") || column("feature") || "",
      category: item.category?.trim() || column("category") || "",
    };
  };
}

type Fields = Pick<CaseSpec, "business_module" | "category">;
export function ClassificationFields({cases, catalog, values, onChange}: {
  cases: CaseSpec[];
  catalog: CatalogItem[];
  values?: Fields;
  onChange?: (field: keyof Fields, value: string) => void;
}) {
  const id = useId();
  const existing = cases.map(classification(catalog));
  const names = labels([...catalog.filter(c => c.kind === "module").map(c => c.title), ...existing.map(c => c.module)]);
  const categories = labels(["Happy path", "Boundary", "Negative", "Permissions", "Regression", "Integration",
    ...existing.map(c => c.category)]);
  function input(field: keyof Fields, options: string[], placeholder: string) {
    const props = onChange ? {value: values?.[field] ?? ""} : {defaultValue: values?.[field] ?? ""};
    return <>
      <input name={field} list={id + field} maxLength={160} placeholder={placeholder} {...props}
        onChange={e => onChange?.(field, e.target.value)}/>
      <datalist id={id + field}>{options.map(name => <option key={name} value={name}/>)}</datalist>
    </>;
  }
  return <>
    <label>Business module{input("business_module", names, "Choose or type, e.g. Sales")}</label>
    <label>Category{input("category", categories, onChange ? "Choose or type, e.g. Boundary" : "Let AI suggest a category")}</label>
  </>;
}
