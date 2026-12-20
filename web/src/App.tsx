import { useEffect, useState } from "react";
import { api, type Session } from "./api/client";
import { LoginPage } from "./LoginPage";
import { MapScreen } from "./MapScreen";

type SessionState =
  { status: "loading" } | { status: "anonymous" } | { status: "signed-in"; session: Session };

/** Shows the login page until there is a session, then the map screen. */
export function App() {
  const [state, setState] = useState<SessionState>({ status: "loading" });

  useEffect(() => {
    void api.GET("/api/auth/me").then(({ data }) => {
      setState(data ? { status: "signed-in", session: data } : { status: "anonymous" });
    });
  }, []);

  if (state.status === "loading") return null;
  if (state.status === "anonymous") {
    return (
      <LoginPage
        onSignedIn={(session) => {
          setState({ status: "signed-in", session });
        }}
      />
    );
  }
  return (
    <MapScreen
      session={state.session}
      onSignedOut={() => {
        setState({ status: "anonymous" });
      }}
    />
  );
}
