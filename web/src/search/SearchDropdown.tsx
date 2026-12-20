import type { SearchResult } from "../api/client";
import type { Loaded } from "../feature/useLoaded";
import { strings } from "../strings";
import { groupResults } from "./results";

interface Props {
  found: Loaded<SearchResult[]>;
  onPick: (result: SearchResult) => void;
}

/** The dropdown under the search box: up to 10 matches grouped by type (ui.md § Search). */
export function SearchDropdown({ found, onPick }: Props) {
  if (found.state === "loading") return null;
  if (found.state === "failed")
    return <div className="search-dropdown">{strings.search.failed}</div>;
  if (found.value.length === 0) {
    return <div className="search-dropdown">{strings.search.noMatches}</div>;
  }
  return (
    <div className="search-dropdown" role="listbox" aria-label={strings.search.label}>
      {groupResults(found.value).map((group) => (
        <div key={group.layer} role="group" aria-label={strings.search.types[group.layer]}>
          <div className="search-group">{strings.search.types[group.layer]}</div>
          {group.results.map((result) => (
            <div
              key={`${result.layer}/${String(result.id)}`}
              role="option"
              aria-selected={false}
              className="search-option"
              // mousedown, not click: picking must win over the input's blur closing the list.
              onMouseDown={(event) => {
                event.preventDefault();
                onPick(result);
              }}
            >
              <strong>{result.code}</strong> {result.label}
              {result.matched_value !== result.code && (
                <span className="search-matched"> · {result.matched_value}</span>
              )}
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
