#!/usr/bin/env python3
"""End-to-end smoke test for the Dify adapter.

Runs the same planted-fact check as the FastGPT smoke test, against the same
embedding endpoint, so the two are directly comparable.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.httpjson import HttpError  # noqa: E402
from kbbench.platform import PlatformError  # noqa: E402
from kbbench.platforms.dify import Dify  # noqa: E402

CHAT_KEY = os.environ.get("KBBENCH_CHAT_API_KEY", "")
EMBED_PROVIDER = "langgenius/ollama/ollama"
CHAT_PROVIDER = "langgenius/deepseek/deepseek"
EMBED_MODEL = "bge-m3"
EMBED_URL = "http://kbbench-ollama:11434"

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

    dify = Dify(compose_dir=Path("/opt/bench/platforms/dify"))

    print("=== 0. mint a dataset key ===")
    try:
        dify.bootstrap()
        print(f"    key = {dify.dataset_key[:18]}…")
    except (PlatformError, HttpError) as exc:
        print(f"    FAILED: {exc}")
        return 1

    print("=== 1. supply provider credentials ===")
    try:
        dify.configure_models(
            embed_provider=EMBED_PROVIDER, embed_model=EMBED_MODEL,
            embed_base_url=EMBED_URL, chat_provider=CHAT_PROVIDER,
            chat_api_key=CHAT_KEY,
        )
        print("    configured")
    except (PlatformError, HttpError) as exc:
        print(f"    FAILED: {exc}")
        return 1

    print("=== 2. create knowledge base ===")
    kb_id = dify.create_kb("kbbench-smoke")
    print(f"    kb_id = {kb_id}")

    print("=== 3. ingest document ===")
    with tempfile.TemporaryDirectory() as tmp:
        doc = Path(tmp) / "quarterly-note.md"
        doc.write_text(SAMPLE, encoding="utf-8")
        doc_id = dify.upload(kb_id, doc)
    print(f"    doc_id = {doc_id}")

    print("=== 4. wait for indexing ===")
    dify.wait_indexed(kb_id, doc_id, timeout_s=900)
    print("    indexed")

    print("=== 5. read back stored chunks ===")
    chunks = dify.get_chunks(kb_id, doc_id)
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
        answer = dify.query(kb_id, "smoke", question, top_k=5)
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
