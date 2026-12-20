import type { Map as MapLibreMap } from "maplibre-gl";
import { useState } from "react";
import type { Session } from "./api/client";
import { ResultsDock, useDock } from "./dock/ResultsDock";
import { ToolPanel } from "./edit/ToolPanel";
import { useEditMode } from "./edit/useEditMode";
import { FeatureSection } from "./feature/FeatureSection";
import { Header } from "./Header";
import { LayersSection, useShownLayers } from "./map/LayersSection";
import { MapArea } from "./map/MapArea";
import type { Selection } from "./map/selection";
import type { Basemap } from "./map/style";
import { useFilters } from "./map/useFilters";
import { reportTab, zoneOptions } from "./reports/reportTab";

interface Props {
  session: Session;
  onSignedOut: () => void;
}

function ignore(): void {
  // A click while drawing belongs to the tool.
}

/** The main screen: header, left sidebar, the map and the results dock (docs/spec/ui.md § Layout). */
export function MapScreen({ session, onSignedOut }: Props) {
  const [basemap, setBasemap] = useState<Basemap>("osm");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [shown, toggle] = useShownLayers();
  const { catalogue, specs, setSpec, layerFilters } = useFilters();
  const dock = useDock();
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const edit = useEditMode(session.role, map, setSelection);

  return (
    <div className="screen">
      <Header
        session={session}
        onSignedOut={onSignedOut}
        edit={edit}
        specs={specs}
        zones={zoneOptions(catalogue)}
        onReport={(report) => {
          dock.open(reportTab(report));
        }}
      />
      <aside className="sidebar">
        {edit.on && <ToolPanel {...edit} onChange={edit.setSettings} />}
        <FeatureSection selection={selection} />
        <LayersSection
          shown={shown}
          onToggle={toggle}
          catalogue={catalogue}
          specs={specs}
          onFilter={setSpec}
          basemap={basemap}
          onBasemap={setBasemap}
        />
      </aside>
      <MapArea
        basemap={basemap}
        shown={shown}
        filters={layerFilters}
        selection={selection}
        // While a tool draws, its clicks are not selections.
        onSelect={edit.tool ? ignore : setSelection}
        onLoad={setMap}
        rejection={edit.rejection}
        onDismiss={edit.dismiss}
        onReload={edit.reload}
      />
      <ResultsDock {...dock} />
    </div>
  );
}
