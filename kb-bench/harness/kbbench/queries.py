"""Query set construction.

Ground truth never comes from a model. A fact is extracted from the source
document deterministically, and that exact string is what a platform must
retrieve. A language model is used only to phrase a natural question around
that fact — it never decides what the answer is and never judges a response,
so the benchmark cannot end up grading its own homework.

The distinction matters: if a model both wrote the answer and scored it, a
confident wrong answer would be marked correct. Here a wrong retrieval simply
fails a string search.
"""

from __future__ import annotations

import json
import re

from .httpjson import HttpError, JsonClient
from .types import Document, ProbeMarker, Query

PROMPT = """You are writing questions for a retrieval benchmark.

Below is an excerpt from a document, and one fact taken from it verbatim.

Write ONE natural question that a person searching this document might ask,
whose correct answer is exactly that fact. Requirements:
- The question must be answerable only from this document.
- Do NOT include the fact itself in the question.
- Do not mention "the document", "the excerpt", or "according to".
- Return only the question text, nothing else.

Excerpt:
---
{excerpt}
---

Fact: {fact}
"""


class QueryBuildError(RuntimeError):
    pass


def _excerpt_around(text: str, needle: str, window: int = 700) -> str:
    position = text.find(needle)
    if position < 0:
        raise QueryBuildError(f"fact {needle!r} is not in the supplied text")
    start = max(0, position - window // 2)
    return text[start:start + window]


def _clean_question(raw: str) -> str:
    question = raw.strip().strip('"').strip()
    question = re.sub(r"\s+", " ", question)
    # Models occasionally prefix an answer or a label despite the instruction.
    question = re.sub(r"^(question|q)\s*[:.-]\s*", "", question, flags=re.I)
    return question


class QuestionWriter:
    """Phrases questions around already-established facts."""

    def __init__(self, base_url: str, model: str, api_key: str) -> None:
        self.client = JsonClient(base_url.rstrip("/"),
                                 {"Authorization": f"Bearer {api_key}"},
                                 timeout_s=120.0)
        self.model = model

    def write(self, excerpt: str, fact: str) -> str:
        body = self.client.post("/chat/completions", {
            "model": self.model,
            "messages": [{"role": "user",
                          "content": PROMPT.format(excerpt=excerpt, fact=fact)}],
            "max_tokens": 120,
            "temperature": 0.3,
        })
        choices = (body or {}).get("choices") or []
        if not choices:
            raise QueryBuildError(f"no completion returned: {body!r}")
        content = (choices[0].get("message") or {}).get("content") or ""
        question = _clean_question(content)
        if len(question) < 12:
            raise QueryBuildError(f"question too short to be usable: {question!r}")
        if fact.lower() in question.lower():
            raise QueryBuildError("question leaks the fact it is asking for")
        return question


def build_queries(documents: dict[Document, str], writer: QuestionWriter,
                  per_document: int = 2,
                  multi_hop_pairs: int = 0) -> tuple[Query, ...]:
    """Turn document markers into questions with checkable answers.

    `documents` maps each Document to its extracted text, which is needed to
    give the writer enough context to phrase something answerable.
    """
    queries: list[Query] = []
    counter = 0

    for document, text in documents.items():
        usable = [m for m in document.markers if m.kind != "formula"]
        for marker in usable[:per_document]:
            counter += 1
            try:
                excerpt = _excerpt_around(text, marker.needle)
                question = writer.write(excerpt, marker.needle)
            except (QueryBuildError, HttpError):
                continue  # a document that resists phrasing simply contributes fewer

            queries.append(Query(
                query_id=f"q{counter:04d}",
                question=question,
                kind="factual",
                doc_ids=(document.doc_id,),
                accepted=(marker.needle,),
                deterministic=True,
                note=marker.note,
            ))

        # A multi-hop item asks for two facts that sit apart in the same
        # document, so a single lucky chunk cannot satisfy it.
        if multi_hop_pairs and len(usable) >= 2:
            first, second = usable[0], usable[1]
            counter += 1
            try:
                excerpt = _excerpt_around(text, first.needle, window=1400)
                question = writer.write(excerpt, f"{first.needle} and {second.needle}")
            except (QueryBuildError, HttpError):
                continue
            queries.append(Query(
                query_id=f"q{counter:04d}",
                question=question,
                kind="multi_hop",
                doc_ids=(document.doc_id,),
                accepted=(first.needle, second.needle),
                deterministic=True,
                note="both facts must appear in the retrieved context",
            ))

    return tuple(queries)


def save(queries: tuple[Query, ...], path) -> None:
    payload = [
        {
            "query_id": q.query_id,
            "question": q.question,
            "kind": q.kind,
            "doc_ids": list(q.doc_ids),
            "accepted": list(q.accepted),
            "deterministic": q.deterministic,
            "note": q.note,
        }
        for q in queries
    ]
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False),
                    encoding="utf-8")


def load(path) -> tuple[Query, ...]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return tuple(
        Query(
            query_id=row["query_id"],
            question=row["question"],
            kind=row["kind"],
            doc_ids=tuple(row["doc_ids"]),
            accepted=tuple(row["accepted"]),
            deterministic=row.get("deterministic", True),
            note=row.get("note", ""),
        )
        for row in rows
    )
