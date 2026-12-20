import { useState } from "react";
import type { HistoryEntry } from "../api/client";
import type { Selection } from "../map/selection";
import { strings } from "../strings";
import { fetchHistory } from "./fetchFeature";
import { historyDetails } from "./history";
import { useLoaded } from "./useLoaded";

function Entry({ entry }: { entry: HistoryEntry }) {
  return (
    <li className="history-entry">
      <div className="history-meta">
        {new Date(entry.at).toLocaleString()} · {entry.actor} · {entry.operation}
      </div>
      <ul>
        {historyDetails(entry).map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </li>
  );
}

/** The collapsible History subsection: the feature's Edit History, newest first, read-only. */
export function HistorySection({ selection }: { selection: Selection }) {
  const [open, setOpen] = useState(false);
  const history = useLoaded(
    `${selection.layer}/${String(selection.id)}`,
    () => fetchHistory(selection),
    open,
  );
  return (
    <details
      className="history"
      open={open}
      onToggle={(event) => {
        setOpen(event.currentTarget.open);
      }}
    >
      <summary>{strings.history.title}</summary>
      {history.state === "loading" && <p>{strings.feature.loading}</p>}
      {history.state === "failed" && <p>{strings.history.empty}</p>}
      {history.state === "done" && (
        <ol className="history-entries" aria-label={strings.history.title}>
          {history.value.map((entry, index) => (
            <Entry key={index} entry={entry} />
          ))}
        </ol>
      )}
    </details>
  );
}
