#!/usr/bin/env python3
"""Read the credential schemas Dify expects for each installed provider.

Providers differ in whether credentials are supplied once for the provider or
per model, so the shape has to be read rather than assumed.
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import JsonClient  # noqa: E402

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


def describe(schema: dict, label: str) -> None:
    forms = (schema or {}).get("credential_form_schemas") or []
    if not forms:
        print(f"    {label}: none")
        return
    print(f"    {label}:")
    for field in forms:
        required = "required" if field.get("required") else "optional"
        options = [o.get("value") for o in (field.get("options") or [])]
        extra = f" options={options}" if options else ""
        default = field.get("default")
        extra += f" default={default!r}" if default is not None else ""
        print(f"      - {field.get('variable'):<26} {field.get('type'):<12} "
              f"{required}{extra}")


def main() -> int:
    console = console_client()
    providers = (console.get(
        "/console/api/workspaces/current/model-providers"
    ) or {}).get("data") or []

    for provider in providers:
        name = provider.get("provider")
        print(f"=== {name} ===")
        print(f"    supported types:    {provider.get('supported_model_types')}")
        print(f"    configure methods:  {provider.get('configurate_methods')}")
        describe(provider.get("provider_credential_schema") or {},
                 "provider-level credentials")
        describe(provider.get("model_credential_schema") or {},
                 "model-level credentials")
        model_schema = provider.get("model_credential_schema") or {}
        model_field = model_schema.get("model")
        if model_field:
            print(f"    model field:        "
                  f"{json.dumps(model_field, ensure_ascii=False)[:160]}")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
