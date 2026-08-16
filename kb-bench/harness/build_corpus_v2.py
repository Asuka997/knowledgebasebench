#!/usr/bin/env python3
"""Build the corpus from the discovered sources.

Writes the manifest with every resolved URL, so `build_corpus.py
--from-manifest` reconstructs exactly this corpus later even though the
discovery step would return something different by then.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.corpus import CorpusError, build_document, download  # noqa: E402
from kbbench.sources import resolve_all  # noqa: E402

CORPUS = Path("/opt/bench/corpus")
MANIFEST = CORPUS / "manifest.json"


def extract_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        result = subprocess.run(["pdftotext", "-layout", "-q", str(path), "-"],
                                capture_output=True, text=True, timeout=180,
                                check=False)
        return result.stdout
    return path.read_text(encoding="utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=CORPUS)
    args = parser.parse_args()

    # Start from an empty directory: leftovers from a previous corpus would be
    # ingested by the run even though no manifest entry describes them.
    for old in list(args.out.glob("*.pdf")) + list(args.out.glob("*.html")) \
            + list(args.out.glob("*.md")) + list(args.out.glob("*.txt")):
        old.unlink()
    args.out.mkdir(parents=True, exist_ok=True)

    entries: list[dict] = []
    skipped: list[dict] = []

    for source in resolve_all():
        suffix = next((s for s in (".pdf", ".txt", ".md")
                       if source.url.endswith(s)), ".txt")
        dest = args.out / f"{source.stem}{suffix}"

        try:
            size = download(source.url, dest)
        except CorpusError as exc:
            skipped.append({"doc_id": source.stem, "reason": str(exc)})
            print(f"  !  {source.stem}: {exc}")
            continue

        text = extract_text(dest)
        try:
            document = build_document(source.stem, dest.name, source.url,
                                      source.doc_type, text)
        except CorpusError as exc:
            skipped.append({"doc_id": source.stem, "reason": str(exc)})
            dest.unlink(missing_ok=True)
            print(f"  -  {source.stem}: skipped")
            continue

        entries.append({
            "doc_id": document.doc_id,
            "filename": document.filename,
            "source_url": document.source_url,
            "doc_type": document.doc_type,
            "bytes": size,
            "extracted_chars": len(text),
            "stresses": source.stresses,
            "markers": [{"kind": m.kind, "needle": m.needle, "note": m.note}
                        for m in document.markers],
        })
        print(f"  +  {source.stem}: {size // 1024} KB, "
              f"{len(document.markers)} markers")
        time.sleep(0.2)

    MANIFEST.write_text(json.dumps({
        "documents": entries,
        "skipped": skipped,
        "shape": (
            "Many small documents rather than a few large ones, which is what an "
            "internal knowledge base actually contains. An earlier corpus built "
            "from SEC filings was dominated by four documents that produced more "
            "chunks than forty others combined, and measured how each platform "
            "copes with outliers instead of with the ordinary workload."
        ),
        "note": (
            "Probe markers are strings verified to occur exactly once in their "
            "document, so a later search for them is unambiguous. Documents "
            "yielding no unambiguous marker are skipped rather than scored on "
            "guesswork."
        ),
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    total = sum(len(e["markers"]) for e in entries)
    chars = sorted(e["extracted_chars"] for e in entries)
    print(f"\n=== {len(entries)} documents, {total} markers, "
          f"{len(skipped)} skipped ===")
    if chars:
        print(f"    text size: median {chars[len(chars) // 2] // 1024} KB, "
              f"max {chars[-1] // 1024} KB")
        print(f"    estimated chunks at 800 chars: {sum(chars) // 800}")
    return 0 if entries else 1


if __name__ == "__main__":
    raise SystemExit(main())
