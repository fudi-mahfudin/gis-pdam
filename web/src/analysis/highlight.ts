/**
 * The feature ids each analysis highlight draws on the map (docs/spec/ui.md § Valve Isolation
 * and trace). One result is shown at a time, so an isolation leaves the trace lists empty and
 * the other way round.
 */
export interface AnalysisHighlight {
  isolatedPipes: number[];
  unsuppliedPipes: number[];
  valves: number[];
  failedValves: number[];
  customers: number[];
  tracePipes: number[];
  traceNodes: number[];
}

export const NO_HIGHLIGHT: AnalysisHighlight = {
  isolatedPipes: [],
  unsuppliedPipes: [],
  valves: [],
  failedValves: [],
  customers: [],
  tracePipes: [],
  traceNodes: [],
};

export const ids = (features: readonly { id: number }[]) => features.map(({ id }) => id);
