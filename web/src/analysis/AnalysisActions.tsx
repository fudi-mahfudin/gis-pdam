import type { TracedFeature } from "../api/client";
import type { Selection } from "../map/selection";
import { strings } from "../strings";
import type { Direction } from "./trace";

interface Props {
  selection: Selection;
  running: boolean;
  failed: boolean;
  onIsolate: (pipeId: number) => void;
  tracing: boolean;
  traceFailed: boolean;
  onTrace: (feature: TracedFeature, direction: Direction) => void;
}

const DIRECTIONS: readonly Direction[] = ["upstream", "downstream"];

/**
 * The analysis actions of the selected feature in the Feature section: Isolate on a Pipe, and
 * ↑ Upstream / ↓ Downstream on a Pipe or a Node.
 */
export function AnalysisActions(props: Props) {
  const { selection, running, failed, onIsolate, tracing, traceFailed, onTrace } = props;
  const { layer, id } = selection;
  if (layer !== "pipes" && layer !== "nodes") return null;
  return (
    <div className="feature-actions">
      {layer === "pipes" && (
        <button
          type="button"
          disabled={running}
          onClick={() => {
            onIsolate(id);
          }}
        >
          {running ? strings.isolation.running : strings.isolation.isolate}
        </button>
      )}
      {DIRECTIONS.map((direction) => (
        <button
          key={direction}
          type="button"
          disabled={tracing}
          onClick={() => {
            onTrace({ layer, id }, direction);
          }}
        >
          {strings.trace[direction]}
        </button>
      ))}
      {tracing && <span>{strings.trace.running}</span>}
      {failed && <p role="alert">{strings.isolation.failed}</p>}
      {traceFailed && <p role="alert">{strings.trace.failed}</p>}
    </div>
  );
}
