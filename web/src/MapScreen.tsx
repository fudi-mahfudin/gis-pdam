import type { Map as MapLibreMap } from "maplibre-gl";
import { useState } from "react";
import type { Session } from "./api/client";
import { ResultsDock, useDock } from "./dock/ResultsDock";
import { EditModePanel, useEditMode } from "./edit/EditMode";
import { FeatureSection } from "./feature/FeatureSection";
import { Header } from "./Header";
import { LayersSection, useShownLayers } from "./map/LayersSection";
import { MapArea } from "./map/MapArea";
import type { Selection } from "./map/selection";
import type { Basemap } from "./map/style";
import { useFilters } from "./map/useFilters";
import { reportTab, zoneOptions } from "./reports/reportTab";
import { useSearchResults } from "./search/useSearchResults";

interface Props {
  session: Session;
  onSignedOut: () => void;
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
  const results = useSearchResults(setSelection, dock.open);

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
        search={results.searchBox}
      />
      <aside className="sidebar">
        <EditModePanel edit={edit} />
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
        onSelect={setSelection}
        onLoad={setMap}
        edit={edit}
        focus={results.focus}
      />
      <ResultsDock {...dock} />
    </div>
  );
}
