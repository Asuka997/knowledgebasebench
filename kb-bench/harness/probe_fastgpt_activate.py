#!/usr/bin/env python3
"""Activate the two shared models inside FastGPT.

FastGPT ships a catalogue of model definitions with every entry inactive, and a
gateway channel does not activate them. Both steps are required before a
knowledge base can be created, which is a two-system setup worth recording.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402

BASE = "http://localhost:3000"
WANTED = ("bge-m3", "deepseek-chat")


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


def try_call(client: JsonClient, label: str, method: str, path: str, payload=None):
    try:
        body = client.request(method, path, payload=payload)
        print(f"  OK  {label}")
        return body
    except HttpError as exc:
        snippet = (exc.body or "")[:150].replace("\n", " ")
        print(f"  --  {label}: {exc.status} {snippet}")
        return None


def main() -> int:
    client = session()

    print("=== look for a per-model detail route ===")
    for path in (f"/api/core/ai/model/detail?model={WANTED[0]}",
                 f"/api/core/ai/model/getOne?model={WANTED[0]}",
                 f"/api/core/ai/model/list?model={WANTED[0]}"):
        body = try_call(client, path, "GET", path)
        if body and isinstance(body.get("data"), dict):
            print("      keys:", list(body["data"].keys())[:20])

    print("=== activation attempts ===")
    for model in WANTED:
        try_call(client, f"update {model} (minimal)", "POST",
                 "/api/core/ai/model/update",
                 {"model": model, "isActive": True})
        try_call(client, f"update {model} (nested)", "POST",
                 "/api/core/ai/model/update",
                 {"model": {"model": model, "isActive": True}})

    print("=== active count now ===")
    models = (client.get("/api/core/ai/model/list") or {}).get("data") or []
    active = [m for m in models if m.get("isActive")]
    print(f"  {len(active)} active")
    for m in active:
        print(f"    [{m.get('type')}] {m.get('model')}")

    return 0 if active else 1


if __name__ == "__main__":
    raise SystemExit(main())
