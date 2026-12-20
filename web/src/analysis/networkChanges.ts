type Listener = () => void;

const listeners = new Set<Listener>();

/**
 * Calls `listener` after every write this user makes to the network; returns the unsubscribe.
 * An analysis result listens so it is cleared when the network changes (docs/spec/ui.md
 * § Edit Mode). Other users' edits are not pushed, so they never clear it.
 */
export function onNetworkChanged(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Announces a successful write by this user; every write path calls it once per change set. */
export function networkChanged(): void {
  for (const listener of [...listeners]) listener();
}
