import { useState } from "react";
import { LAYER_GROUPS, type LayerGroup } from "./layers";
import type { Basemap } from "./style";
import { useFilters } from "./useFilters";

/**
 * The user's choices in Layers & legend: the basemap, the layer groups switched on (all at
 * first) with their toggle, and the filters (`useFilters`).
 */
export function useLayers() {
  const [basemap, setBasemap] = useState<Basemap>("osm");
  const [shown, setShown] = useState<ReadonlySet<LayerGroup>>(() => new Set(LAYER_GROUPS));

  function toggle(group: LayerGroup) {
    setShown((current) => {
      const next = new Set(current);
      if (!next.delete(group)) next.add(group);
      return next;
    });
  }

  return { basemap, setBasemap, shown, toggle, ...useFilters() };
}
