#!/usr/bin/env python3
"""Check every corpus source before building anything.

A source that has moved or gone behind a block page would otherwise be
discovered halfway through a build, or worse, saved as an error page and
silently treated as a document. This fetches each one, reports its size and
whether a usable text layer comes out, and leaves the corpus untouched.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.corpus import CorpusError, download, extract_markers  # noqa: E402
from kbbench.sources import resolve_all  # noqa: E402


def text_of(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        result = subprocess.run(["pdftotext", "-layout", "-q", str(path), "-"],
                                capture_output=True, text=True, timeout=180,
                                check=False)
        return result.stdout
    return path.read_text(encoding="utf-8", errors="replace")


def main() -> int:
    ok, problems = [], []

    with tempfile.TemporaryDirectory() as tmp:
        for source in resolve_all():
            suffix = next((s for s in (".pdf", ".txt", ".md")
                           if source.url.endswith(s)), ".txt")
            dest = Path(tmp) / f"{source.stem}{suffix}"

            try:
                size = download(source.url, dest)
            except CorpusError as exc:
                problems.append((source.stem, f"fetch failed: {exc}"))
                print(f"  !!  {source.stem:<28} {exc}")
                continue

            text = text_of(dest)
            markers = extract_markers(text, source.doc_type)

            # An error page is small and yields nothing checkable; that is the
            # signature to catch here rather than after it is in the corpus.
            if len(text.strip()) < 500:
                problems.append((source.stem, f"only {len(text)} chars extracted"))
                print(f"  !!  {source.stem:<28} {size // 1024} KB but "
                      f"{len(text)} chars of text — likely a block page")
                continue
            if not markers:
                problems.append((source.stem, "no unambiguous markers"))
                print(f"  --  {source.stem:<28} {size // 1024} KB, "
                      f"{len(text) // 1024} KB text, NO MARKERS")
                continue

            ok.append((source, size, len(text), len(markers)))
            print(f"  ok  {source.stem:<28} {size // 1024:>4} KB  "
                  f"{len(text) // 1024:>3} KB text  {len(markers)} markers  "
                  f"[{source.doc_type}]")

    print(f"\n=== {len(ok)} usable, {len(problems)} unusable ===")
    if ok:
        sizes = sorted(s for _, _, s, _ in ok)
        print(f"    text size: median {sizes[len(sizes) // 2] // 1024} KB, "
              f"max {sizes[-1] // 1024} KB")
        print(f"    total markers: {sum(m for *_, m in ok)}")
        types: dict[str, int] = {}
        for source, *_ in ok:
            types[source.doc_type] = types.get(source.doc_type, 0) + 1
        print(f"    by type: {types}")

    return 0 if len(ok) >= 25 else 1


if __name__ == "__main__":
    raise SystemExit(main())
