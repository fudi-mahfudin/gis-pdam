/** A WGS84 position typed into the search box. */
export interface LatLon {
  lat: number;
  lon: number;
}

const NUMBER = String.raw`[-+]?\d+(?:\.\d+)?`;
const PAIR = new RegExp(String.raw`^\s*(${NUMBER})\s*[,\s]\s*(${NUMBER})\s*$`);

/**
 * Reads a pasted decimal `lat, lon` (e.g. `-6.18, 106.62`), or null if `text` is not one.
 * DMS and UTM are not supported (ui.md § Search); this never asks the api.
 */
export function parseLatLon(text: string): LatLon | null {
  const match = PAIR.exec(text);
  if (!match) return null;
  const lat = Number(match[1]);
  const lon = Number(match[2]);
  if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return { lat, lon };
}
