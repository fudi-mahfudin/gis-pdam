import { useState, type ClipboardEvent, type KeyboardEvent } from "react";
import type { SearchResult } from "../api/client";
import { useLoaded } from "../feature/useLoaded";
import { strings } from "../strings";
import { parseLatLon, type LatLon } from "./coordinates";
import { DROPDOWN_ROWS, fetchSearch } from "./fetchSearch";
import { SearchDropdown } from "./SearchDropdown";
import { useDebounced } from "./useDebounced";

/** The dropdown asks from this many characters on (deploy/perf measures it the same way). */
export const MIN_CHARS = 3;
const DEBOUNCE_MS = 250;

interface Props {
  onPick: (result: SearchResult) => void;
  onEnter: (q: string) => void;
  onPosition: (position: LatLon) => void;
}

/** Enter searches (or goes to a typed position); a pasted position is gone to at once. */
function keyHandlers(
  text: string,
  setText: (text: string) => void,
  setOpen: (open: boolean) => void,
  { onEnter, onPosition }: Props,
) {
  return {
    onKeyDown: (event: KeyboardEvent<HTMLInputElement>) => {
      if (event.key === "Escape") setOpen(false);
      if (event.key !== "Enter" || text.trim() === "") return;
      setOpen(false);
      const position = parseLatLon(text);
      if (position) onPosition(position);
      else onEnter(text.trim());
    },
    onPaste: (event: ClipboardEvent<HTMLInputElement>) => {
      const pasted = event.clipboardData.getData("text");
      const position = parseLatLon(pasted);
      if (!position) return;
      event.preventDefault();
      setText(pasted.trim());
      setOpen(false);
      onPosition(position);
    },
  };
}

/**
 * The header search box (ui.md § Search): a debounced dropdown as you type, Enter for every
 * result, and a pasted decimal `lat, lon`, which is handled here without asking the api.
 */
export function SearchBox(props: Props) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const query = useDebounced(text.trim(), DEBOUNCE_MS);
  const wanted = open && query.length >= MIN_CHARS && parseLatLon(query) === null;
  const found = useLoaded(query, () => fetchSearch(query, DROPDOWN_ROWS), wanted);

  const { onKeyDown, onPaste } = keyHandlers(text, setText, setOpen, props);

  return (
    <div className="search">
      <input
        type="search"
        aria-label={strings.search.label}
        placeholder={strings.search.placeholder}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          setOpen(true);
        }}
        onFocus={() => {
          setOpen(true);
        }}
        onBlur={() => {
          setOpen(false);
        }}
        onKeyDown={onKeyDown}
        onPaste={onPaste}
      />
      {wanted && (
        <SearchDropdown
          found={found}
          onPick={(result) => {
            setText(result.code);
            setOpen(false);
            props.onPick(result);
          }}
        />
      )}
    </div>
  );
}
