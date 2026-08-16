#!/usr/bin/env python3
"""Show a sample of the query set with the fact each question is asking for.

Worth reading before a run: a question that leaks its own answer, or one that
could be answered from general knowledge without the document, would inflate
every platform equally and make the whole comparison less informative.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

QUERIES = Path("/opt/bench/corpus/queries.json")


def main() -> int:
    sample_size = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    queries = json.loads(QUERIES.read_text(encoding="utf-8"))

    kinds: dict[str, int] = {}
    leaks = 0
    for q in queries:
        kinds[q["kind"]] = kinds.get(q["kind"], 0) + 1
        # A question containing its own answer would be trivially satisfied by
        # any retrieval that returns the question back.
        if any(a.lower() in q["question"].lower() for a in q["accepted"]):
            leaks += 1

    print(f"{len(queries)} queries: {kinds}")
    print(f"questions leaking their own answer: {leaks}\n")

    step = max(1, len(queries) // sample_size)
    for q in queries[::step][:sample_size]:
        answer = q["accepted"][0]
        print(f"  [{q['kind']}] {q['question'][:95]}")
        print(f"      answer: {answer[:78]}")
        print(f"      from:   {q['doc_ids'][0]}")
    return 1 if leaks else 0


if __name__ == "__main__":
    raise SystemExit(main())
