"""Test corpus construction.

Documents are pulled from public, stable sources so anyone can rebuild the
exact same corpus and re-run the benchmark. Nothing here is authored for the
test: synthetic documents are too regular to separate one parser from another,
and a reader cannot verify them.

Probe markers — the facts whose survival through parsing is scored — are
extracted from each document deterministically. No model chooses them, and no
model is asked later whether they are present; the check is a string search
against the chunks the platform itself stored.
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

from .httpjson import HttpError, JsonClient
from .types import Document, ProbeMarker

# A polite, identifiable agent: several of these sources reject anonymous
# clients, and SEC in particular requires a contactable identity.
USER_AGENT = "kb-bench/0.1 (benchmark harness; contact: bench@kbbench.local)"


@dataclass(frozen=True)
class SourceSpec:
    """Where a slice of the corpus comes from and what it is meant to stress."""

    key: str
    doc_type: str
    count: int
    stresses: str


CORPUS_PLAN: tuple[SourceSpec, ...] = (
    SourceSpec("arxiv", "paper_pdf", 15,
               "LaTeX formulas, multi-column layout, figures, reference tables"),
    SourceSpec("sec", "financial_pdf", 15,
               "dense financial tables, footnotes, numeric precision"),
    SourceSpec("govforms", "scanned_pdf", 10,
               "form layouts and scanned pages requiring OCR"),
    SourceSpec("gutenberg", "markdown", 5,
               "long-form prose without structure to lean on"),
    SourceSpec("html", "html", 5,
               "navigation chrome that should not end up in chunks"),
)


class CorpusError(RuntimeError):
    pass


def fetch_arxiv_ids(count: int, query: str = "cat:cs.IR") -> list[str]:
    """List arXiv IDs from the public export API.

    Fixed query and ordering so the same call reproduces the same list for a
    given point in time; the resolved IDs are recorded in the manifest so later
    runs use exactly the documents the published results were built from.
    """
    client = JsonClient("https://export.arxiv.org", {"User-Agent": USER_AGENT})
    params = urllib.parse.urlencode({
        "search_query": query,
        "start": 0,
        "max_results": count,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    })
    raw = client.get(f"/api/query?{params}")
    if not isinstance(raw, str):
        raise CorpusError(f"unexpected arXiv response type: {type(raw).__name__}")

    ids = re.findall(r"<id>https?://arxiv\.org/abs/([^<]+)</id>", raw)
    if not ids:
        raise CorpusError("arXiv returned no entries")
    return ids[:count]


def arxiv_pdf_url(arxiv_id: str) -> str:
    return f"https://arxiv.org/pdf/{arxiv_id}"


def download(url: str, dest: Path, timeout_s: float = 120.0) -> int:
    """Fetch one document, returning its size in bytes."""
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            payload = response.read()
    except Exception as exc:
        raise CorpusError(f"could not fetch {url}: {exc}") from exc

    if not payload:
        raise CorpusError(f"empty response from {url}")

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(payload)
    return len(payload)


# ---------- probe extraction ----------

# Markers must be things a parser can plausibly lose and a search can find
# exactly. Long decimal figures, formula fragments and rare capitalised terms
# all qualify; short or common tokens do not, because a match would prove
# nothing.
_MONEY = re.compile(r"\b\d{1,3}(?:,\d{3}){2,}(?:\.\d+)?\b")
_PRECISE_DECIMAL = re.compile(r"\b\d+\.\d{3,}\b")
_LATEX = re.compile(r"\\(?:frac|sum|int|alpha|beta|sigma|theta|lambda)\b")
_RARE_CAPS = re.compile(r"\b[A-Z][a-z]+(?:-[A-Z0-9][a-z0-9]*){1,}\b")


def extract_markers(text: str, doc_type: str, limit: int = 6) -> tuple[ProbeMarker, ...]:
    """Pick verifiable facts out of a document's extracted text.

    Deliberately conservative: a marker is only useful if a plain string search
    can confirm it, so anything ambiguous is skipped rather than guessed at.
    """
    markers: list[ProbeMarker] = []
    seen: set[str] = set()

    def add(kind: str, needle: str, note: str) -> None:
        candidate = needle.strip()
        if len(candidate) < 6 or candidate in seen:
            return
        # A marker that appears many times proves nothing about a specific
        # region of the document surviving.
        if text.count(candidate) != 1:
            return
        seen.add(candidate)
        markers.append(ProbeMarker(kind=kind, needle=candidate, note=note))

    for match in _MONEY.findall(text):
        add("table_cell", match, "long grouped figure, typically inside a table")
    for match in _PRECISE_DECIMAL.findall(text):
        add("table_cell", match, "high-precision decimal")
    if _LATEX.search(text):
        for match in re.findall(r"\$[^$\n]{8,60}\$", text)[:3]:
            add("formula", match, "inline mathematics")
    for match in _RARE_CAPS.findall(text):
        add("body_text", match, "rare compound proper noun")

    return tuple(markers[:limit])


def build_document(doc_id: str, filename: str, source_url: str, doc_type: str,
                   text: str) -> Document:
    markers = extract_markers(text, doc_type)
    if not markers:
        raise CorpusError(
            f"{doc_id}: no unambiguous probe markers found; the document would "
            f"contribute nothing checkable and is left out rather than scored "
            f"on guesswork"
        )
    return Document(doc_id=doc_id, filename=filename, source_url=source_url,
                    doc_type=doc_type, markers=markers)
