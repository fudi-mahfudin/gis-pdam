import type { AnalysisPipe, AnalysisValve, IsolationResult } from "../api/client";

/** The counts the Summary & Valves tab shows (docs/spec/ui.md § Valve Isolation and trace). */
export interface IsolationCounts {
  valves: number;
  isolatedPipes: number;
  unsuppliedPipes: number;
  customers: number;
}

export function isolationCounts(result: IsolationResult): IsolationCounts {
  return {
    valves: result.valves.length,
    isolatedPipes: result.isolated_pipes.length,
    unsuppliedPipes: result.unsupplied_pipes.length,
    customers: result.customers.length,
  };
}

/** A Valve chip: a Valve to close, or one the user marked as failed to close. */
export interface ValveChip {
  valve: AnalysisValve;
  failed: boolean;
}

/**
 * Every Valve chip, in Asset Code order. A chip is ticked when its Valve is in `failed` (the
 * request), so a tick shows at once; failed Valves stay listed so they can be unticked.
 */
export function valveChips(result: IsolationResult, failed: readonly number[]): ValveChip[] {
  const valves = new Map([...result.valves, ...result.failed_valves].map((v) => [v.id, v]));
  return [...valves.values()]
    .map((valve) => ({ valve, failed: failed.includes(valve.id) }))
    .sort((a, b) => a.valve.asset_code.localeCompare(b.valve.asset_code));
}

/** The failed Valve ids after ticking (`failed`) or unticking Valve `id`, sorted. */
export function withFailed(failed: readonly number[], id: number, checked: boolean): number[] {
  const next = new Set(failed);
  if (checked) next.add(id);
  else next.delete(id);
  return [...next].sort((a, b) => a - b);
}

/** What happens to a Pipe in the result: isolated, or it loses supply. */
export type PipeEffect = "isolated" | "unsupplied";

export interface PipeRow {
  pipe: AnalysisPipe;
  effect: PipeEffect;
}

/** The Pipes tab: the isolated Pipes, then those that additionally lose supply. */
export function pipeRows(result: IsolationResult): PipeRow[] {
  return [
    ...result.isolated_pipes.map((pipe) => ({ pipe, effect: "isolated" as const })),
    ...result.unsupplied_pipes.map((pipe) => ({ pipe, effect: "unsupplied" as const })),
  ];
}

/** The feature ids each isolation highlight draws on the map. */
export interface IsolationHighlight {
  isolatedPipes: number[];
  unsuppliedPipes: number[];
  valves: number[];
  failedValves: number[];
  customers: number[];
}

export function isolationHighlight(result: IsolationResult): IsolationHighlight {
  const ids = (features: readonly { id: number }[]) => features.map(({ id }) => id);
  return {
    isolatedPipes: ids(result.isolated_pipes),
    unsuppliedPipes: ids(result.unsupplied_pipes),
    valves: ids(result.valves),
    failedValves: ids(result.failed_valves),
    customers: ids(result.customers),
  };
}
