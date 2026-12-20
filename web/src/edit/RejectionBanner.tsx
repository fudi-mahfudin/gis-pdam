import { strings } from "../strings";
import { offersReload, type Rejection } from "./rejection";

interface Props {
  rejection: Rejection | null;
  onDismiss: () => void;
  onReload: () => void;
}

/**
 * The rejection banner, top-centre over the map (ui.md § Rejection banner): the rule code and
 * the plain message, until dismissed. After another editor's change it offers Reload.
 */
export function RejectionBanner({ rejection, onDismiss, onReload }: Props) {
  if (!rejection) return null;
  return (
    <div className="banner" role="alert" data-testid="rejection-banner">
      <strong className="rule">{rejection.rule}</strong> {rejection.message}
      {offersReload(rejection.rule) && (
        <button type="button" onClick={onReload}>
          {strings.edit.reload}
        </button>
      )}
      <button type="button" onClick={onDismiss}>
        {strings.edit.dismiss}
      </button>
    </div>
  );
}
