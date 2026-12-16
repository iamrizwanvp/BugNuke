---
name: bugnuke-ui
description: Design, implement, or review any BUGNUKE frontend change, from a project selector or hover fix to a complete QA workflow. Use for new screens, styling, responsive layouts, components, forms, charts, navigation, and interaction states in the BUGNUKE app.
---

# BUGNUKE UI design

Use this standard for every visible BUGNUKE change. Follow the user's latest direction for the specific task. A review stays read-only. A component fix stays scoped to that component.

## Visual brief

Open [the interactive example](references/workspace.html) for visual work. It shows the intended scale, project picker, navigation, run summary, list and settings form. [The shared tokens](references/tokens.css) define the palette, spacing and control states. Adapt these to the project's existing theme. Never import files from a development skill into the running application or ship the example data.

The old overview screenshot with the purple double rectangle around the project picker is a **rejection example**. Remove the generic native box treatment and mouse focus halo. Keep a clear keyboard focus indicator.

Use the five positive references selectively.

| Reference | Apply in BUGNUKE |
| --- | --- |
| Smart home dashboard | Group related controls around one task. Use a compact rail, softly rounded tiles and clear status labels. Keep tools beside their targets. |
| Frosted menu | Pair consistent line icons with short labels. Use one semi-opaque rounded selection behind the active item. Keep the rest quiet. |
| Stock widgets | Use compact charcoal surfaces for an active run or important result. Give the value priority, secondary context less weight and one restrained status accent. |
| Progress capsules | Put a small ring beside the number and label when a denominator exists. Show the measured value in text. Reserve glow for the indicator itself. |
| Furniture dashboard | Use the asymmetric composition, aligned edges and short filter strip. Let the main task take more space than secondary context. |

Keep the application at normal browser scale. Omit room photos, wallpaper, mock device frames, decorative window dots, oversized presentation margins, and unrelated product content. Use a quiet cool neutral canvas. Limit translucent material to navigation, toolbars and overlays, with an opaque fallback. Use solid surfaces for text, tables, forms and evidence.

## Design for the task

1. Inspect the target component, its parent, real states, and computed styles. Start with `frontend/components/Workspace.tsx`, its feature components and `frontend/app/styles.css` where applicable. Check late overrides, duplicate selectors and actual markup before editing. Keep Inter Variable and Lucide when available.
2. Identify the user's next action and the information needed to take it. Put project and environment in one compact toolbar. Keep one prominent action per task. Show feedback by the control that triggered it. Keep text left-aligned, numeric columns aligned, and names readable even when long.
3. Compose the screen with a dominant working area and a smaller contextual area where useful. Use one surface per independent task. Within it, use space, type and quiet dividers. Avoid nested cards, heavy outlines, arbitrary equal-height boxes, empty chart scaffolding and stacking all settings into a single long form.
4. Reuse shared components and semantic tokens. Change the responsible rule or component. Avoid accumulating page-wide overrides, positional selectors, or a chain of `!important` declarations. Preserve existing routes, permissions, API behavior and browser demo.

### Controls and states

- Use a single integrated trigger with a label or current value, spacing for the chevron, and a quiet fill. For native selects use `appearance: none` plus one decorative pointer-transparent chevron. Keep native semantics and keyboard operation. Use a tested accessible combobox if a fully custom popup is necessary.
- On pointer hover subtly tint the surface. No new rectangular frame, second border, bounce, scale or layout shift. Separate resting, selected, expanded and disabled states. Use `:focus-visible` for a single high-contrast keyboard ring. Preserve native focus when the browser requires it, including text entry. Never globally disable outlines. In high-contrast mode keep system focus visible.
- Chromium may keep `:focus-visible` on a native select after a click. If reproduced, use the preview's select-only pointer marker, cleared on blur or keyboard input. Verify Tab, click, arrow keys and Escape separately. In React use component handlers or the existing focus utility.
- Use 14–16 px body type, 12–13 px secondary labels, 16–20 px section titles, 24–32 px page titles. Start with 16–20 px card padding and 12–20 px gaps. Use compact radii on inputs, larger curves on surfaces and capsules for compact actions, filters and states. Keep touch targets at least 44 px. Respect reduced motion and BUGNUKE's motion preference.
- Use clear text with status color. Distinguish saved credentials, a successful provider check and model readiness. Distinguish an enrolled runner from one currently online. Derive progress, trends and history from real data. For zero runs show a useful first action and an unavailable rate. Never invent a pass, heartbeat or chart.

### Workflow patterns

- **Overview and executions** — lead with the current run, actionable failure or next setup step. Keep recent activity as rows. Use time, outcome, duration and evidence where available. Keep test authoring separate from running automation.
- **Settings and setup** — group by task with compact navigation or sections. Separate provider details from agent policy, contract import from API checks, and runner pairing from the runner list. Keep the saved provider, Test connection and its pending/result state together. Keep project type, custom type and user-defined account labels editable where supported. Never expose stored secrets.
- **Forms** — persistent labels above fields. Put the grid on the element containing the labels. A fieldset inside a grid must span the intended columns, have zero default frame and minimum inline size zero. Let URLs, JSON and long instructions span the row. Use two columns only when both fields fit. Preserve drafts on error. Verify Save advances and persisted values survive reopening before claiming that behavior.
- **Responsive layout** — size by available content width. Collapse secondary regions below the primary task and use a compact menu on narrow screens. Wrap actions, keep the active project identifiable, and allow only genuinely wide data tables to scroll within their own region. No global zoom, transform scaling, clipped popups or page-level horizontal overflow.

## Verify the rendered result

For changes, exercise the actual entry point in the intended checkout. Inspect screenshots at desktop, tablet and phone widths (for example 1440, 768, 390 and 320 px). Check long names, browser zoom, keyboard navigation, pointer hover and click, narrow touch layouts, and relevant empty, loading, success, error and disabled states. Verify readable contrast, visible focus, and no overlap or jump. Compare to the example, fix mismatches and render again.

Run applicable checks from `frontend` (`npm run typecheck`, `npm run build`). Report what was visually inspected, interacted with and persisted separately. If deploying as requested, verify the served revision and actual screen. A passing build or readiness endpoint alone cannot establish visual correctness. State any unverified behavior explicitly.
