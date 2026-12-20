import { useState } from "react";
import { api, type Session } from "./api/client";
import type { Tool } from "./edit/drawing";
import { EditModeToggle } from "./edit/EditModeToggle";
import { EditTools } from "./edit/EditTools";
import type { FilterSpecs } from "./map/filters";
import type { Report } from "./reports/report";
import { ReportsDialog, type ZoneOption } from "./reports/ReportsDialog";
import { SearchBox } from "./search/SearchBox";
import { strings } from "./strings";

interface Props {
  session: Session;
  onSignedOut: () => void;
  /** The active filter specs, which reports apply. */
  specs: FilterSpecs;
  zones: readonly ZoneOption[];
  onReport: (report: Report) => void;
  /** Edit Mode: the toggle (Editors and Admins) and, while on, the edit tools. */
  edit: {
    allowed: boolean;
    on: boolean;
    toggle: () => void;
    tool: Tool | null;
    setTool: (tool: Tool | null) => void;
  };
  /** The search box's callbacks. */
  search: Parameters<typeof SearchBox>[0];
}

/** The header: logo, search box, edit tools (Edit Mode), Reports, Edit Mode, the user (docs/spec/ui.md § Layout). */
export function Header({ session, onSignedOut, specs, zones, onReport, edit, search }: Props) {
  const [reporting, setReporting] = useState(false);

  async function signOut() {
    await api.POST("/api/auth/logout");
    onSignedOut();
  }

  return (
    <header className="header">
      <span className="logo">{strings.appName}</span>
      <SearchBox {...search} />
      {edit.on && <EditTools tool={edit.tool} onChange={edit.setTool} />}
      <span className="spacer" />
      <button
        type="button"
        onClick={() => {
          setReporting(true);
        }}
      >
        {strings.reports.button}
      </button>
      {edit.allowed && <EditModeToggle on={edit.on} onToggle={edit.toggle} />}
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
