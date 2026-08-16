#!/usr/bin/env python3
"""Inspect FastGPT's built-in model catalogue.

If the shared embedding model is already known to FastGPT, wiring it up is a
matter of activating it against the gateway channel rather than defining a
custom entry.
"""

from __future__ import annotations

import hashlib
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import JsonClient  # noqa: E402

BASE = "http://localhost:3000"


def session() -> JsonClient:
    client = JsonClient(BASE)
    pre = client.get("/api/support/user/account/preLogin?username=root")
    code = ((pre or {}).get("data") or {}).get("code", "")
    login = client.post("/api/support/user/account/loginByPassword", {
        "username": "root",
        "password": hashlib.sha256(b"1234").hexdigest(),
        "code": code,
    })
    token = ((login or {}).get("data") or {}).get("token", "")
    return client.with_headers(Authorization=f"Bearer {token}")


def main() -> int:
    client = session()
    models = (client.get("/api/core/ai/model/list") or {}).get("data") or []

    print(f"total models: {len(models)}")
    print("by type:", dict(Counter(m.get("type") for m in models)))
    print("active:", sum(1 for m in models if m.get("isActive")))

    print("\n=== embedding models ===")
    for m in models:
        if m.get("type") == "embedding":
            flag = "ACTIVE" if m.get("isActive") else "      "
            print(f"  {flag} {m.get('model'):<40} provider={m.get('provider')}")

    print("\n=== anything matching 'bge' or 'deepseek' ===")
    for m in models:
        name = str(m.get("model", "")).lower()
        if "bge" in name or "deepseek" in name:
            flag = "ACTIVE" if m.get("isActive") else "      "
            print(f"  {flag} [{m.get('type'):<10}] {m.get('model'):<40} "
                  f"custom={m.get('isCustom')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
