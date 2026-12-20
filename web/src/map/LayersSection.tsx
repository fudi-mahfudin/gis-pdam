import { strings } from "../strings";
import { BasemapPicker } from "./BasemapPicker";
import { LayerFilters } from "./LayerFilters";
import type { LayerGroup } from "./layers";
import { LayersLegend } from "./LayersLegend";
import type { Basemap } from "./style";

type FilterProps = Parameters<typeof LayerFilters>[0];

interface Props {
  shown: ReadonlySet<LayerGroup>;
  onToggle: (group: LayerGroup) => void;
  catalogue: FilterProps["catalogue"] | null;
  specs: FilterProps["specs"];
  onFilter: FilterProps["onChange"];
  basemap: Basemap;
  onBasemap: (basemap: Basemap) => void;
}

/** The sidebar's Layers & legend section: layer switches, their Filter sections, the basemap. */
export function LayersSection({ shown, onToggle, catalogue, specs, onFilter, ...rest }: Props) {
  return (
    <section aria-label={strings.layers.title}>
      <h2>{strings.layers.title}</h2>
      <LayersLegend shown={shown} onToggle={onToggle} />
      {catalogue && <LayerFilters catalogue={catalogue} specs={specs} onChange={onFilter} />}
      <BasemapPicker value={rest.basemap} onChange={rest.onBasemap} />
    </section>
  );
}
