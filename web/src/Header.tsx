import { useState } from "react";
import { api, type Session } from "./api/client";
import type { Tool } from "./edit/drawing";
import { EditModeToggle } from "./edit/EditModeToggle";
import { EditTools } from "./edit/EditTools";
import { ExportControl } from "./export/ExportDialog";
import type { FilterSpecs } from "./map/filters";
import type { Report, ReportRequest } from "./reports/report";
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
  /** The map's current extent [west, south, east, north] for the header Export. */
  extent: () => number[] | null;
  onReport: (report: Report, request: ReportRequest) => void;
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
  /** Where a Validation row zooms, and how its tab opens. */
  validation: Omit<Parameters<typeof ValidateButton>[0], "role">;
}

/**
 * The header: logo, search box, edit tools and Validate (Edit Mode), Reports, Export, Edit Mode,
 * the user (docs/spec/ui.md § Layout).
 */
export function Header(props: Props) {
  const { session, onSignedOut, specs, zones, onReport, edit, search, validation } = props;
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
      {edit.on && <ValidateButton role={session.role} {...validation} />}
      <span className="spacer" />
      <button
        type="button"
        onClick={() => {
          setReporting(true);
        }}
      >
        {strings.reports.button}
      </button>
      <ExportControl specs={specs} extent={props.extent} />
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
          onResult={(report, request) => {
            setReporting(false);
            onReport(report, request);
          }}
          onClose={() => {
            setReporting(false);
          }}
        />
      )}
    </header>
  );
}
