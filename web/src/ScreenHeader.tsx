import { api, type Session } from "./api/client";
import type { Tool } from "./edit/drawing";
import { EditModeToggle } from "./edit/EditModeToggle";
import { EditTools } from "./edit/EditTools";
import { strings } from "./strings";

interface Props {
  session: Session;
  onSignedOut: () => void;
  edit: {
    allowed: boolean;
    on: boolean;
    toggle: () => void;
    tool: Tool | null;
    setTool: (tool: Tool | null) => void;
  };
}

/** The header (ui.md § Layout): logo, edit tools in Edit Mode, the Edit Mode toggle, the user. */
export function ScreenHeader({ session, onSignedOut, edit }: Props) {
  async function signOut() {
    await api.POST("/api/auth/logout");
    onSignedOut();
  }

  return (
    <header className="header">
      <span className="logo">{strings.appName}</span>
      {edit.on && <EditTools tool={edit.tool} onChange={edit.setTool} />}
      <span className="spacer" />
      {edit.allowed && <EditModeToggle on={edit.on} onToggle={edit.toggle} />}
      <span className="user" data-testid="current-user">
        {session.username} · {strings.roles[session.role]}
      </span>
      <button type="button" onClick={() => void signOut()}>
        {strings.header.logout}
      </button>
    </header>
  );
}
