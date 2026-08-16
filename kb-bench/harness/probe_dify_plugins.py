#!/usr/bin/env python3
"""Install Dify's model-provider plugins and wait for them to register.

Dify 1.x ships with no model providers at all; every one is a marketplace
plugin. That makes plugin installation a mandatory deployment step and a hard
dependency on reaching an external service, which is worth measuring rather
than glossing over.
"""

from __future__ import annotations

import base64
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402

BASE = "http://localhost"
MARKETPLACE = "https://marketplace.dify.ai"
from kbbench.testaccount import EMAIL, PASSWORD  # noqa: E402

WANTED = ("langgenius/ollama", "langgenius/deepseek")


def console_client() -> JsonClient:
    client = JsonClient(BASE, timeout_s=120.0)
    client.post("/console/api/login", {
        "email": EMAIL,
        "password": base64.b64encode(PASSWORD.encode()).decode(),
        "language": "en-US",
        "remember_me": True,
    })
    csrf = next((c.value for c in client.jar if c.name == "csrf_token"), "")
    return client.with_headers(**{"X-CSRF-Token": csrf})


def marketplace_identifier(slug: str) -> str:
    """Resolve a plugin slug to the exact package identifier to install."""
    market = JsonClient(MARKETPLACE, timeout_s=60.0)
    body = market.get(f"/api/v1/plugins/{slug}")
    plugin = ((body or {}).get("data") or {}).get("plugin") or {}
    identifier = plugin.get("latest_package_identifier") or ""
    version = plugin.get("latest_version", "?")
    print(f"  {slug}: version {version}")
    return identifier


def main() -> int:
    console = console_client()

    identifiers: list[str] = []
    print("=== resolving plugin versions ===")
    for slug in WANTED:
        try:
            identifier = marketplace_identifier(slug)
        except HttpError as exc:
            print(f"  {slug}: marketplace lookup failed {exc.status}")
            continue
        if identifier:
            identifiers.append(identifier)

    if not identifiers:
        print("nothing to install")
        return 1

    print("=== installing ===")
    started = time.monotonic()
    try:
        body = console.post(
            "/console/api/workspaces/current/plugin/install/marketplace",
            {"plugin_unique_identifiers": identifiers},
        )
    except HttpError as exc:
        print(f"  install failed: {exc.status} {exc.body[:200]}")
        return 1

    task_id = (body or {}).get("task_id") or ""
    print(f"  task {task_id or '(none returned)'}")

    print("=== waiting for providers to appear ===")
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        providers = (console.get(
            "/console/api/workspaces/current/model-providers"
        ) or {}).get("data") or []
        names = [p.get("provider") for p in providers]
        if len(names) >= len(identifiers):
            print(f"  {len(names)} providers after "
                  f"{time.monotonic() - started:.0f}s: {names}")
            return 0
        time.sleep(10)

    providers = (console.get(
        "/console/api/workspaces/current/model-providers"
    ) or {}).get("data") or []
    print(f"  timed out with {len(providers)} providers: "
          f"{[p.get('provider') for p in providers]}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
