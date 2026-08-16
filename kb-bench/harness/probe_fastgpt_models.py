#!/usr/bin/env python3
"""Find how FastGPT registers a model's *type*.

Creating a gateway channel makes a model reachable but does not tell FastGPT
that it is an embedding model, so knowledge-base creation still fails. This
locates the route that carries that declaration.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402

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


def probe(client: JsonClient, method: str, path: str, payload=None) -> None:
    try:
        body = client.request(method, path, payload=payload)
    except HttpError as exc:
        snippet = (exc.body or "")[:120].replace("\n", " ")
        print(f"  {method:<5} {path:<46} -> {exc.status} {snippet}")
        return

    summary: object
    if isinstance(body, dict):
        data = body.get("data")
        if isinstance(data, list):
            summary = f"list[{len(data)}]"
            if data and isinstance(data[0], dict):
                summary = f"list[{len(data)}] keys={list(data[0].keys())[:8]}"
        elif isinstance(data, dict):
            summary = f"dict keys={list(data.keys())[:10]}"
        else:
            summary = repr(data)[:100]
    else:
        summary = repr(body)[:100]
    print(f"  {method:<5} {path:<46} -> OK {summary}")


def main() -> int:
    client = session()

    print("=== read routes ===")
    for path in (
        "/api/core/ai/model/list",
        "/api/core/ai/model/getChannelModel",
        "/api/support/user/team/model/list",
        "/api/core/ai/model/getDefault",
        "/api/common/system/getModels",
        "/api/core/ai/model",
    ):
        probe(client, "GET", path)

    print("=== channel-model sync routes ===")
    for path in (
        "/api/core/ai/model/updateWithJson",
        "/api/core/ai/model/update",
        "/api/core/ai/model/create",
        "/api/core/ai/model/test",
    ):
        probe(client, "POST", path, {})

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
