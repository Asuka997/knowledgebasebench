#!/usr/bin/env python3
"""Print one platform's run in detail.

Useful when an aggregate looks wrong: the per-document and per-query rows show
whether a low score came from failed ingestion, failed retrieval, or a corpus
the platform never saw.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RESULTS = Path("/opt/bench/results")


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else "fastgpt"
    path = RESULTS / f"{name}-run.json"
    if not path.exists():
        print(f"no run file for {name}")
        return 1

    data = json.loads(path.read_text(encoding="utf-8"))
    documents = data.get("documents") or []

    failed = [d for d in documents if not d.get("ingested") or d.get("error")]
    ok = [d for d in documents if d.get("ingested") and not d.get("error")]

    print(f"=== {name} {data.get('version', '')} ===\n")

    if failed:
        print("failed or errored documents")
        for doc in failed:
            reason = (doc.get("error") or "no reason recorded").replace("\n", " ")
            print(f"  {doc['doc_id']:<30} {reason[:96]}")
        print()

    print("ingested documents")
    for doc in ok:
        print(f"  {doc['doc_id']:<30} {doc['chunk_count']:>6} chunks"
              f"  {doc['ingest_seconds']:>7.0f}s")
    print()

    parsing = data.get("parsing") or []
    found = sum(len(p.get("found") or []) for p in parsing)
    missed = sum(len(p.get("missed") or []) for p in parsing)
    total = found + missed
    if total:
        print(f"parsing   {found}/{total} planted facts found "
              f"({found / total:.0%})"
              f"{'  [approximate]' if not data.get('chunks_are_exact', True) else ''}")

    retrieval = data.get("retrieval") or []
    correct = sum(1 for r in retrieval if r.get("correct"))
    errored = [r for r in retrieval if "error" in (r.get("detail") or "")]
    if retrieval:
        print(f"retrieval {correct}/{len(retrieval)} correct "
              f"({correct / len(retrieval):.0%}), {len(errored)} errored")

    partial = [r for r in retrieval
               if not r.get("correct") and "0/" not in (r.get("detail") or "")]
    if partial:
        print(f"          {len(partial)} found some but not all required facts")

    print(f"latency   p50 {data.get('latency_ms', {}).get('p50')} ms, "
          f"p95 {data.get('latency_ms', {}).get('p95')} ms")

    samples = data.get("resource_samples") or []
    if samples:
        peak = max(s["mem_bytes"] for s in samples) / (1024 ** 2)
        print(f"memory    peak {peak:.0f} MB across {len(samples)} samples")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
