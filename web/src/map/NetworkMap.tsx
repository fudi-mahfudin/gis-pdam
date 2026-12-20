import { Map as MapLibreMap, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useRef } from "react";
import { layerVisibility, type LayerGroup } from "./layers";
import { basemapVisibility, networkStyle, type Basemap } from "./style";

// MapLibre finds its worker next to its own module, which bundling breaks; point it at the
// copy Vite emits.
setWorkerUrl(workerUrl);

interface Props {
  basemap: Basemap;
  shown: ReadonlySet<LayerGroup>;
}

function setVisibility(map: MapLibreMap, visibility: Record<string, "visible" | "none">): void {
  for (const [layer, value] of Object.entries(visibility)) {
    map.setLayoutProperty(layer, "visibility", value);
  }
}

/**
 * The MapLibre map over styles/network.json: the chosen basemap (attribution follows it) and the
 * network layers switched on in Layers & legend.
 */
export function NetworkMap({ basemap, shown }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const chosen = useRef(basemap);
  const layers = useRef(shown);

  useEffect(() => {
    if (!container.current) return;
    const instance = new MapLibreMap({
      container: container.current,
      style: networkStyle(window.location.origin),
    });
    void instance.once("load", () => {
      map.current = instance;
      setVisibility(instance, basemapVisibility(chosen.current));
      setVisibility(instance, layerVisibility(layers.current));
    });
    return () => {
      map.current = null;
      instance.remove();
    };
  }, []);

  useEffect(() => {
    chosen.current = basemap;
    if (map.current) setVisibility(map.current, basemapVisibility(basemap));
  }, [basemap]);

  useEffect(() => {
    layers.current = shown;
    if (map.current) setVisibility(map.current, layerVisibility(shown));
  }, [shown]);

  return <div ref={container} className="map" data-testid="map" />;
}
