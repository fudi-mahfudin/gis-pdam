import { useState, type SyntheticEvent } from "react";
import { api, type Session } from "./api/client";
import { strings } from "./strings";

function field(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
}

interface Props {
  onSignedIn: (session: Session) => void;
}

export function LoginPage({ onSignedIn }: Props) {
  const [failure, setFailure] = useState<string | null>(null);

  async function signIn(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await api.GET("/api/auth/csrf");
    const { data, response } = await api.POST("/api/auth/login", {
      body: { username: field(form, "username"), password: field(form, "password") },
    });
    if (data) onSignedIn(data);
    else setFailure(response.status === 429 ? strings.login.locked : strings.login.failed);
  }

  return (
    <main className="login">
      <form onSubmit={(event) => void signIn(event)} aria-label={strings.login.title}>
        <h1>{strings.appName}</h1>
        <label>
          {strings.login.username}
          <input name="username" autoComplete="username" required />
        </label>
        <label>
          {strings.login.password}
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {failure && <p role="alert">{failure}</p>}
        <button type="submit">{strings.login.submit}</button>
      </form>
    </main>
  );
}
