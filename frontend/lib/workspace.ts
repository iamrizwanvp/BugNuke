import type { CaseSpec } from "./business-cases";
export const engines = ["Web UI", "Mobile App", "API", "Performance"] as const;
export type Engine = (typeof engines)[number];
export type Environment = "QA" | "Staging" | "Sandbox";
export type Check = {
  name: string;
  passed: boolean;
  expected: string;
  actual: string;
};
export type Run = {
  id: string;
  name: string;
  engine: Engine;
  environment: Environment;
  build: string;
  time: string;
  checks: Check[];
  businessCase?: CaseSpec;
  preview_token?: string;
  context?: {
    source_run_id?: string;
    mode?: string;
    defect_id?: string | null;
    environment_revision?: number | null;
  };
};
export const suites: Record<Engine, string[]> = {
  "Web UI": ["Checkout regression", "Invoice approval"],
  "Mobile App": ["Android order flow", "Inventory sync"],
  API: ["Sales order contract", "Customer directory"],
  Performance: ["Order lookup load", "Catalogue response time"],
};
const steps: Record<Engine, [string, string][]> = {
  "Web UI": [
    ["Open staging workspace", "Workspace opens"],
    ["Find test record", "Record is visible"],
    ["Check displayed total", "₹1,200.00"],
    ["Reopen record", "Saved values persist"],
  ],
  "Mobile App": [
    ["Launch APK", "Sales screen opens"],
    ["Select order", "Order is visible"],
    ["Save draft", "Draft"],
    ["Read back status", "Draft"],
  ],
  API: [
    ["Request test record", "HTTP 200"],
    ["Verify response shape", "Required fields present"],
    ["Verify order status", "Draft"],
    ["Check tenant", "Test company"],
  ],
  Performance: [
    ["Load profile", "10 virtual users"],
    ["Check error rate", "Below 1%"],
    ["Check p95 latency", "Below 500 ms"],
    ["Verify workload", "Target rate reached"],
  ],
};
export function fixtures(): Run[] {
  return Array.from({ length: 26 }, (_, i) => {
    const engine = engines[[2, 0, 1, 3, 0, 2, 1, 3][i % 8]];
    const checks = steps[engine].map(([name, expected], j) => {
      const failed = (i === 0 || i === 2 || i === 11) && j === 2;
      return {
        name,
        expected,
        passed: !failed,
        actual: failed
          ? engine === "Performance"
            ? "642 ms"
            : "Submitted"
          : expected,
      };
    });
    return {
      id: "BN-" + (1048 - i),
      name: suites[engine][Math.floor(i / 4) % 2],
      engine,
      environment: i < 20 ? "Staging" : "Sandbox",
      build: i < 20 ? "2.8.0" : "2.9.0-dev",
      time: new Date(Date.UTC(2026, 11, 8, 10, 42 - i * 13)).toISOString(),
      checks,
    };
  });
}
export function isEngine(v: unknown): v is Engine {
  return engines.includes(v as Engine);
}
export function isRun(value: unknown): value is Run {
  if (!value || typeof value !== "object") return false;
  const r = value as Run;
  return (
    typeof r.id === "string" &&
    typeof r.name === "string" &&
    typeof r.build === "string" &&
    Number.isFinite(Date.parse(r.time)) &&
    isEngine(r.engine) &&
    ["QA", "Staging", "Sandbox"].includes(r.environment) &&
    Array.isArray(r.checks) &&
    r.checks.length > 0 &&
    r.checks.every(
      (c) =>
        c &&
        typeof c.name === "string" &&
        typeof c.expected === "string" &&
        typeof c.actual === "string" &&
        typeof c.passed === "boolean",
    )
  );
}
