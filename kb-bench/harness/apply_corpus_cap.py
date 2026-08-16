#!/usr/bin/env python3
"""Cap the corpus by document size and keep the query set consistent with it.

Four SEC filings account for most of the corpus by volume, and almost all of
that is HTML markup rather than readable content. Left in, they would dominate
the run: a single 11 MB filing produces more chunks than the other forty
documents combined, so the benchmark would mostly measure how each platform
handles four outliers.

The cap and the excluded documents are both recorded, so the trade-off is
visible rather than buried.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

CORPUS = Path("/opt/bench/corpus")


def select_balanced(documents: list[dict], limit: int,
                    per_type: int) -> list[dict]:
    """Keep the smallest N documents of each type that fit under the cap.

    A pure size cap would have dropped every financial filing, because those are
    uniformly the largest documents in the corpus — and losing a whole document
    type costs more than losing a few documents. Selecting per type keeps the
    mix intact while holding the run to a length this hardware can complete.
    """
    by_type: dict[str, list[dict]] = {}
    for row in documents:
        if row["bytes"] <= limit:
            by_type.setdefault(row["doc_type"], []).append(row)

    kept: list[dict] = []
    for doc_type, rows in by_type.items():
        rows.sort(key=lambda r: r["bytes"])
        kept.extend(rows[:per_type])
    return sorted(kept, key=lambda r: r["doc_id"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cap-kb", type=int, default=1500)
    parser.add_argument("--per-type", type=int, default=0,
                        help="keep at most N documents of each type; 0 = no limit")
    args = parser.parse_args()

    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    limit = args.cap_kb * 1024

    if args.per_type:
        kept = select_balanced(manifest["documents"], limit, args.per_type)
    else:
        kept = [r for r in manifest["documents"] if r["bytes"] <= limit]
    dropped = [
        {"doc_id": r["doc_id"], "bytes": r["bytes"], "doc_type": r["doc_type"],
         "reason": f"larger than the {args.cap_kb} KB cap"}
        for r in manifest["documents"] if r["bytes"] > limit
    ]

    kept_ids = {r["doc_id"] for r in kept}
    queries = json.loads((CORPUS / "queries.json").read_text(encoding="utf-8"))
    kept_queries = [q for q in queries
                    if all(d in kept_ids for d in q["doc_ids"])]

    (CORPUS / "manifest.full.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    (CORPUS / "queries.full.json").write_text(
        json.dumps(queries, indent=2, ensure_ascii=False), encoding="utf-8")

    manifest["documents"] = kept
    manifest["size_cap_kb"] = args.cap_kb
    manifest["excluded_by_cap"] = dropped
    manifest["cap_rationale"] = (
        "Documents above the cap are almost entirely large SEC HTML filings "
        "whose bulk is markup rather than content. One 11 MB filing yields more "
        "chunks than forty other documents combined, so including them would "
        "make the benchmark a measurement of four outliers. The full manifest "
        "and query set are preserved alongside as manifest.full.json and "
        "queries.full.json."
    )

    (CORPUS / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    (CORPUS / "queries.json").write_text(
        json.dumps(kept_queries, indent=2, ensure_ascii=False), encoding="utf-8")

    types: dict[str, int] = {}
    for row in kept:
        types[row["doc_type"]] = types.get(row["doc_type"], 0) + 1
    markers = sum(len(r["markers"]) for r in kept)

    print(f"kept    {len(kept)} documents ({markers} markers) {types}")
    print(f"dropped {len(dropped)} documents above {args.cap_kb} KB")
    print(f"queries {len(kept_queries)} of {len(queries)} retained")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
