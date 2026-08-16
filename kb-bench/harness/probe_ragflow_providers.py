#!/usr/bin/env python3
"""Inspect RAGFlow's provider catalogue and the shape an instance takes.

v0.26 replaced the old flat add-a-model call with a provider/instance model, so
the payload has to be read off the running server rather than carried over from
older documentation.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError, JsonClient  # noqa: E402
from kbbench.platforms.ragflow import RAGFlow  # noqa: E402


def main() -> int:
    ragflow = RAGFlow(compose_dir=Path("/opt/bench/platforms/ragflow"))
    ragflow.bootstrap()
    console = ragflow.console

    print("=== providers ===")
    body = console.get("/api/v1/providers")
    data = (body or {}).get("data")
    providers = data if isinstance(data, list) else (data or {}).get("providers") or []
    print(f"  {len(providers)} providers")

    interesting = []
    for p in providers:
        name = str(p.get("name") or p.get("id") or "")
        if any(k in name.lower() for k in ("ollama", "openai", "deepseek")):
            interesting.append(p)
    for p in interesting[:6]:
        print(f"  - {json.dumps(p, ensure_ascii=False)[:240]}")

    if not interesting:
        print("  (no ollama/openai/deepseek entries; first three raw:)")
        for p in providers[:3]:
            print(f"  - {json.dumps(p, ensure_ascii=False)[:240]}")

    print("=== instance shape probes ===")
    for provider in ("Ollama", "ollama"):
        for payload in (
            {"model_name": "bge-m3", "model_type": "embedding",
             "base_url": "http://kbbench-ollama:11434", "api_key": ""},
            {"llm_name": "bge-m3", "model_type": "embedding",
             "api_base": "http://kbbench-ollama:11434", "api_key": ""},
        ):
            try:
                body = console.post(f"/api/v1/providers/{provider}/instances", payload)
                print(f"  OK  {provider} {list(payload)[0]}: "
                      f"{json.dumps(body, ensure_ascii=False)[:180]}")
                return 0
            except HttpError as exc:
                print(f"  --  {provider} {list(payload)[0]}: {exc.status} "
                      f"{(exc.body or '')[:160]}")

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
