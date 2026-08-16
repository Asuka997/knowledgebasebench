#!/usr/bin/env python3
"""End-to-end smoke test for the AnythingLLM adapter."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import smoke_common  # noqa: E402
from kbbench.platforms.anythingllm import AnythingLLM  # noqa: E402

CHAT_KEY = os.environ.get("KBBENCH_CHAT_API_KEY", "")


def main() -> int:
    if not CHAT_KEY:
        print("FAIL: KBBENCH_CHAT_API_KEY is not set")
        return 1

    platform = AnythingLLM(compose_dir=Path("/opt/bench/platforms/anythingllm"))
    return smoke_common.run(
        platform,
        lambda: platform.configure_models(
            embed_base_url="http://kbbench-ollama:11434",
            embed_model="bge-m3",
            chat_base_url="https://api.deepseek.com",
            chat_model="deepseek-chat",
            chat_api_key=CHAT_KEY,
        ),
    )


if __name__ == "__main__":
    raise SystemExit(main())
