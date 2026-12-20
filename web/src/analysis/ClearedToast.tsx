import { useEffect } from "react";
import { strings } from "../strings";

const SHOWN_FOR_MS = 8000;

/** "Analysis cleared because the network changed", top-centre over the map for a few seconds. */
export function ClearedToast({ onDismiss }: { onDismiss: () => void }) {
  useEffect(() => {
    const timer = setTimeout(onDismiss, SHOWN_FOR_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [onDismiss]);
  return (
    <div className="toast" role="status">
      {strings.isolation.cleared}
      <button type="button" aria-label={strings.isolation.dismiss} onClick={onDismiss}>
        ×
      </button>
    </div>
  );
}
