import { Map as MapLibreMap, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useRef } from "react";
import { basemapVisibility, networkStyle, type Basemap } from "./style";

// MapLibre finds its worker next to its own module, which bundling breaks; point it at the
// copy Vite emits.
setWorkerUrl(workerUrl);

interface Props {
  basemap: Basemap;
}

function showBasemap(map: MapLibreMap, basemap: Basemap): void {
  for (const [layer, visibility] of Object.entries(basemapVisibility(basemap))) {
    map.setLayoutProperty(layer, "visibility", visibility);
  }
}

/** The MapLibre map over styles/network.json; attribution follows the visible basemap. */
export function NetworkMap({ basemap }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const chosen = useRef(basemap);

  useEffect(() => {
    if (!container.current) return;
    const instance = new MapLibreMap({
      container: container.current,
      style: networkStyle(window.location.origin),
    });
    void instance.once("load", () => {
      map.current = instance;
      showBasemap(instance, chosen.current);
    });
    return () => {
      map.current = null;
      instance.remove();
    };
  }, []);

  useEffect(() => {
    chosen.current = basemap;
    if (map.current) showBasemap(map.current, basemap);
  }, [basemap]);

  return <div ref={container} className="map" data-testid="map" />;
}
