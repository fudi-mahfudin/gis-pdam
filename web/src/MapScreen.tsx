import { useState } from "react";
import { api, type Session } from "./api/client";
import { FeatureSection } from "./feature/FeatureSection";
import { BasemapPicker } from "./map/BasemapPicker";
import { LayerFilters } from "./map/LayerFilters";
import { LAYER_GROUPS, type LayerGroup } from "./map/layers";
import { LayersLegend } from "./map/LayersLegend";
import { NetworkMap } from "./map/NetworkMap";
import type { Selection } from "./map/selection";
import type { Basemap } from "./map/style";
import { useFilters } from "./map/useFilters";
import { strings } from "./strings";

interface Props {
  session: Session;
  onSignedOut: () => void;
}

/** The main screen: header, left sidebar and the full-width map (docs/spec/ui.md § Layout). */
export function MapScreen({ session, onSignedOut }: Props) {
  const [basemap, setBasemap] = useState<Basemap>("osm");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [shown, setShown] = useState<ReadonlySet<LayerGroup>>(() => new Set(LAYER_GROUPS));
  const { catalogue, specs, setSpec, layerFilters } = useFilters();

  function toggle(group: LayerGroup) {
    setShown((current) => {
      const next = new Set(current);
      if (!next.delete(group)) next.add(group);
      return next;
    });
  }

  async function signOut() {
    await api.POST("/api/auth/logout");
    onSignedOut();
  }

  return (
    <div className="screen">
      <header className="header">
        <span className="logo">{strings.appName}</span>
        <span className="spacer" />
        <span className="user" data-testid="current-user">
          {session.username} · {strings.roles[session.role]}
        </span>
        <button type="button" onClick={() => void signOut()}>
          {strings.header.logout}
        </button>
      </header>
      <aside className="sidebar">
        <FeatureSection selection={selection} />
        <section aria-label={strings.layers.title}>
          <h2>{strings.layers.title}</h2>
          <LayersLegend shown={shown} onToggle={toggle} />
          {catalogue && <LayerFilters catalogue={catalogue} specs={specs} onChange={setSpec} />}
          <BasemapPicker value={basemap} onChange={setBasemap} />
        </section>
      </aside>
      <NetworkMap
        basemap={basemap}
        shown={shown}
        filters={layerFilters}
        selection={selection}
        onSelect={setSelection}
      />
    </div>
  );
}
