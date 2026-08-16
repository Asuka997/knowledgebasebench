"""Shared smoke-test body.

One document with two planted facts, run through whichever platform is handed
in. Keeping it in one place means every platform is exercised by identical
steps, so a difference in the output is a difference in the platform.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Callable

from kbbench.httpjson import HttpError
from kbbench.platform import PlatformError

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

QUESTIONS = (
    ("What was total segment revenue for the quarter?", NEEDLE_REVENUE),
    ("What is the internal programme codename?", NEEDLE_CODENAME),
)


def run(platform, configure: Callable[[], None], label: str = "") -> int:
    """Drive one platform through the full chain and report each step."""
    name = label or getattr(platform, "name", "platform")

    print("=== 0. mint a machine credential ===")
    try:
        platform.bootstrap()
        key = getattr(platform, "api_key", "") or getattr(platform, "dataset_key", "")
        print(f"    key = {key[:18]}…" if key else "    session established")
    except (PlatformError, HttpError) as exc:
        print(f"    FAILED: {exc}")
        return 1

    print("=== 1. configure models ===")
    try:
        configure()
        print("    configured")
    except (PlatformError, HttpError) as exc:
        print(f"    FAILED: {exc}")
        return 1

    print("=== 2. create knowledge base ===")
    kb_id = platform.create_kb("kbbench-smoke")
    print(f"    kb_id = {kb_id}")

    print("=== 3. ingest document ===")
    with tempfile.TemporaryDirectory() as tmp:
        doc = Path(tmp) / "quarterly-note.md"
        doc.write_text(SAMPLE, encoding="utf-8")
        doc_id = platform.upload(kb_id, doc)
    print(f"    doc_id = {doc_id}")

    print("=== 4. wait for indexing ===")
    platform.wait_indexed(kb_id, doc_id, timeout_s=900)
    print("    indexed")

    print("=== 5. read back stored chunks ===")
    chunks = platform.get_chunks(kb_id, doc_id)
    print(f"    {len(chunks)} chunks stored")
    stored = "\n".join(c.text for c in chunks)
    for tag, needle in (("table cell", NEEDLE_REVENUE),
                        ("body text", NEEDLE_CODENAME)):
        print(f"    {tag:<12} {needle!r}: "
              f"{'FOUND' if needle in stored else 'MISSING'}")

    print("=== 6. retrieval ===")
    ok = True
    for question, needle in QUESTIONS:
        answer = platform.query(kb_id, "smoke", question, top_k=5)
        if not answer.ok:
            print(f"    ERROR: {answer.error}")
            ok = False
            continue
        hit = any(needle in c for c in answer.contexts)
        print(f"    {'HIT ' if hit else 'MISS'} ({answer.latency_ms:.0f} ms) "
              f"{question}")
        ok = ok and hit

    print(f"=== {name} done ===")
    return 0 if ok else 2
