import { useState } from "react";
import { api, type Session } from "./api/client";
import type { FilterSpecs } from "./map/filters";
import type { Report } from "./reports/report";
import { ReportsDialog, type ZoneOption } from "./reports/ReportsDialog";
import { SearchBox } from "./search/SearchBox";
import { strings } from "./strings";
import { ValidateButton } from "./validation/ValidateButton";

interface Props {
  session: Session;
  onSignedOut: () => void;
  /** The active filter specs, which reports apply. */
  specs: FilterSpecs;
  zones: readonly ZoneOption[];
  onReport: (report: Report) => void;
  /** The search box's callbacks. */
  search: Parameters<typeof SearchBox>[0];
  /** Where a Validation row zooms, and how its tab opens. */
  validation: Omit<Parameters<typeof ValidateButton>[0], "role">;
}

/** The header: logo, search box, Validate (Editors, Admins), Reports (all roles), the user and role, sign out (docs/spec/ui.md § Layout). */
export function Header(props: Props) {
  const { session, onSignedOut, specs, zones, onReport, search, validation } = props;
  const [reporting, setReporting] = useState(false);

  async function signOut() {
    await api.POST("/api/auth/logout");
    onSignedOut();
  }

  return (
    <header className="header">
      <span className="logo">{strings.appName}</span>
      <SearchBox {...search} />
      <ValidateButton role={session.role} {...validation} />
      <span className="spacer" />
      <button
        type="button"
        onClick={() => {
          setReporting(true);
        }}
      >
        {strings.reports.button}
      </button>
      <span className="user" data-testid="current-user">
        {session.username} · {strings.roles[session.role]}
      </span>
      <button type="button" onClick={() => void signOut()}>
        {strings.header.logout}
      </button>
      {reporting && (
        <ReportsDialog
          specs={specs}
          zones={zones}
          onResult={(report) => {
            setReporting(false);
            onReport(report);
          }}
          onClose={() => {
            setReporting(false);
          }}
        />
      )}
    </header>
  );
}
