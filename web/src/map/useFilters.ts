import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { loadFilterSpecs, saveFilterSpecs } from "./filterStore";
import {
  styleLayerFilters,
  type FilterCatalogue,
  type FilterLayer,
  type FilterSpec,
  type FilterSpecs,
} from "./filters";
import { networkStyle } from "./style";

// The style's own layer filters, which the filter specs are added to.
const baseStyle = networkStyle("");

/**
 * The filter catalogue from the API, the user's filter specs (kept in localStorage), and the
 * style layer filters they make. Until the catalogue arrives the map draws unfiltered.
 */
export function useFilters() {
  const [catalogue, setCatalogue] = useState<FilterCatalogue | null>(null);
  const [specs, setSpecs] = useState<FilterSpecs>(() => loadFilterSpecs(window.localStorage));

  useEffect(() => {
    void api.GET("/api/filters").then(({ data }) => {
      if (data) setCatalogue(data);
    });
  }, []);

  function setSpec(layer: FilterLayer, spec: FilterSpec) {
    setSpecs((current) => {
      const next = { ...current, [layer]: spec };
      saveFilterSpecs(window.localStorage, next);
      return next;
    });
  }

  const layerFilters = useMemo(
    () => styleLayerFilters(baseStyle, catalogue ?? {}, specs),
    [catalogue, specs],
  );

  return { catalogue, specs, setSpec, layerFilters };
}
