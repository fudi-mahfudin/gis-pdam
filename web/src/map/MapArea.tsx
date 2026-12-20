import type { ComponentProps } from "react";
import type { Tool } from "../edit/drawing";
import type { Rejection } from "../edit/rejection";
import { RejectionBanner } from "../edit/RejectionBanner";
import { NetworkMap } from "./NetworkMap";

interface Props extends ComponentProps<typeof NetworkMap> {
  edit: { tool: Tool | null; rejection: Rejection | null; dismiss: () => void; reload: () => void };
}

function ignore(): void {
  // A click while a tool draws belongs to the tool, not to the selection.
}

/** The map with what floats over it: the rejection banner, top-centre (ui.md § Layout). */
export function MapArea({ edit, onSelect, ...map }: Props) {
  return (
    <div className="map-area">
      <NetworkMap {...map} onSelect={edit.tool ? ignore : onSelect} />
      <RejectionBanner rejection={edit.rejection} onDismiss={edit.dismiss} onReload={edit.reload} />
    </div>
  );
}
