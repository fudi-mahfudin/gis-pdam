import { useState } from "react";
import { api, type Session } from "./api/client";
import { BasemapPicker } from "./map/BasemapPicker";
import { NetworkMap } from "./map/NetworkMap";
import type { Basemap } from "./map/style";
import { strings } from "./strings";

interface Props {
  session: Session;
  onSignedOut: () => void;
}

/** The main screen: header, left sidebar and the full-width map (docs/spec/ui.md § Layout). */
export function MapScreen({ session, onSignedOut }: Props) {
  const [basemap, setBasemap] = useState<Basemap>("osm");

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
        <section aria-label={strings.layers.title}>
          <h2>{strings.layers.title}</h2>
          <BasemapPicker value={basemap} onChange={setBasemap} />
        </section>
      </aside>
      <NetworkMap basemap={basemap} />
    </div>
  );
}
