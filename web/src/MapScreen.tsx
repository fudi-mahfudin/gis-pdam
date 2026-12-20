import { useState } from "react";
import { useAnalysis } from "./analysis/useAnalysis";
import type { Session } from "./api/client";
import { ResultsDock, useDock } from "./dock/ResultsDock";
import { FeatureSection } from "./feature/FeatureSection";
import { Header } from "./Header";
import { LayersSection } from "./map/LayersSection";
import { NetworkMap } from "./map/NetworkMap";
import type { Selection } from "./map/selection";
import { useLayers } from "./map/useLayers";
import { reportTab, zoneOptions } from "./reports/reportTab";
import { useSearchResults } from "./search/useSearchResults";

interface Props {
  session: Session;
  onSignedOut: () => void;
}

/** The main screen: header, left sidebar, the map and the results dock (docs/spec/ui.md § Layout). */
export function MapScreen({ session, onSignedOut }: Props) {
  const [selection, setSelection] = useState<Selection | null>(null);
  const { basemap, setBasemap, shown, toggle, catalogue, specs, setSpec, layerFilters } =
    useLayers();
  const dock = useDock();
  const analysis = useAnalysis(setSelection, dock);
  const results = useSearchResults(setSelection, dock.open);

  return (
    <div className="screen">
      <Header
        session={session}
        onSignedOut={onSignedOut}
        specs={specs}
        zones={zoneOptions(catalogue)}
        onReport={(report) => {
          dock.open(reportTab(report));
        }}
        search={results.searchBox}
        validation={{ goTo: results.goTo, openTab: dock.open }}
      />
      <aside className="sidebar">
        <FeatureSection selection={selection} actions={analysis.actions(selection)} />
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
      <NetworkMap
        basemap={basemap}
        shown={shown}
        filters={layerFilters}
        selection={selection}
        onSelect={setSelection}
        focus={results.focus}
        highlight={analysis.highlight}
        analysisFocus={analysis.focus}
      />
      {analysis.toast}
      <ResultsDock {...dock} />
    </div>
  );
}
