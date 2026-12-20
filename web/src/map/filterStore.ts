import {
  FILTER_LAYERS,
  type FilterSpec,
  type FilterSpecs,
  type OptionValue,
  type Range,
} from "./filters";

/** Filters persist in localStorage, not in the URL (docs/spec/ui.md § Filters). */
const KEY = "pdam.filters";

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** The saved filter specs; anything unreadable starts the map unfiltered. */
export function loadFilterSpecs(storage: Pick<Storage, "getItem">): FilterSpecs {
  try {
    const saved: unknown = JSON.parse(storage.getItem(KEY) ?? "{}");
    if (!isObject(saved)) return {};
    // Fields are not checked here: the map ignores unknown ones, and the server rejects them.
    const layers = Object.entries(saved).filter(
      ([layer, spec]) => (FILTER_LAYERS as readonly string[]).includes(layer) && isObject(spec),
    );
    return Object.fromEntries(layers);
  } catch {
    return {};
  }
}

/** Saves the specs, leaving out layers without a filter. */
export function saveFilterSpecs(storage: Pick<Storage, "setItem">, specs: FilterSpecs): void {
  const kept = Object.entries(specs).filter(([, spec]) => Object.keys(spec).length > 0);
  storage.setItem(KEY, JSON.stringify(Object.fromEntries(kept)));
}

function isEmpty(wanted: OptionValue[] | Range): boolean {
  if (Array.isArray(wanted)) return wanted.length === 0;
  return wanted.min === undefined && wanted.max === undefined;
}

/** `spec` with `field` set to `wanted`; no values or an open range removes the field. */
export function withField(
  spec: FilterSpec,
  field: string,
  wanted: OptionValue[] | Range,
): FilterSpec {
  const rest = Object.fromEntries(Object.entries(spec).filter(([key]) => key !== field));
  return isEmpty(wanted) ? rest : { ...rest, [field]: wanted };
}
