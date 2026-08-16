"""Benchmark orchestration.

Runs one platform end to end and writes raw, per-item results. Aggregates are
computed later from those rows, so a published score can always be traced back
to the individual measurement that produced it — and recomputed by a reader who
disagrees with the weighting.

Failures are recorded, never silently dropped. A document that would not ingest
and a query that errored are both visible in the output, because a platform
that failed on half the corpus should not come out looking like one that
handled it.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .dockerctl import compose_container_ids, sample_resources
from .platform import NotSupported, PlatformError
from .scoring import score_parsing, score_retrieval
from .types import Document, ParsingScore, Query, QueryScore, ResourceSample


@dataclass
class DocumentOutcome:
    doc_id: str
    ingested: bool
    chunk_count: int = 0
    ingest_seconds: float = 0.0
    error: str = ""


@dataclass
class PlatformRun:
    """Everything one platform produced in one run."""

    platform: str
    version: str
    chunks_are_exact: bool = True
    documents: list[DocumentOutcome] = field(default_factory=list)
    parsing: list[ParsingScore] = field(default_factory=list)
    retrieval: list[QueryScore] = field(default_factory=list)
    latencies_ms: list[float] = field(default_factory=list)
    samples: list[ResourceSample] = field(default_factory=list)
    unmeasurable_reason: str = ""
    fatal_error: str = ""


class ResourceMonitor:
    """Samples a stack's footprint on a fixed interval while work happens.

    Idle numbers understate what a platform costs; the figure that matters is
    what it holds while ingesting, so sampling runs across the whole ingest.
    """

    def __init__(self, compose_dir: Path, interval_s: float = 5.0) -> None:
        self.compose_dir = compose_dir
        self.interval_s = interval_s
        self.samples: list[ResourceSample] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self) -> "ResourceMonitor":
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=30)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                ids = compose_container_ids(self.compose_dir)
                self.samples.append(sample_resources(ids))
            except Exception:
                pass  # a missed sample is not worth aborting a run over
            self._stop.wait(self.interval_s)


def _wait_for_quiet_embeddings(host: str = "http://localhost:11434",
                               settle_s: float = 20.0,
                               timeout_s: float = 900.0) -> None:
    """Block until a probe against the embedding service returns promptly.

    A slow probe means the service is still working through an ingestion
    backlog. Queries issued then would record queue depth as retrieval latency.
    """
    import urllib.request

    payload = json.dumps({"input": "readiness probe", "model": "bge-m3"}).encode()
    deadline = time.monotonic() + timeout_s

    while time.monotonic() < deadline:
        request = urllib.request.Request(
            f"{host}/v1/embeddings", data=payload,
            headers={"Content-Type": "application/json"}, method="POST")
        started = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                response.read()
        except Exception:
            time.sleep(5.0)
            continue

        if time.monotonic() - started < 1.0:
            time.sleep(settle_s)
            return
        time.sleep(5.0)


def run_platform(platform, documents: tuple[Document, ...],
                 corpus_dir: Path, queries: tuple[Query, ...],
                 configure, top_k: int = 5,
                 index_timeout_s: float = 1800.0) -> PlatformRun:
    """Drive one platform through the whole corpus and query set."""
    run = PlatformRun(
        platform=platform.name,
        version=getattr(platform, "version", "unknown"),
        chunks_are_exact=getattr(platform, "chunks_are_exact", True),
    )

    if not getattr(platform, "measurable", True):
        run.unmeasurable_reason = getattr(platform, "unmeasurable_reason", "")
        return run

    try:
        platform.bootstrap()
        configure()
        kb_id = platform.create_kb("kbbench")
    except (PlatformError, NotSupported, Exception) as exc:
        run.fatal_error = f"{type(exc).__name__}: {exc}"
        return run

    with ResourceMonitor(platform.compose_dir) as monitor:
        for document in documents:
            path = corpus_dir / document.filename
            if not path.exists():
                run.documents.append(DocumentOutcome(
                    doc_id=document.doc_id, ingested=False,
                    error="file missing from corpus directory"))
                continue

            started = time.monotonic()
            try:
                doc_id = platform.upload(kb_id, path)
                platform.wait_indexed(kb_id, doc_id, timeout_s=index_timeout_s)
            except Exception as exc:
                run.documents.append(DocumentOutcome(
                    doc_id=document.doc_id, ingested=False,
                    ingest_seconds=time.monotonic() - started,
                    error=f"{type(exc).__name__}: {exc}"))
                continue

            elapsed = time.monotonic() - started

            try:
                chunks = platform.get_chunks(kb_id, doc_id)
            except NotSupported as exc:
                run.documents.append(DocumentOutcome(
                    doc_id=document.doc_id, ingested=True,
                    ingest_seconds=elapsed, error=str(exc)))
                continue
            except Exception as exc:
                run.documents.append(DocumentOutcome(
                    doc_id=document.doc_id, ingested=True,
                    ingest_seconds=elapsed,
                    error=f"chunk read failed: {type(exc).__name__}: {exc}"))
                continue

            run.documents.append(DocumentOutcome(
                doc_id=document.doc_id, ingested=True,
                chunk_count=len(chunks), ingest_seconds=elapsed))
            run.parsing.append(score_parsing(platform.name, document, chunks))

        # Ingestion that timed out keeps embedding in the background, and a
        # query issued into that backlog measures the queue rather than the
        # platform. Waiting for the embedding service to fall idle first keeps
        # the latency figures about retrieval.
        _wait_for_quiet_embeddings()

        for query in queries:
            answer = platform.query(kb_id, query.query_id, query.question,
                                    top_k=top_k)
            if not answer.ok:
                run.retrieval.append(QueryScore(
                    platform=platform.name, query_id=query.query_id,
                    correct=False, method="deterministic",
                    detail=f"error: {answer.error}"))
                continue
            run.latencies_ms.append(answer.latency_ms)
            run.retrieval.append(
                score_retrieval(platform.name, query, answer.contexts))

    run.samples = list(monitor.samples)
    return run


def save_run(run: PlatformRun, results_dir: Path) -> Path:
    """Write one platform's raw rows, including everything that failed."""
    results_dir.mkdir(parents=True, exist_ok=True)
    path = results_dir / f"{run.platform}-run.json"

    payload = {
        "platform": run.platform,
        "version": run.version,
        "chunks_are_exact": run.chunks_are_exact,
        "unmeasurable_reason": run.unmeasurable_reason,
        "fatal_error": run.fatal_error,
        "documents": [asdict(d) for d in run.documents],
        "parsing": [
            {"doc_id": p.doc_id, "found": list(p.found), "missed": list(p.missed),
             "rate": round(p.rate, 4)}
            for p in run.parsing
        ],
        "retrieval": [
            {"query_id": q.query_id, "correct": q.correct, "detail": q.detail}
            for q in run.retrieval
        ],
        "latency_ms": {
            "count": len(run.latencies_ms),
            "p50": _percentile(run.latencies_ms, 50),
            "p95": _percentile(run.latencies_ms, 95),
        },
        "resource_samples": [
            {"at": round(s.at, 1), "mem_bytes": s.mem_bytes,
             "cpu_percent": s.cpu_percent, "containers": s.container_count}
            for s in run.samples
        ],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False),
                    encoding="utf-8")
    return path


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[index], 1)
