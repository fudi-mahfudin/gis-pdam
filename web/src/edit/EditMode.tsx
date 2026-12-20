import type { Map as MapLibreMap } from "maplibre-gl";
import { useRef, useState } from "react";
import type { Role } from "../api/client";
import type { Selection } from "../map/selection";
import { strings } from "../strings";
import { DEFAULT_SETTINGS, ToolPanel } from "./ToolPanel";
import { useEditing, type ToolSettings } from "./useEditing";

/** Editors and Admins may turn Edit Mode on (US-09); Viewers never see the toggle. */
export function mayEdit(role: Role): boolean {
  return role === "admin" || role === "editor";
}

/** Edit Mode for the signed-in user: the toggle, the tool settings and the editing on `map`. */
export function useEditMode(role: Role, map: MapLibreMap | null, onSelect: (s: Selection) => void) {
  const [on, setOn] = useState(false);
  const [settings, setSettingsState] = useState<ToolSettings>(DEFAULT_SETTINGS);
  const latest = useRef(settings);
  const editing = useEditing(map, on && mayEdit(role), latest, onSelect);
  let notice: string | null = null;
  if (on && editing.zoomedOut) notice = strings.edit.zoomIn;
  else if (on && editing.tool === "place-node" && editing.missed) notice = strings.edit.missed;
  return {
    allowed: mayEdit(role),
    on,
    toggle: () => {
      setOn((current) => !current);
    },
    settings,
    setSettings: (next: ToolSettings) => {
      latest.current = next;
      setSettingsState(next);
    },
    notice,
    ...editing,
  };
}

/** The sidebar's Edit Mode panel (tool hint and settings), shown only while Edit Mode is on. */
export function EditModePanel({ edit }: { edit: ReturnType<typeof useEditMode> }) {
  if (!edit.on) return null;
  return <ToolPanel {...edit} onChange={edit.setSettings} />;
}
