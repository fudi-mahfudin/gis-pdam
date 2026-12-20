import type { Map as MapLibreMap } from "maplibre-gl";
import { useRef, useState } from "react";
import type { Role } from "../api/client";
import type { Selection } from "../map/selection";
import type { FormEditing } from "../feature/FeatureSection";
import { strings } from "../strings";
import { AddCustomerForm } from "./AddCustomerForm";
import { createCustomer } from "./customerApi";
import { saveFeature, saveFix } from "./saveApi";
import { DEFAULT_SETTINGS, ToolPanel } from "./ToolPanel";
import { useDiscardGuard } from "./useDiscardGuard";
import { useEditing, type ToolSettings } from "./useEditing";

/** Editors and Admins may turn Edit Mode on (US-09); Viewers never see the toggle. */
export function mayEdit(role: Role): boolean {
  return role === "admin" || role === "editor";
}

/**
 * Edit Mode for the signed-in user: the toggle, the tool settings, the editing on `map`, and the
 * editable form (`form`, null outside Edit Mode). `guard(action)` asks "Discard changes?" first
 * while the form holds unsaved input; leaving Edit Mode is guarded too.
 */
export function useEditMode(
  role: Role,
  map: MapLibreMap | null,
  onSelect: (s: Selection | null) => void,
) {
  const [on, setOn] = useState(false);
  const [settings, setSettingsState] = useState<ToolSettings>(DEFAULT_SETTINGS);
  const latest = useRef(settings);
  const editing = useEditing(map, on && mayEdit(role), latest, onSelect);
  const { guard, onDirty } = useDiscardGuard();
  const form: FormEditing | null = on
    ? {
        revision: editing.revision,
        onDirty,
        onSave: (detail, changes, unsaved) =>
          editing.submit(saveFeature(detail, changes), {
            unsaved,
            fix: saveFix(detail, changes),
          }),
      }
    : null;
  let notice: string | null = null;
  if (on && editing.zoomedOut) notice = strings.edit.zoomIn;
  else if (on && editing.tool === "place-node" && editing.missed)
    notice = settings.node.node_type === "Hydrant" ? strings.edit.missedNode : strings.edit.missed;
  return {
    allowed: mayEdit(role),
    on,
    toggle: guard(() => {
      setOn((current) => !current);
    }),
    guard,
    form,
    settings,
    setSettings: (next: ToolSettings) => {
      latest.current = next;
      setSettingsState(next);
    },
    notice,
    ...editing,
  };
}

/** The sidebar's Edit Mode panel (tool hint and settings, and Add Customer's form), shown only
 * while Edit Mode is on. */
export function EditModePanel({ edit }: { edit: ReturnType<typeof useEditMode> }) {
  if (!edit.on) return null;
  return (
    <>
      <ToolPanel {...edit} onChange={edit.setSettings} />
      {edit.tool === "add-customer" && (
        <AddCustomerForm
          adding={edit.adding}
          onSave={(attributes, point) => edit.submit(createCustomer(attributes, point))}
        />
      )}
    </>
  );
}
