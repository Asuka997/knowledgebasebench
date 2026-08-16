#!/usr/bin/env python3
"""End-to-end smoke test for the FastGPT adapter.

Proves the whole chain works before the same shape is copied to the other five
platforms: register models, create a knowledge base, ingest a document with
known facts planted in it, read back the chunks the platform actually stored,
and retrieve against it.

The planted facts are the point. If they survive into the stored chunks and are
retrievable, parsing and retrieval can both be scored without asking any model
for an opinion.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.platforms.fastgpt import FastGPT  # noqa: E402
from kbbench.platform import PlatformError  # noqa: E402
from kbbench.httpjson import HttpError  # noqa: E402

EMBED_MODEL = os.environ.get("KBBENCH_EMBED_MODEL", "bge-m3")
CHAT_MODEL = os.environ.get("KBBENCH_CHAT_MODEL", "deepseek-chat")
CHAT_BASE = os.environ.get("KBBENCH_CHAT_BASE_URL", "https://api.deepseek.com")
CHAT_KEY = os.environ.get("KBBENCH_CHAT_API_KEY", "")
EMBED_BASE = os.environ.get("KBBENCH_EMBED_BASE_URL", "http://kbbench-ollama:11434")

# A miniature stand-in for the real corpus: facts unlikely to be guessed, so a
# retrieval hit cannot be a lucky paraphrase from the model's own knowledge.
NEEDLE_REVENUE = "4,817,392"
NEEDLE_CODENAME = "Zephyrbank Marlowe-7"
SAMPLE = f"""# Quarterly Operations Note

## Summary
Internal operations note for the third quarter, prepared for the audit file.

## Financial Detail
Total segment revenue for the quarter was {NEEDLE_REVENUE} USD, an increase
driven mainly by the industrial coatings line.

| Segment              | Revenue (USD) | Margin |
|----------------------|---------------|--------|
| Industrial Coatings  | 2,904,118     | 31.2%  |
| Specialty Adhesives  | 1,913,274     | 24.8%  |

## Programme Reference
The internal programme codename for this initiative is {NEEDLE_CODENAME},
approved by the operations committee.
"""


def main() -> int:
    if not CHAT_KEY:
        print("FAIL: KBBENCH_CHAT_API_KEY is not set")
        return 1

    fastgpt = FastGPT(compose_dir=Path("/opt/bench/platforms/fastgpt"))

    print("=== 0. mint an API key ===")
    try:
        fastgpt.bootstrap()
        print(f"    key = {fastgpt.api_key[:20]}…")
    except (PlatformError, HttpError) as exc:
        print(f"    FAILED: {exc}")
        return 1

    print("=== 1. register model channels on the bundled gateway ===")
    try:
        fastgpt.configure_models(
            embed_base_url=EMBED_BASE, embed_model=EMBED_MODEL,
            chat_base_url=CHAT_BASE, chat_model=CHAT_MODEL,
            chat_api_key=CHAT_KEY,
        )
        print("    channels registered")
    except (PlatformError, HttpError) as exc:
        print(f"    FAILED: {exc}")
        return 1

    print("=== 2. create knowledge base ===")
    kb_id = fastgpt.create_kb("kbbench-smoke")
    print(f"    kb_id = {kb_id}")

    print("=== 3. ingest document ===")
    with tempfile.TemporaryDirectory() as tmp:
        doc = Path(tmp) / "quarterly-note.md"
        doc.write_text(SAMPLE, encoding="utf-8")
        collection_id = fastgpt.upload(kb_id, doc)
    print(f"    collection_id = {collection_id}")

    print("=== 4. wait for indexing ===")
    fastgpt.wait_indexed(kb_id, collection_id, timeout_s=600)
    print("    indexed")

    print("=== 5. read back stored chunks ===")
    chunks = fastgpt.get_chunks(kb_id, collection_id)
    print(f"    {len(chunks)} chunks stored")
    stored = "\n".join(c.text for c in chunks)
    for label, needle in (("table cell", NEEDLE_REVENUE),
                          ("body text", NEEDLE_CODENAME)):
        print(f"    {label:<12} {needle!r}: "
              f"{'FOUND' if needle in stored else 'MISSING'}")

    print("=== 6. retrieval ===")
    ok = True
    for question, needle in (
        ("What was total segment revenue for the quarter?", NEEDLE_REVENUE),
        ("What is the internal programme codename?", NEEDLE_CODENAME),
    ):
        answer = fastgpt.query(kb_id, "smoke", question, top_k=5)
        if not answer.ok:
            print(f"    ERROR on {question!r}: {answer.error}")
            ok = False
            continue
        hit = any(needle in c for c in answer.contexts)
        print(f"    {'HIT ' if hit else 'MISS'} ({answer.latency_ms:.0f} ms) "
              f"{question}")
        ok = ok and hit

    print("=== done ===")
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
