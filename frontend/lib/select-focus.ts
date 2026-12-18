import type { SyntheticEvent } from "react";

function markPointer(e: SyntheticEvent) {
  if (!(e.target instanceof HTMLSelectElement)) return;
  if (e.type === "pointerdown") e.target.dataset.pointer = "true";
  else delete e.target.dataset.pointer;
}

export const selectFocus = {
  onPointerDown: markPointer,
  onKeyDown: markPointer,
  onBlur: markPointer,
};
