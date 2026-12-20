import type { ComponentProps } from "react";
import { RejectionBanner } from "../edit/RejectionBanner";
import { NetworkMap } from "./NetworkMap";

type Props = ComponentProps<typeof NetworkMap> & ComponentProps<typeof RejectionBanner>;

/** The map with what floats over it: the rejection banner, top-centre (ui.md § Layout). */
export function MapArea({ rejection, onDismiss, onReload, ...map }: Props) {
  return (
    <div className="map-area">
      <NetworkMap {...map} />
      <RejectionBanner rejection={rejection} onDismiss={onDismiss} onReload={onReload} />
    </div>
  );
}
