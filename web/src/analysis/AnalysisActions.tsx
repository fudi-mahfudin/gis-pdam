import type { Selection } from "../map/selection";
import { strings } from "../strings";

interface Props {
  selection: Selection;
  running: boolean;
  failed: boolean;
  onIsolate: (pipeId: number) => void;
}

/** The analysis actions of the selected feature in the Feature section: Isolate on a Pipe. */
export function AnalysisActions({ selection, running, failed, onIsolate }: Props) {
  if (selection.layer !== "pipes") return null;
  return (
    <div className="feature-actions">
      <button
        type="button"
        disabled={running}
        onClick={() => {
          onIsolate(selection.id);
        }}
      >
        {running ? strings.isolation.running : strings.isolation.isolate}
      </button>
      {failed && <p role="alert">{strings.isolation.failed}</p>}
    </div>
  );
}
