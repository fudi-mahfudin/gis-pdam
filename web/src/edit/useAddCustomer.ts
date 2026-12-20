import { useCallback, useRef, useState } from "react";
import { nearestPipe } from "./customerApi";

type LngLat = [number, number];

/** The Customer being added: its meter, its Pipe (pre-filled with the nearest eligible one, or
 * picked on the map), and whether the next click picks the Pipe. */
export interface CustomerDraft {
  point: LngLat;
  pipe: { id: number; asset_code: string } | null;
  picking: boolean;
}

/**
 * Add Customer's state (ui.md § Edit Mode): a click sets the meter and pre-fills the Pipe with
 * the nearest eligible one (`db/` picks it); after **Pick on map** the next click on a Pipe sets
 * the Pipe instead.
 */
export function useAddCustomer() {
  const [draft, setDraftState] = useState<CustomerDraft | null>(null);
  const latest = useRef<CustomerDraft | null>(null);
  const setDraft = useCallback((next: CustomerDraft | null) => {
    latest.current = next;
    setDraftState(next);
  }, []);

  function onClick(point: LngLat, pipe: CustomerDraft["pipe"]): void {
    const current = latest.current;
    if (current?.picking) {
      if (pipe) setDraft({ ...current, pipe, picking: false });
      return;
    }
    const placed = { point, pipe: null, picking: false };
    setDraft(placed);
    void nearestPipe(point).then((nearest) => {
      // A later click wins over this answer.
      if (latest.current?.point !== point || !nearest) return;
      setDraft({
        ...latest.current,
        pipe: { id: nearest.pipe_id, asset_code: nearest.asset_code },
      });
    });
  }

  const clear = useCallback(() => {
    setDraft(null);
  }, [setDraft]);

  return {
    draft,
    onClick,
    pick: () => {
      if (latest.current) setDraft({ ...latest.current, picking: true });
    },
    clear,
  };
}
