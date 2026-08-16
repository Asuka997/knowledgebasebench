#!/usr/bin/env python3
"""Turn corpus markers into questions with checkable answers.

The answer to every question is a string lifted verbatim from the source
document. A language model is used only to phrase the question around that
string; it never decides what the answer is and never scores a response.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.queries import QuestionWriter, build_queries, save  # noqa: E402
from kbbench.types import Document, ProbeMarker  # noqa: E402

CORPUS_DIR = Path("/opt/bench/corpus")
MANIFEST = CORPUS_DIR / "manifest.json"
OUT = CORPUS_DIR / "queries.json"


def extract_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        result = subprocess.run(["pdftotext", "-layout", "-q", str(path), "-"],
                                capture_output=True, text=True, timeout=180,
                                check=False)
        return result.stdout
    return path.read_text(encoding="utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-document", type=int, default=2)
    parser.add_argument("--multi-hop", type=int, default=1,
                        help="add one multi-fact question per document")
    args = parser.parse_args()

    key = os.environ.get("KBBENCH_CHAT_API_KEY", "")
    if not key:
        print("KBBENCH_CHAT_API_KEY is not set")
        return 1

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    writer = QuestionWriter(
        base_url=os.environ.get("KBBENCH_CHAT_BASE_URL", "https://api.deepseek.com"),
        model=os.environ.get("KBBENCH_CHAT_MODEL", "deepseek-chat"),
        api_key=key,
    )

    documents: dict[Document, str] = {}
    for row in manifest["documents"]:
        path = CORPUS_DIR / row["filename"]
        if not path.exists():
            continue
        document = Document(
            doc_id=row["doc_id"],
            filename=row["filename"],
            source_url=row["source_url"],
            doc_type=row["doc_type"],
            markers=tuple(ProbeMarker(kind=m["kind"], needle=m["needle"],
                                      note=m.get("note", ""))
                          for m in row["markers"]),
        )
        documents[document] = extract_text(path)
        print(f"  loaded {document.doc_id} ({len(documents[document])} chars)")

    print(f"\n=== writing questions for {len(documents)} documents ===")
    queries = build_queries(documents, writer,
                            per_document=args.per_document,
                            multi_hop_pairs=args.multi_hop)

    save(queries, OUT)
    kinds: dict[str, int] = {}
    for query in queries:
        kinds[query.kind] = kinds.get(query.kind, 0) + 1
    print(f"\n=== {len(queries)} queries written to {OUT} ===")
    for kind, count in sorted(kinds.items()):
        print(f"  {kind}: {count}")
    return 0 if queries else 1


if __name__ == "__main__":
    raise SystemExit(main())
