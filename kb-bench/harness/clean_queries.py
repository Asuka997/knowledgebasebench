#!/usr/bin/env python3
"""Drop questions that would not measure what they claim to.

Three failure modes, all of which inflate every platform equally and so make
the comparison less informative rather than more:

* the question contains its own answer, so returning the question satisfies it;
* the question refers to "the document", which is meaningless to a retrieval
  system searching a whole knowledge base;
* the accepted answer is too short or too generic to be evidence that the right
  passage was found.

Dropping is deliberate. A question that cannot distinguish between platforms is
worse than no question, because it dilutes the ones that can.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

CORPUS = Path("/opt/bench/corpus")
QUERIES = CORPUS / "queries.json"

_SELF_REFERENTIAL = re.compile(
    r"\b(?:the|this|that|these|its)\s+"
    r"(?:document|text|excerpt|passage|page|file|article)\b", re.I)


def reason_to_drop(query: dict) -> str | None:
    question = query["question"]
    accepted = query.get("accepted") or []

    if not accepted:
        return "no accepted answer"

    for answer in accepted:
        if len(answer.strip()) < 5:
            return f"answer too short to be evidence: {answer!r}"
        if answer.lower() in question.lower():
            return "question contains its own answer"

    if _SELF_REFERENTIAL.search(question):
        return "refers to 'the document', which means nothing when searching a corpus"

    if len(question.split()) < 5:
        return "question too short to be specific"

    return None


def main() -> int:
    queries = json.loads(QUERIES.read_text(encoding="utf-8"))

    kept, dropped = [], []
    for query in queries:
        reason = reason_to_drop(query)
        if reason:
            dropped.append({"query_id": query["query_id"],
                            "question": query["question"], "reason": reason})
        else:
            kept.append(query)

    QUERIES.write_text(json.dumps(kept, indent=2, ensure_ascii=False),
                       encoding="utf-8")
    (CORPUS / "queries.dropped.json").write_text(
        json.dumps(dropped, indent=2, ensure_ascii=False), encoding="utf-8")

    kinds: dict[str, int] = {}
    for q in kept:
        kinds[q["kind"]] = kinds.get(q["kind"], 0) + 1

    print(f"kept    {len(kept)} queries {kinds}")
    print(f"dropped {len(dropped)}")
    for d in dropped[:8]:
        print(f"  - {d['reason']}: {d['question'][:70]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
