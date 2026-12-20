import { useState } from "react";
import type { Session } from "./api/client";
import { ResultsDock } from "./dock/ResultsDock";
import { FeatureSection } from "./feature/FeatureSection";
import { Header } from "./Header";
import { LAYER_GROUPS, type LayerGroup } from "./map/layers";
import { LayersSection } from "./map/LayersSection";
import { NetworkMap } from "./map/NetworkMap";
import type { Selection } from "./map/selection";
import type { Basemap } from "./map/style";
import { useFilters } from "./map/useFilters";
import { useSearchResults } from "./search/useSearchResults";

interface Props {
  session: Session;
  onSignedOut: () => void;
}

/** The main screen: header, left sidebar, the map and the results dock (docs/spec/ui.md § Layout). */
export function MapScreen({ session, onSignedOut }: Props) {
  const [basemap, setBasemap] = useState<Basemap>("osm");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [shown, setShown] = useState<ReadonlySet<LayerGroup>>(() => new Set(LAYER_GROUPS));
  const { catalogue, specs, setSpec, layerFilters } = useFilters();
  const results = useSearchResults(setSelection);

  function toggle(group: LayerGroup) {
    setShown((current) => {
      const next = new Set(current);
      if (!next.delete(group)) next.add(group);
      return next;
    });
  }

  return (
    <div className="screen">
      <Header session={session} onSignedOut={onSignedOut} {...results.searchBox} />
      <aside className="sidebar">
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
      <NetworkMap
        basemap={basemap}
        shown={shown}
        filters={layerFilters}
        selection={selection}
        onSelect={setSelection}
        focus={results.focus}
      />
      <ResultsDock
        dock={results.dock}
        onChange={results.setDock}
        onClose={results.closeTab}
        onRowClick={results.goTo}
      />
    </div>
  );
}
