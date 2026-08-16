#!/usr/bin/env python3
"""Activate the shared models by writing back a complete model object.

The update route accepts a partial body without complaining but does not
persist it, so the full definition is fetched first and returned with the
active flag and the gateway-facing fields filled in.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402

BASE = "http://localhost:3000"
TARGETS = ("bge-m3", "deepseek-chat")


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


def active_models(client: JsonClient) -> list[dict]:
    models = (client.get("/api/core/ai/model/list") or {}).get("data") or []
    return [m for m in models if m.get("isActive")]


def attempt(client: JsonClient, label: str, payload) -> bool:
    try:
        client.post("/api/core/ai/model/update", payload)
    except HttpError as exc:
        print(f"  --  {label}: {exc.status} {(exc.body or '')[:110]}")
        return False
    count = len(active_models(client))
    print(f"  {'OK ' if count else '-- '} {label}: active now {count}")
    return count > 0


def main() -> int:
    client = session()

    for model in TARGETS:
        print(f"=== {model} ===")
        detail = (client.get(f"/api/core/ai/model/detail?model={model}")
                  or {}).get("data") or {}
        if not detail:
            print("  no detail returned")
            continue
        print(f"  detail: {json.dumps(detail, ensure_ascii=False)[:200]}")

        full = {**detail, "isActive": True, "isCustom": False}
        if attempt(client, "full object + isActive", full):
            continue
        if attempt(client, "wrapped in metadata", {"metadata": full,
                                                   "model": model}):
            continue
        attempt(client, "full object under 'model' key",
                {"model": full})

    print("\n=== final ===")
    for m in active_models(client):
        print(f"  ACTIVE [{m.get('type')}] {m.get('model')}")

    print("\n=== updateWithJson shapes ===")
    for body in ({"config": "[]"},
                 {"config": json.dumps({"llmModels": [], "vectorModels": []})}):
        try:
            client.post("/api/core/ai/model/updateWithJson", body)
            print(f"  OK  {list(body.values())[0][:60]}")
        except HttpError as exc:
            print(f"  --  {list(body.values())[0][:40]} -> "
                  f"{(exc.body or '')[:110]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
