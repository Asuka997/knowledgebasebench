#!/usr/bin/env python3
"""Find FastGPT's own channel route.

Registering a channel directly on the bundled gateway leaves FastGPT unaware of
it. The UI presumably drives a FastGPT-side route that creates the channel and
activates its models together; this locates that route.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402

BASE = "http://localhost:3000"

READ_PATHS = (
    "/api/core/ai/channel/list",
    "/api/core/ai/channel/getChannels",
    "/api/support/aiproxy/channel/list",
    "/api/proApi/core/ai/channel/list",
    "/api/core/ai/model/getChannelList",
    "/api/core/ai/channel/provider",
)

WRITE_PATHS = (
    "/api/core/ai/channel/create",
    "/api/core/ai/channel/update",
    "/api/support/aiproxy/channel/create",
)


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
        head = (exc.body or "")[:110].replace("\n", " ")
        mark = "404" if "DOCTYPE" in head else str(exc.status)
        print(f"  {method:<5} {path:<44} {mark} "
              f"{'' if mark == '404' else head}")
        return
    data = body.get("data") if isinstance(body, dict) else body
    if isinstance(data, list):
        shape = f"list[{len(data)}]"
    elif isinstance(data, dict):
        shape = f"dict keys={list(data.keys())[:8]}"
    else:
        shape = repr(data)[:80]
    print(f"  {method:<5} {path:<44} OK  {shape}")


def main() -> int:
    client = session()

    print("=== read routes ===")
    for path in READ_PATHS:
        probe(client, "GET", path)

    print("=== write routes (empty payload, just to see if they exist) ===")
    for path in WRITE_PATHS:
        probe(client, "POST", path, {})

    print("=== updateWithJson payload shapes ===")
    for payload in ({"config": "{}"}, {"data": "{}"}, {"json": "{}"},
                    {"modelConfigJson": "{}"}):
        key = next(iter(payload))
        probe(client, "POST", "/api/core/ai/model/updateWithJson", payload)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
