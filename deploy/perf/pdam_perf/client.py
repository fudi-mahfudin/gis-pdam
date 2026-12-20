"""One signed-in browser-like client of the stack: a cookie session over kept-alive HTTPS."""

import gzip
import http.client
import json
import ssl
import threading
import time
from http.cookies import SimpleCookie
from urllib.parse import urlsplit


class Client:
    """A user's session. Like a browser, each thread reuses its own connection (keep-alive).

    `tls internal` certificates are not checked: this is a LAN test stack.
    """

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        url = urlsplit(self.base_url)
        self.host, self.port = url.hostname or "localhost", url.port or 443
        self.context = ssl.create_default_context()
        self.context.check_hostname = False
        self.context.verify_mode = ssl.CERT_NONE
        self.cookies: dict[str, str] = {}
        self.local = threading.local()

    def _connection(self) -> http.client.HTTPSConnection:
        connection: http.client.HTTPSConnection | None = getattr(self.local, "connection", None)
        if connection is None:
            connection = http.client.HTTPSConnection(
                self.host, self.port, context=self.context, timeout=60
            )
            self.local.connection = connection
        return connection

    def _request(self, path: str, body: bytes | None = None, method: str | None = None) -> bytes:
        headers = {
            "Accept-Encoding": "gzip",
            "Origin": self.base_url,
            "Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items()),
        }
        method = method or ("POST" if body is not None else "GET")
        if body is not None:
            headers |= {"Content-Type": "application/json"}
        if method != "GET":
            headers |= {"X-CSRFToken": self.cookies.get("csrftoken", "")}
        connection = self._connection()
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        data = response.read()
        for header in response.headers.get_all("Set-Cookie") or []:
            self.cookies |= {k: m.value for k, m in SimpleCookie(header).items()}
        if response.status >= 400:
            raise RuntimeError(f"{path}: HTTP {response.status}")
        return gzip.decompress(data) if response.getheader("Content-Encoding") == "gzip" else data

    def get(self, path: str) -> bytes:
        return self._request(path)

    def get_json(self, path: str) -> object:
        result: object = json.loads(self._request(path))
        return result

    def post_json(self, path: str, body: object) -> object:
        """POST `body` as JSON and return the decoded JSON response (an error status raises)."""
        result: object = json.loads(self._request(path, json.dumps(body).encode()))
        return result

    def send_json(self, method: str, path: str, body: object | None = None) -> object:
        """PATCH or DELETE `path` (`body` as JSON, if any); the decoded JSON response."""
        data = json.dumps(body).encode() if body is not None else None
        result: object = json.loads(self._request(path, data, method))
        return result

    def timed_get(self, path: str) -> float:
        """Seconds until the whole response of GET `path` has arrived."""
        started = time.perf_counter()
        self._request(path)
        return time.perf_counter() - started

    def timed_post(self, path: str, body: object) -> float:
        """Seconds until the whole response of POST `path` (a JSON body) has arrived."""
        started = time.perf_counter()
        self._request(path, json.dumps(body).encode())
        return time.perf_counter() - started

    def sign_in(self, username: str, password: str) -> None:
        self.get("/api/auth/csrf")
        credentials = {"username": username, "password": password}
        self._request("/api/auth/login", json.dumps(credentials).encode())
