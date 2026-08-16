#!/usr/bin/env python3
"""Inspect Dify's model providers after plugin installation and wire them up.

Installing a provider plugin only makes it selectable. Credentials still have to
be supplied per provider before any model can be used, so this checks what the
provider list looks like and what each one expects.
"""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402

BASE = "http://localhost"
from kbbench.testaccount import EMAIL, PASSWORD  # noqa: E402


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


def main() -> int:
    console = console_client()

    print("=== installed plugins ===")
    body = console.get("/console/api/workspaces/current/plugin/list")
    plugins = ((body or {}).get("data") or {}).get("plugins") or []
    for p in plugins:
        print(f"  {p.get('plugin_id')} v{p.get('version')} "
              f"({p.get('installation_id', '')[:8]})")

    print("=== model providers ===")
    body = console.get("/console/api/workspaces/current/model-providers")
    providers = (body or {}).get("data") or []
    print(f"  {len(providers)} providers")
    for p in providers:
        supported = [t for t in (p.get("supported_model_types") or [])]
        print(f"  {p.get('provider'):<30} types={supported} "
              f"configured={p.get('custom_configuration', {}).get('status')}")

    if not providers:
        return 1

    print("=== credential schema for ollama ===")
    for p in providers:
        if "ollama" not in str(p.get("provider", "")):
            continue
        form = p.get("provider_credential_schema") or {}
        variables = form.get("credential_form_schemas") or []
        print(f"  provider-level fields: {[v.get('variable') for v in variables]}")
        model_form = p.get("model_credential_schema") or {}
        model_vars = model_form.get("credential_form_schemas") or []
        print(f"  model-level fields:    {[v.get('variable') for v in model_vars]}")
        print(f"  configure methods:     {p.get('configurate_methods')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
