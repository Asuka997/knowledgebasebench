#!/usr/bin/env python3
"""Supply credentials for Dify's two providers and verify the models appear.

DeepSeek is a predefined-model provider, so one provider-level key covers it.
Ollama is a customizable-model provider, so every model has to be declared
individually with its own endpoint.
"""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402

BASE = "http://localhost"
from kbbench.testaccount import EMAIL, PASSWORD  # noqa: E402

DEEPSEEK = "langgenius/deepseek/deepseek"
OLLAMA = "langgenius/ollama/ollama"
EMBED_MODEL = "bge-m3"
EMBED_URL = "http://kbbench-ollama:11434"
CHAT_MODEL = "deepseek-chat"
CHAT_KEY = os.environ.get("KBBENCH_CHAT_API_KEY", "")


def console_client() -> JsonClient:
    client = JsonClient(BASE, timeout_s=180.0)
    client.post("/console/api/login", {
        "email": EMAIL,
        "password": base64.b64encode(PASSWORD.encode()).decode(),
        "language": "en-US",
        "remember_me": True,
    })
    csrf = next((c.value for c in client.jar if c.name == "csrf_token"), "")
    return client.with_headers(**{"X-CSRF-Token": csrf})


def attempt(console: JsonClient, label: str, path: str, payload: dict) -> bool:
    try:
        body = console.post(path, payload)
    except HttpError as exc:
        print(f"  --  {label}: {exc.status} {(exc.body or '')[:180]}")
        return False
    print(f"  OK  {label}: {str(body)[:120]}")
    return True


def main() -> int:
    if not CHAT_KEY:
        print("KBBENCH_CHAT_API_KEY not set")
        return 1

    console = console_client()

    print("=== deepseek: provider-level credentials ===")
    for payload in (
        {"credentials": {"api_key": CHAT_KEY}},
        {"credentials": {"api_key": CHAT_KEY}, "name": "kbbench"},
    ):
        if attempt(console, f"POST credentials {list(payload)}",
                   f"/console/api/workspaces/current/model-providers/{DEEPSEEK}/credentials",
                   payload):
            break

    print("=== ollama: declare the embedding model ===")
    model_payload = {
        "model": EMBED_MODEL,
        "model_type": "text-embedding",
        "credentials": {
            "base_url": EMBED_URL,
            "mode": "chat",
            "context_size": "8192",
            "max_tokens": "8192",
        },
    }
    for extra in ({}, {"name": "kbbench-embed"}):
        if attempt(console, f"POST models/credentials {list(extra) or 'bare'}",
                   f"/console/api/workspaces/current/model-providers/{OLLAMA}/models/credentials",
                   {**model_payload, **extra}):
            break

    print("=== resulting model lists ===")
    for provider in (DEEPSEEK, OLLAMA):
        try:
            body = console.get(
                f"/console/api/workspaces/current/model-providers/{provider}/models"
            )
            models = (body or {}).get("data") or []
            print(f"  {provider}: {len(models)} models")
            for m in models[:8]:
                print(f"    - {m.get('model')} [{m.get('model_type')}] "
                      f"status={m.get('status')}")
        except HttpError as exc:
            print(f"  {provider}: {exc.status} {(exc.body or '')[:120]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
