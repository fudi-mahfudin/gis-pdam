import type { Role } from "../api/client";
import type { DockTab } from "../dock/ResultsDock";
import { strings } from "../strings";
import { useValidation, type GoTo } from "./useValidation";

interface Props {
  role: Role;
  goTo: GoTo;
  openTab: (tab: DockTab) => void;
}

/** The header's Validate button, for Editors and Admins only (ui.md § Validation). */
export function ValidateButton({ role, goTo, openTab }: Props) {
  const validation = useValidation(role, goTo, openTab);
  if (!validation) return null;
  const { running, failed, run } = validation;
  return (
    <>
      <button type="button" disabled={running} onClick={run}>
        {running ? strings.validation.running : strings.validation.button}
      </button>
      {failed && (
        <span role="alert" className="hint">
          {strings.validation.failed}
        </span>
      )}
    </>
  );
}
