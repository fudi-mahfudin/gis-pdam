import { strings } from "../strings";

/** The Edit Mode toggle, red while on (ui.md § Edit Mode). */
export function EditModeToggle({ on, onToggle }: { on: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      className={on ? "edit-mode on" : "edit-mode"}
      aria-pressed={on}
      onClick={onToggle}
    >
      {strings.edit.mode}
    </button>
  );
}
