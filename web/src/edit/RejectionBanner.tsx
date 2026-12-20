import type { ReactNode } from "react";
import { strings } from "../strings";
import { offersReload, type Rejection } from "./rejection";

interface Props {
  rejection: Rejection | null;
  onDismiss: () => void;
  onReload: () => void;
  /** The rule's fix actions (e.g. Show Customers), if it has any. */
  children?: ReactNode;
}

/**
 * The rejection banner, top-centre over the map (ui.md § Rejection banner): the rule code and
 * the plain message, until dismissed. After another editor's change it offers Reload feature,
 * and a rejected save's input stays visible in it so it can be copied.
 */
export function RejectionBanner({ rejection, onDismiss, onReload, children }: Props) {
  if (!rejection) return null;
  return (
    <div className="banner" role="alert" data-testid="rejection-banner">
      <strong className="rule">{rejection.rule}</strong> {rejection.message}
      {rejection.unsaved && (
        <p className="unsaved" data-testid="unsaved-input">
          {strings.edit.unsaved} <span className="copyable">{rejection.unsaved}</span>
        </p>
      )}
      {offersReload(rejection.rule) && !rejection.reloaded && (
        <button type="button" onClick={onReload}>
          {strings.edit.reload}
        </button>
      )}
      {children}
      <button type="button" onClick={onDismiss}>
        {strings.edit.dismiss}
      </button>
    </div>
  );
}
