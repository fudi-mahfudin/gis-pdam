import { useState } from "react";
import { strings } from "../strings";
import { BasemapPicker } from "./BasemapPicker";
import { LayerFilters } from "./LayerFilters";
import type { FilterCatalogue, FilterLayer, FilterSpec, FilterSpecs } from "./filters";
import { LAYER_GROUPS, type LayerGroup } from "./layers";
import { LayersLegend } from "./LayersLegend";
import type { Basemap } from "./style";

interface Props {
  shown: ReadonlySet<LayerGroup>;
  onToggle: (group: LayerGroup) => void;
  catalogue: FilterCatalogue | null;
  specs: FilterSpecs;
  onFilter: (layer: FilterLayer, spec: FilterSpec) => void;
  basemap: Basemap;
  onBasemap: (basemap: Basemap) => void;
}

/** The sidebar's Layers & legend section: layer toggles, Filter sections, basemap. */
export function LayersSection(props: Props) {
  return (
    <section aria-label={strings.layers.title}>
      <h2>{strings.layers.title}</h2>
      <LayersLegend shown={props.shown} onToggle={props.onToggle} />
      {props.catalogue && (
        <LayerFilters catalogue={props.catalogue} specs={props.specs} onChange={props.onFilter} />
      )}
      <BasemapPicker value={props.basemap} onChange={props.onBasemap} />
    </section>
  );
}

/** Which layer groups are switched on (all at first), and a switch for one of them. */
export function useShownLayers(): [ReadonlySet<LayerGroup>, (group: LayerGroup) => void] {
  const [shown, setShown] = useState<ReadonlySet<LayerGroup>>(() => new Set(LAYER_GROUPS));
  function toggle(group: LayerGroup) {
    setShown((current) => {
      const next = new Set(current);
      if (!next.delete(group)) next.add(group);
      return next;
    });
  }
  return [shown, toggle];
}
