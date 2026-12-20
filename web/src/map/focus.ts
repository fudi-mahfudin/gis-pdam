import { Marker, type Map as MapLibreMap } from "maplibre-gl";
import { useEffect, useRef, type RefObject } from "react";

/** [west, south, east, north] in EPSG:4326, as `network.search()` gives it. */
export type Bbox = readonly number[];

/** Where the map should go: a feature's extent, or a typed position that gets a marker. */
export type MapFocus = { kind: "bounds"; bbox: Bbox } | { kind: "point"; lon: number; lat: number };

/** A point feature (or a short Pipe) is shown at this zoom, where Customers are drawn. */
const FEATURE_MAX_ZOOM = 18;
const POSITION_ZOOM = 17;
const PADDING = 48;

/**
 * Moves `map` to `focus`. A typed position gets a temporary marker, which the next focus
 * removes; the marker returned is the one now shown, if any.
 */
export function applyFocus(map: MapLibreMap, focus: MapFocus, previous: Marker | null) {
  previous?.remove();
  if (focus.kind === "point") {
    map.jumpTo({ center: [focus.lon, focus.lat], zoom: POSITION_ZOOM });
    const marker = new Marker({ color: "#d7191c" }).setLngLat([focus.lon, focus.lat]).addTo(map);
    marker.getElement().dataset.testid = "search-marker";
    return marker;
  }
  const [west = 0, south = 0, east = 0, north = 0] = focus.bbox;
  map.fitBounds(
    [
      [west, south],
      [east, north],
    ],
    { maxZoom: FEATURE_MAX_ZOOM, padding: PADDING, animate: false },
  );
  return null;
}

/** Moves the map (once loaded) to each new `focus`, keeping the marker of the latest one. */
export function useFocus(map: RefObject<MapLibreMap | null>, focus: MapFocus | null): void {
  const marker = useRef<Marker | null>(null);
  useEffect(() => {
    if (map.current && focus) marker.current = applyFocus(map.current, focus, marker.current);
  }, [map, focus]);
}
