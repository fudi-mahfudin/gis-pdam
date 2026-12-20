import { api, type Session } from "./api/client";
import { SearchBox } from "./search/SearchBox";
import { strings } from "./strings";

type SearchProps = Parameters<typeof SearchBox>[0];

interface Props extends SearchProps {
  session: Session;
  onSignedOut: () => void;
}

/** The header (ui.md § Layout): logo, search box, the user and role, and sign-out. */
export function Header({ session, onSignedOut, ...search }: Props) {
  async function signOut() {
    await api.POST("/api/auth/logout");
    onSignedOut();
  }

  return (
    <header className="header">
      <span className="logo">{strings.appName}</span>
      <SearchBox {...search} />
      <span className="spacer" />
      <span className="user" data-testid="current-user">
        {session.username} · {strings.roles[session.role]}
      </span>
      <button type="button" onClick={() => void signOut()}>
        {strings.header.logout}
      </button>
    </header>
  );
}
