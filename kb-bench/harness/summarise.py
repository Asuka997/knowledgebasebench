#!/usr/bin/env python3
"""Compute the comparison table from raw per-item results.

Aggregation lives here rather than in the runner so the published numbers can
be recomputed — with different weights, or excluding a dimension someone
disagrees with — without re-running anything.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

RESULTS = Path("/opt/bench/results")
CORPUS = Path("/opt/bench/corpus")

ORDER = ("fastgpt", "dify", "ragflow", "anythingllm", "openwebui", "flowise")


def load(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


_UNITS = {"kib": 1 / 1024, "mib": 1.0, "gib": 1024.0}


def _sum_container_mem(deploy: dict) -> float | None:
    """Total the per-container memory strings an older deploy script recorded."""
    rows = deploy.get("per_container") or []
    total = 0.0
    for row in rows:
        text = str(row.get("mem", "")).strip().lower()
        unit = text[-3:]
        if unit not in _UNITS:
            continue
        try:
            total += float(text[:-3]) * _UNITS[unit]
        except ValueError:
            continue
    return round(total, 1) if total else None


def summarise_platform(name: str) -> dict:
    deploy = load(RESULTS / f"{name}-deploy.json") or {}
    run = load(RESULTS / f"{name}-run.json") or {}

    documents = run.get("documents") or []
    ingested = [d for d in documents if d.get("ingested")]
    parsing = run.get("parsing") or []
    retrieval = run.get("retrieval") or []
    samples = run.get("resource_samples") or []

    markers_found = sum(len(p.get("found") or []) for p in parsing)
    markers_total = markers_found + sum(len(p.get("missed") or []) for p in parsing)
    correct = sum(1 for r in retrieval if r.get("correct"))

    peak_mem_mb = 0.0
    if samples:
        peak_mem_mb = round(max(s.get("mem_bytes", 0) for s in samples) / (1024 ** 2), 1)

    ingest_seconds = [d.get("ingest_seconds", 0.0) for d in ingested]

    # A rate computed over half the corpus is not comparable to one computed
    # over all of it. AnythingLLM's parsing looks perfect precisely because it
    # only ingested the documents it found easy, so the fraction has to travel
    # with the number rather than sit in a separate column a reader may skip.
    coverage = (len(ingested) / len(documents)) if documents else 0.0

    return {
        "platform": name,
        "version": run.get("version") or deploy.get("version") or "",
        "measured": bool(retrieval) or bool(parsing),
        "corpus_coverage": round(coverage, 3) if documents else None,
        "partial_corpus": bool(documents) and coverage < 0.9,
        "note": run.get("unmeasurable_reason") or run.get("fatal_error") or "",
        "seconds_to_ready": deploy.get("seconds_to_ready"),
        # An earlier deploy script used different field names; reading both
        # keeps a result from silently rendering as "unavailable" when the
        # measurement was in fact taken.
        "containers": deploy.get("running_containers") or deploy.get("container_count"),
        "idle_mem_mb": deploy.get("idle_mem_mb") or _sum_container_mem(deploy),
        "peak_mem_mb": peak_mem_mb or None,
        "documents_ingested": f"{len(ingested)}/{len(documents)}" if documents else "",
        "median_ingest_s": round(sorted(ingest_seconds)[len(ingest_seconds) // 2], 1)
        if ingest_seconds else None,
        "chunks_total": sum(d.get("chunk_count", 0) for d in ingested) or None,
        "parsing_rate": round(markers_found / markers_total, 4) if markers_total else None,
        "parsing_exact": run.get("chunks_are_exact", True),
        "retrieval_rate": round(correct / len(retrieval), 4) if retrieval else None,
        "queries": len(retrieval) or None,
        "latency_p50_ms": (run.get("latency_ms") or {}).get("p50"),
        "latency_p95_ms": (run.get("latency_ms") or {}).get("p95"),
    }


def main() -> int:
    manifest = load(CORPUS / "manifest.json") or {}
    queries = load(CORPUS / "queries.json") or []
    rows = [summarise_platform(name) for name in ORDER]

    out_csv = RESULTS / "summary.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    (RESULTS / "summary.json").write_text(json.dumps({
        "corpus": {
            "documents": len(manifest.get("documents") or []),
            "markers": sum(len(d.get("markers") or [])
                           for d in manifest.get("documents") or []),
            "queries": len(queries),
            "size_cap_kb": manifest.get("size_cap_kb"),
        },
        "platforms": rows,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    width = max(len(r["platform"]) for r in rows)
    print(f"corpus: {len(manifest.get('documents') or [])} documents, "
          f"{len(queries)} queries\n")
    header = (f"{'platform':<{width}}  {'ready':>6}  {'ctrs':>4}  {'idle MB':>8}  "
              f"{'peak MB':>8}  {'ingest':>7}  {'parse':>6}  {'recall':>6}  "
              f"{'p50 ms':>7}")
    print(header)
    print("-" * len(header))
    for row in rows:
        if not row["measured"]:
            note = (row["note"] or "not measured")[:52]
            print(f"{row['platform']:<{width}}  "
                  f"{_fmt(row['seconds_to_ready'], 0, 6)}  "
                  f"{_fmt(row['containers'], 0, 4)}  "
                  f"{_fmt(row['idle_mem_mb'], 1, 8)}  "
                  f"{'—':>8}  {'—':>7}  {'—':>6}  {'—':>6}  {'—':>7}   {note}")
            continue
        parse = row["parsing_rate"]
        parse_text = f"{parse:.0%}" if parse is not None else "—"
        # Trailing markers keep the caveats visible in the table itself, so they
        # travel with the number rather than living in a footnote someone can
        # quote around. "~" means approximated through retrieval; "*" means the
        # rate covers only the part of the corpus the platform managed to ingest.
        if parse is not None and not row["parsing_exact"]:
            parse_text += "~"
        if parse is not None and row["partial_corpus"]:
            parse_text += "*"

        recall = row["retrieval_rate"]
        recall_text = f"{recall:.0%}" if recall is not None else "—"

        print(f"{row['platform']:<{width}}  "
              f"{_fmt(row['seconds_to_ready'], 0, 6)}  "
              f"{_fmt(row['containers'], 0, 4)}  "
              f"{_fmt(row['idle_mem_mb'], 1, 8)}  "
              f"{_fmt(row['peak_mem_mb'], 1, 8)}  "
              f"{row['documents_ingested']:>7}  "
              f"{parse_text:>6}  "
              f"{recall_text:>6}  "
              f"{_fmt(row['latency_p50_ms'], 0, 7)}")

    print("\n~ = approximate: the platform exposes no chunk listing, so parsing "
          "is measured through exhaustive retrieval and can only under-report.")
    print("* = partial corpus: the rate covers only the documents the platform "
          "ingested, so a high score may mean it skipped the hard ones.")
    print(f"\nwrote {out_csv}")
    return 0


def _fmt(value, digits: int, width: int) -> str:
    if value is None:
        return f"{'—':>{width}}"
    if digits == 0:
        return f"{int(value):>{width}}"
    return f"{value:>{width}.{digits}f}"


if __name__ == "__main__":
    raise SystemExit(main())
