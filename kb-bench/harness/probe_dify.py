#!/usr/bin/env python3
"""Map out how Dify is driven from a cold start.

Answers the three questions that decide whether a platform can be benchmarked
without a browser: can the first admin account be created over HTTP, can a
machine credential be minted, and how are model providers registered.
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402

BASE = "http://localhost"
from kbbench.testaccount import EMAIL, PASSWORD  # noqa: E402
NAME = "kbbench"


def show(label: str, body: object, limit: int = 220) -> None:
    text = repr(body)
    print(f"  {label}: {text[:limit]}")


def main() -> int:
    client = JsonClient(BASE, timeout_s=60.0)

    print("=== setup state ===")
    try:
        state = client.get("/console/api/setup")
        show("GET /console/api/setup", state)
    except HttpError as exc:
        show("GET /console/api/setup", f"{exc.status} {exc.body[:150]}")
        state = None

    needs_setup = not (isinstance(state, dict) and state.get("step") == "finished")
    if needs_setup:
        print("=== creating first admin ===")
        try:
            body = client.post("/console/api/setup",
                               {"email": EMAIL, "name": NAME, "password": PASSWORD})
            show("POST /console/api/setup", body)
        except HttpError as exc:
            show("POST /console/api/setup", f"{exc.status} {exc.body[:200]}")

    print("=== login ===")
    token = ""
    # Only the login route base64-decodes the password; setup takes it plain.
    # The two adjacent endpoints disagree, and neither says so in the docs.
    encoded = base64.b64encode(PASSWORD.encode()).decode()
    try:
        body = client.post("/console/api/login",
                           {"email": EMAIL, "password": encoded,
                            "language": "en-US", "remember_me": True})
        data = (body or {}).get("data") or {}
        token = data.get("access_token", "") if isinstance(data, dict) else ""
        show("POST /console/api/login", {"result": (body or {}).get("result"),
                                         "has_token": bool(token)})
    except HttpError as exc:
        show("POST /console/api/login", f"{exc.status} {exc.body[:200]}")
        return 1

    # The login body carries only a result flag. The session arrives as three
    # cookies, and every console call must echo the CSRF cookie back in a
    # header, so a plain cookie jar is not enough on its own.
    jar = {c.name: c.value for c in client.jar}
    print(f"  session cookies: {sorted(jar)}")
    console = client.with_headers(**{"X-CSRF-Token": jar.get("csrf_token", "")})

    print("=== model providers ===")
    for path in ("/console/api/workspaces/current/model-providers",
                 "/console/api/workspaces/current/models/model-types/text-embedding"):
        try:
            body = console.get(path)
            data = (body or {}).get("data")
            if isinstance(data, list):
                names = [d.get("provider") for d in data][:12]
                print(f"  {path} -> {len(data)} entries: {names}")
            else:
                show(path, body)
        except HttpError as exc:
            print(f"  {path} -> {exc.status} {exc.body[:120]}")

    print("=== installed plugins ===")
    for path in ("/console/api/workspaces/current/plugin/list",
                 "/console/api/plugin/list"):
        try:
            body = console.get(path)
            data = ((body or {}).get("data") or {})
            plugins = data.get("plugins") if isinstance(data, dict) else data
            if isinstance(plugins, list):
                print(f"  {path} -> {len(plugins)} plugins: "
                      f"{[p.get('name') for p in plugins][:10]}")
            else:
                show(path, body)
        except HttpError as exc:
            print(f"  {path} -> {exc.status} {exc.body[:120]}")

    print("=== dataset api keys ===")
    try:
        body = console.get("/console/api/datasets/api-keys")
        show("GET  /console/api/datasets/api-keys", body)
    except HttpError as exc:
        print(f"  GET  -> {exc.status} {exc.body[:150]}")
    try:
        body = console.post("/console/api/datasets/api-keys", {})
        data = (body or {}).get("token") or (body or {}).get("data")
        print(f"  POST /console/api/datasets/api-keys -> key={str(data)[:24]}…")
    except HttpError as exc:
        print(f"  POST -> {exc.status} {exc.body[:150]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
