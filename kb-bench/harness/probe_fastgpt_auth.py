#!/usr/bin/env python3
"""Work out how FastGPT expects credentials, then mint an API key.

Kept as a probe rather than folded into the adapter because the answer is a
finding in its own right: how much work it takes to get a machine-usable
credential is part of what the benchmark reports about each platform.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request

BASE = "http://localhost:3000"


def call(method: str, path: str, payload=None, headers=None):
    data = json.dumps(payload).encode() if payload is not None else None
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(BASE + path, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode() or "{}")
            return resp.status, body, resp.headers.get_all("Set-Cookie") or []
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            return exc.code, json.loads(raw), []
        except json.JSONDecodeError:
            return exc.code, {"raw": raw[:300]}, []


def prelogin_code(username: str) -> str:
    _, body, _ = call("GET", f"/api/support/user/account/preLogin?username={username}")
    return ((body or {}).get("data") or {}).get("code", "")


def try_login(username: str, password: str, label: str):
    code = prelogin_code(username)
    status, body, cookies = call(
        "POST", "/api/support/user/account/loginByPassword",
        {"username": username, "password": password, "code": code},
    )
    ok = isinstance(body, dict) and body.get("code") == 200
    marker = "OK " if ok else "no "
    reason = body.get("statusText") or body.get("message") or status
    print(f"  {marker} {label:<16} {reason}")
    return (body.get("data") or {}) if ok else None, cookies


def main() -> int:
    candidates = [
        ("plain", "1234"),
        ("sha256", hashlib.sha256(b"1234").hexdigest()),
        ("md5", hashlib.md5(b"1234").hexdigest()),
    ]

    print("=== login attempts ===")
    session, cookies = None, []
    for label, password in candidates:
        session, cookies = try_login("root", password, label)
        if session:
            print(f"      data keys: {list(session.keys())}")
            break

    if not session:
        print("\nNo password form accepted. Cannot mint a key over HTTP.")
        return 1

    token = session.get("token", "")
    cookie_header = "; ".join(c.split(";")[0] for c in cookies)
    auth = {}
    if token:
        auth["Authorization"] = f"Bearer {token}"
    if cookie_header:
        auth["Cookie"] = cookie_header
    print(f"\n=== session established (cookie={bool(cookie_header)}, "
          f"token={bool(token)}) ===")

    print("=== locating the API-key route ===")
    for path in ("/api/support/openapi/list?appId=",
                 "/api/support/openapi/list",
                 "/api/core/app/list"):
        status, body, _ = call("GET", path, headers=auth)
        code = body.get("code") if isinstance(body, dict) else status
        print(f"  {path:<44} -> {code}")

    print("=== creating an API key ===")
    for path in ("/api/support/openapi/create", "/api/support/openapi/postKey"):
        status, body, _ = call("POST", path,
                               {"name": "kbbench", "limit": {"maxUsagePoints": -1}},
                               headers=auth)
        code = body.get("code") if isinstance(body, dict) else status
        print(f"  {path:<44} -> {code}")
        if isinstance(body, dict) and body.get("code") == 200:
            print(f"      KEY: {body.get('data')}")
            return 0

    print("\nSession works but no key route matched; inspect routes above.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
