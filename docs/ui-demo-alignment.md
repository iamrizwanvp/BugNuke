# BugNuke demo UI alignment

The attached `index.html` is the visual reference. Its sample counts and button responses are illustrative; the live workspace must show project data and only offer actions backed by a working flow.

## Current screen mapping

| Demo screen | Live BugNuke destination | State |
| --- | --- | --- |
| Overview | Overview with project, cases, runs, results, defects, workflow and module links | Implemented with live values |
| Projects | Project selector and workspace settings | Project selection works; dedicated project list remains pending |
| Test repository | Test library | Reviewed case creation, revision and approval work |
| Test suites | Project catalog | Pinned catalog revisions exist; dedicated suite management remains pending |
| Execution center | Test runs | Manual runs work; automated engine launch remains pending |
| Defects | Defects | Draft, review, evidence and retest flows work |
| Project memory | Project memory | Proposal and review flows work |
| AI agents | No live page yet | Pending Gemini integration and agent workflow |
| Runners and devices | Settings | Runner pairing works; mobile device management remains pending |
| Reports | Reports | Current runs export as JSON; richer structured reports remain pending |

## UI delivery sequence

1. Match the demo window, sidebar, top toolbar and overview layout with live workspace values. Keep current navigation and forms usable.
2. Refine the test library, catalog, run, defect, memory, report and settings pages to the same visual language, with responsive layouts and accessible controls. The repository list, execution engine cards, report summary, and shared detail surfaces are included in this change. Screen-specific polishing will follow visual browser comparison.
3. Add dedicated pages only as their product workflows become real: suites, agent activity, devices and expanded reports. Do not display sample execution or coverage claims as live results.

The first sequence and the listed parts of the second are implemented in this change. The visual browser comparison is pending because the browser access host was unavailable during verification; the frontend production build and live server readiness are separate checks.
