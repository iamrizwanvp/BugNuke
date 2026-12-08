import type { Metadata } from "next";
import "@fontsource-variable/inter";
import "./styles.css";
export const metadata: Metadata = {
  title: "BugNuke · QA Workspace",
  description:
    "Inspect release health, test runs and failures across your ERP project.",
};
export default function Layout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
