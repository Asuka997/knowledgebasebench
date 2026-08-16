#!/usr/bin/env python3
"""Assemble the test corpus and record what makes each document checkable.

Documents come from public, stable endpoints so the corpus can be rebuilt by
anyone. Nothing is authored for the test: synthetic files are too uniform to
separate one parser from another, and a reader cannot verify them.

Output is a manifest recording every source URL, the local filename and the
probe markers extracted from each document, so a later run uses exactly the
documents the published numbers were built from.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.corpus import (  # noqa: E402
    USER_AGENT, CorpusError, arxiv_pdf_url, build_document, download,
    fetch_arxiv_ids,
)

CORPUS_DIR = Path("/opt/bench/corpus")
MANIFEST = CORPUS_DIR / "manifest.json"

# Large, long-lived filers whose recent filings are dense with tables. Fixed so
# the corpus composition does not drift between runs for arbitrary reasons.
SEC_CIKS = (
    ("0000320193", "apple"),
    ("0000789019", "microsoft"),
    ("0001018724", "amazon"),
    ("0001652044", "alphabet"),
    ("0000200406", "jnj"),
    ("0000019617", "jpmorgan"),
    ("0000104169", "walmart"),
    ("0000034088", "exxon"),
    ("0000078003", "pfizer"),
    ("0000051143", "ibm"),
)

# Public forms and standards documents: fixed layouts, often generated rather
# than typeset, which stresses a parser differently from a research paper.
STATIC_PDFS = (
    ("https://www.irs.gov/pub/irs-pdf/f1040.pdf", "irs-f1040", "scanned_pdf"),
    ("https://www.irs.gov/pub/irs-pdf/i1040gi.pdf", "irs-i1040gi", "scanned_pdf"),
    ("https://www.irs.gov/pub/irs-pdf/f1099msc.pdf", "irs-f1099msc", "scanned_pdf"),
    ("https://www.irs.gov/pub/irs-pdf/fw9.pdf", "irs-fw9", "scanned_pdf"),
    ("https://www.irs.gov/pub/irs-pdf/f941.pdf", "irs-f941", "scanned_pdf"),
)


def extract_text(path: Path) -> str:
    """Pull a text layer out of a document for marker selection only.

    This text is never shown to a platform under test; it exists so the harness
    can choose facts it can later search for. Extraction quality here does not
    affect any score.
    """
    if path.suffix.lower() == ".pdf":
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", "-q", str(path), "-"],
                capture_output=True, text=True, timeout=180, check=False,
            )
            if result.stdout.strip():
                return result.stdout
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def fetch_sec_documents(limit: int) -> list[tuple[str, str, str]]:
    """Resolve recent filings for the fixed filer list.

    Returns (url, stem, doc_type) triples. SEC asks clients to identify
    themselves and to stay under ten requests a second; both are honoured.
    """
    found: list[tuple[str, str, str]] = []

    for cik, label in SEC_CIKS:
        if len(found) >= limit:
            break
        url = f"https://data.sec.gov/submissions/CIK{cik}.json"
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.load(response)
        except Exception as exc:
            print(f"  ! {label}: {type(exc).__name__} {exc}")
            continue

        recent = (payload.get("filings") or {}).get("recent") or {}
        forms = recent.get("form") or []
        accessions = recent.get("accessionNumber") or []
        documents = recent.get("primaryDocument") or []

        taken = 0
        for form, accession, document in zip(forms, accessions, documents):
            if form not in ("10-K", "10-Q") or not document.endswith(".htm"):
                continue
            plain = accession.replace("-", "")
            found.append((
                f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{plain}/{document}",
                f"sec-{label}-{form.lower().replace('-', '')}-{taken}",
                "financial_html",
            ))
            taken += 1
            if taken >= 2 or len(found) >= limit:
                break
        time.sleep(0.2)

    return found[:limit]


def rebuild_from_manifest(manifest_path: Path, out: Path) -> int:
    """Re-fetch exactly the documents a previous run used.

    Building fresh asks arXiv for its most recent papers, which means a later
    run gets a different corpus and its numbers are not comparable to the
    published ones. The manifest records every source URL precisely so the same
    corpus can be reconstructed; this is the mode that makes the published
    results reproducible rather than merely re-runnable.
    """
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rows = manifest.get("documents") or []
    out.mkdir(parents=True, exist_ok=True)

    missing = []
    for row in rows:
        dest = out / row["filename"]
        if dest.exists() and dest.stat().st_size > 0:
            print(f"  = {row['doc_id']} (already present)")
            continue
        try:
            size = download(row["source_url"], dest)
        except CorpusError as exc:
            missing.append({"doc_id": row["doc_id"], "reason": str(exc)})
            print(f"  ! {row['doc_id']}: {exc}")
            continue
        print(f"  + {row['doc_id']}: {size // 1024} KB")
        time.sleep(0.3)

    if missing:
        print(f"\n{len(missing)} document(s) could not be re-fetched. A source "
              f"that has moved or been withdrawn makes that document "
              f"unavailable; results computed without it are not comparable to "
              f"the published run, so this is reported rather than skipped.")
        return 1

    print(f"\n=== rebuilt {len(rows)} documents from the manifest ===")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arxiv", type=int, default=25)
    parser.add_argument("--sec", type=int, default=15)
    parser.add_argument("--out", type=Path, default=CORPUS_DIR)
    parser.add_argument("--from-manifest", type=Path, default=None,
                        help="re-fetch exactly the documents a previous run "
                             "used, instead of discovering new ones")
    args = parser.parse_args()

    if args.from_manifest:
        return rebuild_from_manifest(args.from_manifest, args.out)

    args.out.mkdir(parents=True, exist_ok=True)
    entries: list[dict] = []
    skipped: list[dict] = []

    print(f"=== arXiv ({args.arxiv}) ===")
    try:
        ids = fetch_arxiv_ids(args.arxiv)
    except CorpusError as exc:
        print(f"  ! {exc}")
        ids = []

    for arxiv_id in ids:
        stem = f"arxiv-{arxiv_id.replace('/', '-')}"
        dest = args.out / f"{stem}.pdf"
        url = arxiv_pdf_url(arxiv_id)
        try:
            size = download(url, dest)
        except CorpusError as exc:
            print(f"  ! {stem}: {exc}")
            continue

        text = extract_text(dest)
        try:
            document = build_document(stem, dest.name, url, "paper_pdf", text)
        except CorpusError as exc:
            skipped.append({"doc_id": stem, "reason": str(exc)})
            dest.unlink(missing_ok=True)
            print(f"  - {stem}: skipped ({len(text)} chars extracted)")
            continue

        entries.append(_as_row(document, size, len(text)))
        print(f"  + {stem}: {size // 1024} KB, {len(document.markers)} markers")
        time.sleep(0.5)  # arXiv asks for a slow crawl

    print(f"=== SEC ({args.sec}) ===")
    for url, stem, doc_type in fetch_sec_documents(args.sec):
        dest = args.out / f"{stem}.html"
        try:
            size = download(url, dest)
        except CorpusError as exc:
            print(f"  ! {stem}: {exc}")
            continue

        text = extract_text(dest)
        try:
            document = build_document(stem, dest.name, url, doc_type, text)
        except CorpusError as exc:
            skipped.append({"doc_id": stem, "reason": str(exc)})
            dest.unlink(missing_ok=True)
            print(f"  - {stem}: skipped")
            continue

        entries.append(_as_row(document, size, len(text)))
        print(f"  + {stem}: {size // 1024} KB, {len(document.markers)} markers")
        time.sleep(0.2)

    print("=== static forms ===")
    for url, stem, doc_type in STATIC_PDFS:
        dest = args.out / f"{stem}.pdf"
        try:
            size = download(url, dest)
        except CorpusError as exc:
            print(f"  ! {stem}: {exc}")
            continue

        text = extract_text(dest)
        try:
            document = build_document(stem, dest.name, url, doc_type, text)
        except CorpusError as exc:
            skipped.append({"doc_id": stem, "reason": str(exc)})
            dest.unlink(missing_ok=True)
            print(f"  - {stem}: skipped")
            continue

        entries.append(_as_row(document, size, len(text)))
        print(f"  + {stem}: {size // 1024} KB, {len(document.markers)} markers")

    MANIFEST.write_text(json.dumps({
        "documents": entries,
        "skipped": skipped,
        "note": (
            "Probe markers are strings extracted from each document and verified "
            "to occur exactly once, so a later search for them is unambiguous. "
            "Documents yielding no unambiguous marker are skipped rather than "
            "scored on guesswork."
        ),
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    total_markers = sum(len(e["markers"]) for e in entries)
    print(f"\n=== manifest: {len(entries)} documents, {total_markers} markers, "
          f"{len(skipped)} skipped ===")
    return 0 if entries else 1


def _as_row(document, size: int, text_chars: int) -> dict:
    return {
        "doc_id": document.doc_id,
        "filename": document.filename,
        "source_url": document.source_url,
        "doc_type": document.doc_type,
        "bytes": size,
        "extracted_chars": text_chars,
        "markers": [
            {"kind": m.kind, "needle": m.needle, "note": m.note}
            for m in document.markers
        ],
    }


if __name__ == "__main__":
    raise SystemExit(main())
