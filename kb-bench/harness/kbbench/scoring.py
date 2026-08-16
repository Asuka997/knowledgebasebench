"""Deterministic scoring.

Both scored dimensions are string searches against what a platform actually
produced — the chunks it stored and the context it retrieved. No model is
consulted, so a score can be recomputed by anyone from the published raw data
and will come out the same.

Text is normalised before comparison because platforms legitimately differ in
whitespace and unicode punctuation handling. Normalisation is deliberately
narrow: it never removes digits, letters or separators that carry meaning, so
"1,234" and "1234" stay distinct.
"""

from __future__ import annotations

import re
import unicodedata

from .types import Chunk, Document, ParsingScore, Query, QueryScore

_WHITESPACE = re.compile(r"\s+")
# Platforms substitute typographic punctuation during extraction; folding these
# avoids scoring a parser down for a cosmetic difference.
_PUNCT_MAP = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "−": "-", " ": " ",
})


def normalise(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).translate(_PUNCT_MAP)
    return _WHITESPACE.sub(" ", folded).strip().lower()


def contains(haystack: str, needle: str) -> bool:
    return normalise(needle) in normalise(haystack)


def score_parsing(platform: str, document: Document,
                  chunks: tuple[Chunk, ...]) -> ParsingScore:
    """Check which planted facts survived into the platform's own chunks.

    Chunks are joined before searching because a marker may legitimately fall
    across a chunk boundary; splitting a fact is a chunking choice, not a
    parsing failure, and is measured separately by retrieval.
    """
    stored = "\n".join(c.text for c in chunks)
    found, missed = [], []
    for marker in document.markers:
        (found if contains(stored, marker.needle) else missed).append(marker.needle)
    return ParsingScore(platform=platform, doc_id=document.doc_id,
                        found=tuple(found), missed=tuple(missed))


def score_retrieval(platform: str, query: Query,
                    contexts: tuple[str, ...]) -> QueryScore:
    """A query is correct when every accepted fact appears in the retrieved context.

    Requiring all of them is what makes a multi-hop item meaningful: retrieving
    one relevant passage is not enough if the question needs two.
    """
    haystack = "\n".join(contexts)
    hits = [needle for needle in query.accepted if contains(haystack, needle)]
    correct = len(hits) == len(query.accepted) and bool(query.accepted)
    detail = f"{len(hits)}/{len(query.accepted)} facts present"
    return QueryScore(platform=platform, query_id=query.query_id,
                      correct=correct, method="deterministic", detail=detail)


def aggregate_parsing(scores: tuple[ParsingScore, ...]) -> dict[str, float]:
    """Per-platform survival rate across every marker in the corpus."""
    totals: dict[str, list[int]] = {}
    for score in scores:
        found, total = totals.setdefault(score.platform, [0, 0])
        totals[score.platform] = [found + len(score.found), total + score.total]
    return {platform: (found / total if total else 0.0)
            for platform, (found, total) in totals.items()}


def aggregate_retrieval(scores: tuple[QueryScore, ...]) -> dict[str, float]:
    totals: dict[str, list[int]] = {}
    for score in scores:
        correct, total = totals.setdefault(score.platform, [0, 0])
        totals[score.platform] = [correct + int(score.correct), total + 1]
    return {platform: (correct / total if total else 0.0)
            for platform, (correct, total) in totals.items()}
