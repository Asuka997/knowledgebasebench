#!/usr/bin/env python3
"""Discover the payload RAGFlow wants for a provider model instance.

The server answers HTTP 200 with a small non-zero `code` when a field is
missing, so each reply names the next thing it needs. Fields are added one at a
time until it stops complaining.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError  # noqa: E402
from kbbench.platforms.ragflow import RAGFlow  # noqa: E402

CANDIDATES = (
    {"instance_name": "kbbench-embed", "model_name": "bge-m3",
     "model_type": "embedding", "base_url": "http://kbbench-ollama:11434"},
    {"instance_name": "kbbench-embed", "model_name": "bge-m3",
     "model_type": "embedding", "base_url": "http://kbbench-ollama:11434",
     "api_key": ""},
    {"instance_name": "kbbench-embed", "llm_name": "bge-m3",
     "model_type": "embedding", "api_base": "http://kbbench-ollama:11434",
     "api_key": "", "max_tokens": 8192},
    {"instance_name": "kbbench-embed", "model_name": "bge-m3",
     "model_type": "embedding", "base_url": "http://kbbench-ollama:11434",
     "api_key": "", "max_tokens": 8192,
     "credentials": {"base_url": "http://kbbench-ollama:11434"}},
)


def main() -> int:
    ragflow = RAGFlow(compose_dir=Path("/opt/bench/platforms/ragflow"))
    ragflow.bootstrap()
    console = ragflow.console

    for index, payload in enumerate(CANDIDATES, start=1):
        try:
            body = console.post("/api/v1/providers/Ollama/instances", payload)
        except HttpError as exc:
            print(f"  {index}. HTTP {exc.status}: {(exc.body or '')[:170]}")
            continue

        code = (body or {}).get("code")
        message = (body or {}).get("message")
        if code in (0, None, 200):
            print(f"  {index}. OK: {json.dumps(body, ensure_ascii=False)[:220]}")
            return 0
        print(f"  {index}. code={code}: {message}")

    print("\n=== provider detail, to see expected fields ===")
    for path in ("/api/v1/providers/Ollama",
                 "/api/v1/providers/Ollama/models"):
        try:
            body = console.get(path)
            print(f"  {path}: {json.dumps(body, ensure_ascii=False)[:400]}")
        except HttpError as exc:
            print(f"  {path}: {exc.status} {(exc.body or '')[:140]}")

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
