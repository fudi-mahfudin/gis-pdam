import { VectorTile } from "@mapbox/vector-tile";
import { expect, type Page } from "@playwright/test";
import { PbfReader } from "pbf";
import { PNG } from "pngjs";

/** Password of the seeded `admin` and `viewer` users (deploy/tests/seed.sh). */
export const PASSWORD = process.env.E2E_PASSWORD ?? "e2e-password-123";

const BASEMAP_TILES = /tile\.openstreetmap\.org|server\.arcgisonline\.com/;

/** Basemap providers are a system boundary: serve plain white tiles instead. */
export async function stubBasemaps(page: Page): Promise<void> {
  const white = new PNG({ width: 256, height: 256 });
  white.data.fill(255);
  const body = PNG.sync.write(white);
  await page.route(BASEMAP_TILES, (route) => route.fulfill({ contentType: "image/png", body }));
}

export async function signIn(page: Page, username: string): Promise<void> {
  await page.goto("/");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Collects the Zone codes in every zones tile the browser receives. */
export function collectZoneCodes(page: Page): Set<string> {
  const codes = new Set<string>();
  page.on("response", (response) => {
    if (!response.url().includes("/tiles/zones/")) return;
    void response.body().then((body) => {
      const layer = new VectorTile(new PbfReader(body)).layers.zones;
      for (let i = 0; i < (layer?.length ?? 0); i++) {
        const code = layer?.feature(i).properties.code;
        if (typeof code === "string") codes.add(code);
      }
    });
  });
  return codes;
}

type Rgb = readonly [number, number, number];

/** Share of the map's pixels that `matches` picks out (over the white basemap stub). */
export async function colouredShare(page: Page, matches: (rgb: Rgb) => boolean): Promise<number> {
  const png = PNG.sync.read(await page.getByTestId("map").screenshot());
  let hits = 0;
  for (let i = 0; i < png.data.length; i += 4) {
    const [r = 0, g = 0, b = 0] = png.data.subarray(i, i + 3);
    if (matches([r, g, b])) hits++;
  }
  return hits / (png.width * png.height);
}

/** Whether the pixel at (x, y) of a screenshot matches. */
function pixelMatches(png: PNG, x: number, y: number, matches: (rgb: Rgb) => boolean): boolean {
  const i = (y * png.width + x) * 4;
  const [r = 0, g = 0, b = 0] = png.data.subarray(i, i + 3);
  return matches([r, g, b]);
}

/**
 * A point on the map (relative to it) whose 5×5 neighbourhood all `matches`, so a click there
 * lands on the feature drawn in that colour; null if none is drawn.
 */
export async function findDrawn(
  page: Page,
  matches: (rgb: Rgb) => boolean,
): Promise<{ x: number; y: number } | null> {
  const png = PNG.sync.read(await page.getByTestId("map").screenshot());
  const scale = png.width / ((await page.getByTestId("map").boundingBox())?.width ?? png.width);
  for (let y = 2; y < png.height - 2; y++) {
    for (let x = 2; x < png.width - 2; x++) {
      let all = true;
      for (let dy = -2; dy <= 2 && all; dy++) {
        for (let dx = -2; dx <= 2 && all; dx++) all = pixelMatches(png, x + dx, y + dy, matches);
      }
      if (all) return { x: x / scale, y: y / scale };
    }
  }
  return null;
}

/** The Primary Distribution Pipe red (#e31a1c). */
export const isPrimaryRed = ([r, g, b]: Rgb): boolean => r - g > 80 && r - b > 80;

/** Share of the map's pixels tinted by the Zone colour (#1f78b4). */
export function zoneColouredShare(page: Page): Promise<number> {
  return colouredShare(page, ([r, , b]) => b - r > 20);
}

/** Share of the map's pixels drawn in the Primary Distribution Pipe red (#e31a1c). */
export function primaryPipeShare(page: Page): Promise<number> {
  return colouredShare(page, isPrimaryRed);
}

/** The e2e stack holds the Karawaci dataset (`just test-e2e` loads it when it is present). */
export const KARAWACI = process.env.E2E_DATASET === "karawaci";

export async function expectAttribution(page: Page, text: RegExp, absent: RegExp): Promise<void> {
  const attribution = page.locator(".maplibregl-ctrl-attrib");
  await expect(attribution).toContainText(text);
  await expect(attribution).not.toContainText(absent);
}
