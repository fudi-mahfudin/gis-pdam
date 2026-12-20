import type { Map as MapLibreMap } from "maplibre-gl";
import { useMemo, useState } from "react";
import { useAnalysis } from "./analysis/useAnalysis";
import type { Session } from "./api/client";
import { ResultsDock, useDock } from "./dock/ResultsDock";
import { useEditMode } from "./edit/EditMode";
import { Header } from "./Header";
import { MapArea } from "./map/MapArea";
import type { Selection } from "./map/selection";
import { useLayers } from "./map/useLayers";
import { reportTab, zoneOptions } from "./reports/reportTab";
import { useSearchResults } from "./search/useSearchResults";
import { Sidebar } from "./Sidebar";

interface Props {
  session: Session;
  onSignedOut: () => void;
}

/** The main screen: header, left sidebar, the map and the results dock (docs/spec/ui.md § Layout). */
export function MapScreen({ session, onSignedOut }: Props) {
  const [selection, setSelection] = useState<Selection | null>(null);
  const layers = useLayers();
  const dock = useDock();
  const [map, setMap] = useState<MapLibreMap | null>(null);
  // A write selects its feature at once; the user's own choices ask "Discard changes?" first.
  const edit = useEditMode(session.role, map, setSelection);
  const { guard } = edit;
  const select = useMemo(() => guard(setSelection), [guard]);
  const analysis = useAnalysis(select, dock);
  const results = useSearchResults(select, dock.open);

  return (
    <div className="screen">
      <Header
        session={session}
        onSignedOut={onSignedOut}
        edit={edit}
        specs={layers.specs}
        zones={zoneOptions(layers.catalogue)}
        extent={() => map?.getBounds().toArray().flat() ?? null}
        onReport={(report, request) => {
          dock.open(reportTab(report, request));
        }}
        search={results.searchBox}
        validation={{ goTo: results.goTo, openTab: dock.open }}
      />
      <Sidebar
        edit={edit}
        selection={selection}
        actions={analysis.actions(selection)}
        layers={layers}
      />
      <MapArea
        basemap={layers.basemap}
        shown={layers.shown}
        filters={layers.layerFilters}
        selection={selection}
        onSelect={select}
        focus={results.focus}
        highlight={analysis.highlight}
        analysisFocus={analysis.focus}
        onLoad={setMap}
        edit={edit}
        fixes={{ openTab: dock.open, goTo: results.goTo }}
      />
      {analysis.toast}
      <ResultsDock {...dock} />
    </div>
  );
}
