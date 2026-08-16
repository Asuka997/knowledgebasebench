"""A small JSON/multipart HTTP client built on the standard library.

Adapters talk to six different products, several of which return HTTP 200 with
an error payload inside the body. Errors are therefore surfaced from both the
status code and the body, so a failed call can never be mistaken for a success
with empty data.
"""

from __future__ import annotations

import http.cookiejar
import json
import mimetypes
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any


class HttpError(RuntimeError):
    def __init__(self, method: str, url: str, status: int | None, body: str) -> None:
        detail = body if len(body) <= 800 else body[:800] + " …(truncated)"
        super().__init__(f"{method} {url} -> {status}: {detail}")
        self.method = method
        self.url = url
        self.status = status
        self.body = body


class JsonClient:
    """HTTP client scoped to one service base URL."""

    #: Some services reject urllib's default agent outright, so identify the
    #: harness by name rather than debugging a 403 in each adapter.
    DEFAULT_USER_AGENT = "kb-bench/0.1 (+https://github.com/Asuka997/knowledgebasebench)"

    def __init__(self, base_url: str, headers: dict[str, str] | None = None,
                 timeout_s: float = 120.0, retries: int = 2,
                 jar: http.cookiejar.CookieJar | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"User-Agent": self.DEFAULT_USER_AGENT, **(headers or {})}
        self.timeout_s = timeout_s
        self.retries = retries
        # Several platforms authenticate the browser-facing routes with a
        # session cookie and the API routes with a bearer token, and expect both
        # on the call that mints a key. Carrying a jar keeps that working
        # without every adapter re-implementing cookie handling.
        self.jar = jar if jar is not None else http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar)
        )

    def with_headers(self, **extra: str) -> "JsonClient":
        """Return a client with extra headers that shares this one's session."""
        merged = {**self.headers, **extra}
        return JsonClient(self.base_url, merged, self.timeout_s, self.retries,
                          jar=self.jar)

    # ---------- requests ----------

    def request(self, method: str, path: str, *, payload: Any = None,
                timeout_s: float | None = None) -> Any:
        url = self._url(path)
        body = None
        headers = dict(self.headers)
        if payload is not None:
            body = json.dumps(payload).encode()
            headers.setdefault("Content-Type", "application/json")
        return self._send(method, url, body, headers, timeout_s)

    def get(self, path: str, **kw: Any) -> Any:
        return self.request("GET", path, **kw)

    def post(self, path: str, payload: Any = None, **kw: Any) -> Any:
        return self.request("POST", path, payload=payload, **kw)

    def upload(self, path: str, file_path: Path, *, field: str = "file",
               fields: dict[str, str] | None = None,
               timeout_s: float | None = None) -> Any:
        """POST a file as multipart/form-data alongside plain text fields."""
        boundary = f"----kbbench{uuid.uuid4().hex}"
        parts: list[bytes] = []

        for key, value in (fields or {}).items():
            parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'
                f"{value}\r\n".encode()
            )

        ctype = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{field}"; '
            f'filename="{file_path.name}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n".encode()
        )
        parts.append(file_path.read_bytes())
        parts.append(f"\r\n--{boundary}--\r\n".encode())

        headers = dict(self.headers)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        return self._send("POST", self._url(path), b"".join(parts), headers,
                          timeout_s or max(self.timeout_s, 600.0))

    # ---------- internals ----------

    def _url(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        return f"{self.base_url}/{path.lstrip('/')}"

    def _send(self, method: str, url: str, body: bytes | None,
              headers: dict[str, str], timeout_s: float | None) -> Any:
        timeout = timeout_s or self.timeout_s
        last: Exception | None = None

        for attempt in range(self.retries + 1):
            req = urllib.request.Request(url, data=body, headers=headers,
                                         method=method)
            try:
                with self._opener.open(req, timeout=timeout) as resp:
                    raw = resp.read().decode("utf-8", "replace")
                    return self._decode(method, url, resp.status, raw)
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", "replace")
                # 4xx is a definitive answer; retrying only hides the message.
                if 400 <= exc.code < 500:
                    raise HttpError(method, url, exc.code, raw) from exc
                last = HttpError(method, url, exc.code, raw)
            except Exception as exc:
                last = HttpError(method, url, None, f"{type(exc).__name__}: {exc}")

            if attempt < self.retries:
                time.sleep(1.5 * (attempt + 1))

        raise last if last else HttpError(method, url, None, "no attempt made")

    @staticmethod
    def _decode(method: str, url: str, status: int, raw: str) -> Any:
        if not raw.strip():
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return raw

        # Several products answer 200 with a failure envelope. Treat those as
        # errors so a caller never reads `data: null` as an empty success.
        if isinstance(data, dict):
            code = data.get("code")
            if isinstance(code, int) and code >= 400:
                raise HttpError(method, url, code, raw)
            if data.get("success") is False:
                raise HttpError(method, url, status, raw)
        return data
