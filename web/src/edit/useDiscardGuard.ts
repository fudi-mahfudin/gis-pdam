import { useCallback, useRef } from "react";
import { strings } from "../strings";

/**
 * "Discard changes?" (ui.md § Edit Mode): `onDirty` is told whether the form holds unsaved
 * input, and `guard(action)` asks before an action that would drop it (selecting another
 * feature, leaving Edit Mode); declining cancels the action.
 */
export function useDiscardGuard() {
  const dirty = useRef(false);
  const onDirty = useCallback((value: boolean) => {
    dirty.current = value;
  }, []);
  const guard = useCallback(
    <A extends unknown[]>(action: (...args: A) => void) =>
      (...args: A) => {
        if (dirty.current && !window.confirm(strings.edit.discard)) return;
        dirty.current = false;
        action(...args);
      },
    [],
  );
  return { onDirty, guard };
}
