import type { TraceResult } from "../api/client";
import { ids, NO_HIGHLIGHT, type AnalysisHighlight } from "./highlight";
import type { PipeRow } from "./isolation";

/** Upstream (where it gets its water) or Downstream (what loses supply if it is cut). */
export type Direction = TraceResult["direction"];

/** The Pipes tab of a trace: every Pipe, with the direction as its effect. */
export function traceRows(result: TraceResult): PipeRow[] {
  return result.pipes.map((pipe) => ({ pipe, effect: result.direction }));
}

/** What a trace draws on the map: its Pipes and Nodes, green. */
export function traceHighlight(result: TraceResult): AnalysisHighlight {
  return { ...NO_HIGHLIGHT, tracePipes: ids(result.pipes), traceNodes: ids(result.nodes) };
}
