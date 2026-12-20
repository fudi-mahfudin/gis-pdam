import type { FilterSpecification, LayerSpecification } from "maplibre-gl";
import type { AnalysisHighlight } from "../analysis/highlight";

// docs/spec/ui.md § Valve Isolation and trace: isolated Pipes red, Pipes that additionally
// lose supply orange, Valves to close as large yellow rings, failed Valves as black rings, and
// a halo on affected Customers; a trace (its path or affected set) green.
const RED = "#d50000";
const ORANGE = "#ff8f00";
const YELLOW = "#ffd600";
const BLACK = "#000000";
const GREEN = "#00c853";

const pipeLine = (id: string, colour: string): LayerSpecification => ({
  id,
  type: "line",
  source: "pipes",
  "source-layer": "pipes",
  layout: { "line-cap": "round" },
  paint: { "line-color": colour, "line-width": 6, "line-opacity": 0.85 },
});

const ring = (id: string, source: string, colour: string, radius: number): LayerSpecification => ({
  id,
  type: "circle",
  source,
  "source-layer": source,
  paint: {
    "circle-radius": radius,
    "circle-color": "rgba(0, 0, 0, 0)",
    "circle-stroke-color": colour,
    "circle-stroke-width": 4,
  },
});

/** The style layers that draw an analysis result, bottom to top; empty until a result. */
export function analysisLayers(): LayerSpecification[] {
  return [
    pipeLine("analysis-unsupplied-pipes", ORANGE),
    pipeLine("analysis-isolated-pipes", RED),
    {
      id: "analysis-customers",
      type: "circle",
      source: "customers",
      "source-layer": "customers",
      paint: { "circle-radius": 9, "circle-color": RED, "circle-opacity": 0.3, "circle-blur": 0.4 },
    },
    pipeLine("analysis-trace-pipes", GREEN),
    {
      id: "analysis-trace-nodes",
      type: "circle",
      source: "nodes",
      "source-layer": "nodes",
      paint: { "circle-radius": 5, "circle-color": GREEN },
    },
    ring("analysis-valves", "nodes", YELLOW, 12),
    ring("analysis-failed-valves", "nodes", BLACK, 12),
  ];
}

const only = (ids: readonly number[]): FilterSpecification => ["in", ["id"], ["literal", ids]];

/** The filter of each analysis layer for `highlight` (nothing drawn when it is null). */
export function analysisFilters(
  highlight: AnalysisHighlight | null,
): Record<string, FilterSpecification> {
  return {
    "analysis-unsupplied-pipes": only(highlight?.unsuppliedPipes ?? []),
    "analysis-isolated-pipes": only(highlight?.isolatedPipes ?? []),
    "analysis-customers": only(highlight?.customers ?? []),
    "analysis-valves": only(highlight?.valves ?? []),
    "analysis-failed-valves": only(highlight?.failedValves ?? []),
    "analysis-trace-pipes": only(highlight?.tracePipes ?? []),
    "analysis-trace-nodes": only(highlight?.traceNodes ?? []),
  };
}
