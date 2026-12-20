import type { SearchResult } from "../api/client";
import { strings } from "../strings";

interface Props {
  results: readonly SearchResult[];
  onRowClick: (result: SearchResult) => void;
}

/** The *Search results (n)* dock table; clicking a row zooms to and selects its feature. */
export function SearchResultsTable({ results, onRowClick }: Props) {
  return (
    <table className="search-results">
      <thead>
        <tr>
          {strings.search.columns.map((column) => (
            <th key={column} scope="col">
              {column}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {results.map((result) => (
          <tr
            key={`${result.layer}/${String(result.id)}`}
            onClick={() => {
              onRowClick(result);
            }}
          >
            <td>{strings.search.types[result.layer]}</td>
            <td>{result.code}</td>
            <td>{result.label ?? ""}</td>
            <td>{strings.search.keys[result.matched] ?? result.matched}</td>
            <td>{result.matched_value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
