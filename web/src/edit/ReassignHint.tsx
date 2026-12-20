import { strings } from "../strings";
import type { ReassignHint as Hint } from "./editSession";

interface Props {
  hint: Hint | null;
  onReassign: () => void;
  onDismiss: () => void;
}

/** After a Customer moved, "Nearest Pipe is now PIP-…, [Reassign]" (ui.md § Move): the moved
 * Customer kept its Pipe, and Reassign puts it on the nearer one. */
export function ReassignHint({ hint, onReassign, onDismiss }: Props) {
  if (!hint) return null;
  return (
    <div className="banner hint-banner" role="status" data-testid="reassign-hint">
      {strings.customers.nearestPipeIs(hint.pipe.asset_code)}{" "}
      <button type="button" onClick={onReassign}>
        {strings.customers.reassign}
      </button>
      <button type="button" onClick={onDismiss}>
        {strings.edit.dismiss}
      </button>
    </div>
  );
}
