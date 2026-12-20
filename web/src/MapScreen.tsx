import type { Map as MapLibreMap } from "maplibre-gl";
import { useState } from "react";
import type { Session } from "./api/client";
import { RejectionBanner } from "./edit/RejectionBanner";
import { ToolPanel } from "./edit/ToolPanel";
import { useEditMode } from "./edit/useEditMode";
import { FeatureSection } from "./feature/FeatureSection";
import { LayersSection, useShownLayers } from "./map/LayersSection";
import { NetworkMap } from "./map/NetworkMap";
import type { Selection } from "./map/selection";
import type { Basemap } from "./map/style";
import { useFilters } from "./map/useFilters";
import { ScreenHeader } from "./ScreenHeader";

interface Props {
  session: Session;
  onSignedOut: () => void;
}

function ignore(): void {
  // A click while drawing belongs to the tool.
}

/** The main screen: header, left sidebar and the full-width map (docs/spec/ui.md § Layout). */
export function MapScreen({ session, onSignedOut }: Props) {
  const [basemap, setBasemap] = useState<Basemap>("osm");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [shown, toggle] = useShownLayers();
  const { catalogue, specs, setSpec, layerFilters } = useFilters();
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const edit = useEditMode(session.role, map, setSelection);

  return (
    <div className="screen">
      <ScreenHeader session={session} onSignedOut={onSignedOut} edit={edit} />
      <aside className="sidebar">
        {edit.on && (
          <ToolPanel
            tool={edit.tool}
            settings={edit.settings}
            onChange={edit.setSettings}
            notice={edit.notice}
          />
        )}
        <FeatureSection selection={selection} />
        <LayersSection
          shown={shown}
          onToggle={toggle}
          catalogue={catalogue ?? null}
          specs={specs}
          onSpec={setSpec}
          basemap={basemap}
          onBasemap={setBasemap}
        />
      </aside>
      <div className="map-area">
        <NetworkMap
          basemap={basemap}
          shown={shown}
          filters={layerFilters}
          selection={selection}
          // While a tool draws, its clicks are not selections.
          onSelect={edit.tool ? ignore : setSelection}
          onLoad={setMap}
        />
        <RejectionBanner
          rejection={edit.rejection}
          onDismiss={edit.dismiss}
          onReload={edit.reload}
        />
      </div>
    </div>
  );
}
