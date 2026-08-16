#!/usr/bin/env python3
"""Map out how AnythingLLM is driven from a cold start."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402

BASE = "http://localhost:3001"


def probe(client: JsonClient, method: str, path: str, payload=None) -> None:
    try:
        body = client.request(method, path, payload=payload)
    except HttpError as exc:
        head = (exc.body or "").replace("\n", " ")[:110]
        print(f"  {method:<5} {path:<40} {exc.status} {head}")
        return
    print(f"  {method:<5} {path:<40} OK  "
          f"{json.dumps(body, ensure_ascii=False)[:150] if body is not None else '(empty)'}")


def main() -> int:
    client = JsonClient(BASE, timeout_s=60.0)

    print("=== instance state ===")
    for path in ("/api/ping", "/api/setup-complete", "/api/system/check-token",
                 "/api/migrate", "/api/system"):
        probe(client, "GET", path)

    print("=== auth / multi-user mode ===")
    for path in ("/api/system/multi-user-mode", "/api/request-token",
                 "/api/system/api-keys"):
        probe(client, "GET", path)

    print("=== can we mint an API key without auth? ===")
    for path in ("/api/system/generate-api-key", "/api/v1/auth"):
        probe(client, "POST", path, {})

    print("=== developer API surface ===")
    for path in ("/api/v1/auth", "/api/v1/workspaces", "/api/v1/system/env-dump"):
        probe(client, "GET", path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
