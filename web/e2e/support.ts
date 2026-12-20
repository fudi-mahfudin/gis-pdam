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

/** Share of the map's pixels tinted by the Zone colour (#1f78b4) over the white basemap stub. */
export async function zoneColouredShare(page: Page): Promise<number> {
  const png = PNG.sync.read(await page.getByTestId("map").screenshot());
  let blue = 0;
  for (let i = 0; i < png.data.length; i += 4) {
    const [r = 0, , b = 0] = png.data.subarray(i, i + 3);
    if (b - r > 20) blue++;
  }
  return blue / (png.width * png.height);
}

export async function expectAttribution(page: Page, text: RegExp, absent: RegExp): Promise<void> {
  const attribution = page.locator(".maplibregl-ctrl-attrib");
  await expect(attribution).toContainText(text);
  await expect(attribution).not.toContainText(absent);
}
