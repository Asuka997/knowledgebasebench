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
# exactly, so every pattern here is anchored on something a person would also
# recognise as a fact rather than as formatting.
#
# The set deliberately spans two document shapes. Financial and scientific
# documents carry long grouped figures and precise decimals; the small technical
# and policy documents that make up most of a real internal knowledge base carry
# almost none of those, and would otherwise be dropped for want of a checkable
# fact. Version strings, spec identifiers, configuration keys and dates are what
# people actually look up in those, which makes them the right thing to test.
_MONEY = re.compile(r"\b\d{1,3}(?:,\d{3}){2,}(?:\.\d+)?\b")
_PRECISE_DECIMAL = re.compile(r"\b\d+\.\d{3,}\b")
_LATEX = re.compile(r"\\(?:frac|sum|int|alpha|beta|sigma|theta|lambda)\b")
_RARE_CAPS = re.compile(r"\b[A-Z][a-z]+(?:-[A-Z0-9][a-z0-9]*){1,}\b")

_VERSION = re.compile(r"\bv?\d+\.\d+\.\d+(?:-[a-z0-9.]+)?\b")
_SPEC_ID = re.compile(r"\b(?:RFC\s?\d{3,5}|CVE-\d{4}-\d{4,7}|"
                      r"SP\s?800-\d{1,3}[A-Za-z]?(?:r\d)?|ISO\s?\d{4,5})\b")
_ISO_DATE = re.compile(r"\b20\d{2}-[01]\d-[0-3]\d\b")
_CONFIG_KEY = re.compile(r"`([a-zA-Z][a-zA-Z0-9_.:-]{7,48})`")
_QUANTITY = re.compile(r"\b\d{2,5}(?:Mi|Gi|MiB|GiB|ms|KB|MB)\b")


def extract_markers(text: str, doc_type: str, limit: int = 6) -> tuple[ProbeMarker, ...]:
    """Pick verifiable facts out of a document's extracted text.

    Deliberately conservative: a marker is only useful if a plain string search
    can confirm it, so anything ambiguous is skipped rather than guessed at.
    """
    markers: list[ProbeMarker] = []
    seen: set[str] = set()

    def add(kind: str, needle: str, note: str) -> None:
        candidate = needle.strip()
        if len(candidate) < 5 or candidate in seen:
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

    for match in _SPEC_ID.findall(text):
        add("identifier", match, "specification or advisory identifier")
    for match in _VERSION.findall(text):
        add("identifier", match, "version string")
    for match in _CONFIG_KEY.findall(text):
        add("code_token", match, "configuration key or symbol in code formatting")
    for match in _QUANTITY.findall(text):
        add("table_cell", match, "quantity with a unit, typically a setting")
    for match in _ISO_DATE.findall(text):
        add("body_text", match, "explicit date")
    for match in _RARE_CAPS.findall(text):
        add("body_text", match, "rare compound proper noun")

    # Prose carries none of the patterns above, and a policy or process page is
    # most of what an internal knowledge base holds. A distinctive phrase is the
    # right probe for it: if the phrase survives, that passage survived, which is
    # exactly what the parsing measurement is asking.
    if len(markers) < limit:
        for phrase in _distinctive_phrases(text):
            add("passage", phrase, "distinctive phrase from running prose")
            if len(markers) >= limit:
                break

    return tuple(markers[:limit])


# Common words carry no distinguishing power, so a phrase made only of them
# would match loosely and prove nothing.
_COMMON = frozenset("""
the a an and or but if then than that this these those of to in on at for with
from by as is are was were be been being it its it's you your we our they their
he she his her not no can will would should could may might must have has had do
does did which who whom what when where why how all any both each few more most
other some such only own same so too very just about into over after before
""".split())

_SENTENCE = re.compile(r"[^.!?\n]{40,240}[.!?]")
_WORD = re.compile(r"[A-Za-z][A-Za-z'-]+")


def _distinctive_phrases(text: str, want: int = 8) -> list[str]:
    """Pull phrases that occur exactly once and are specific enough to matter.

    Taken from the middle of sentences rather than the start, because opening
    words are often boilerplate shared across a document set, and a phrase that
    also appears in a sibling document would not tell us anything about this one.
    """
    found: list[str] = []

    for sentence in _SENTENCE.findall(text):
        cleaned = re.sub(r"\s+", " ", sentence).strip()
        # Skip anything that is really markup, a link or a code fragment.
        if any(ch in cleaned for ch in "|<>{}[]`") or "http" in cleaned:
            continue

        words = _WORD.findall(cleaned)
        if len(words) < 10:
            continue

        window = words[2:9]
        if sum(1 for w in window if w.lower() not in _COMMON) < 4:
            continue

        phrase = " ".join(window)
        if len(phrase) < 25 or text.count(phrase) != 1:
            continue

        found.append(phrase)
        if len(found) >= want:
            break

    return found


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
