import type { Map as MapLibreMap } from "maplibre-gl";
import { useEffect, useRef, useState, type RefObject } from "react";
import type { Selection } from "../map/selection";
import type { Tool } from "./drawing";
import { EditSession, type ToolSettings } from "./editSession";
import type { Rejection } from "./rejection";

export type { ToolSettings } from "./editSession";

export interface Editing {
  tool: Tool | null;
  setTool: (tool: Tool | null) => void;
  rejection: Rejection | null;
  dismiss: () => void;
  /** Reload the snapping data and the network tiles (after another editor's change). */
  reload: () => void;
  /** The last Place Node click was on no Pipe. */
  missed: boolean;
  zoomedOut: boolean;
}

/** Edit Mode on `map` while `on`: an `EditSession`, and its state for the screen. */
export function useEditing(
  map: MapLibreMap | null,
  on: boolean,
  settingsRef: RefObject<ToolSettings>,
  onSelect: (selection: Selection) => void,
): Editing {
  const [tool, setTool] = useState<Tool | null>(null);
  const [rejection, setRejection] = useState<Rejection | null>(null);
  const [missed, setMissed] = useState(false);
  const [zoomedOut, setZoomedOut] = useState(false);
  const sessionRef = useRef<EditSession | null>(null);
  const selectRef = useRef(onSelect);
  useEffect(() => {
    selectRef.current = onSelect;
  }, [onSelect]);

  useEffect(() => {
    if (!map || !on) return;
    const session = new EditSession(map, () => settingsRef.current, {
      onRejection: setRejection,
      onMissed: setMissed,
      onZoomedOut: setZoomedOut,
      onSelect: (selection) => {
        selectRef.current(selection);
      },
    });
    sessionRef.current = session;
    return () => {
      session.destroy();
      sessionRef.current = null;
    };
  }, [map, on, settingsRef]);

  useEffect(() => {
    sessionRef.current?.setTool(on ? tool : null);
  }, [on, tool]);

  return {
    tool: on ? tool : null,
    setTool,
    rejection,
    dismiss: () => {
      setRejection(null);
    },
    reload: () => sessionRef.current?.reload(),
    missed,
    zoomedOut,
  };
}
