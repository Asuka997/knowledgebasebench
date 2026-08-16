"""Value types shared across the benchmark.

Everything here is frozen. Results are produced once by a measurement step and
then only read, so no stage can quietly rewrite another stage's numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DeployResult:
    """How long a platform took to become usable, and what it cost to get there."""

    platform: str
    seconds_to_ready: float
    image_bytes: int
    container_count: int
    compose_services: tuple[str, ...]


@dataclass(frozen=True)
class Chunk:
    """One retrievable unit as the platform itself stored it.

    `text` is what the platform will actually match against at query time, which
    is what the parsing probes are checked against — not the raw source file.
    """

    doc_id: str
    index: int
    text: str


@dataclass(frozen=True)
class Answer:
    """A single query response, with whatever context the platform exposed."""

    query_id: str
    text: str
    latency_ms: float
    contexts: tuple[str, ...] = ()
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass(frozen=True)
class ResourceSample:
    """One point-in-time reading of a platform's footprint."""

    at: float
    mem_bytes: int
    cpu_percent: float
    container_count: int


@dataclass(frozen=True)
class ResourceProfile:
    """Aggregated footprint over a measurement window."""

    platform: str
    samples: tuple[ResourceSample, ...]

    @property
    def peak_mem_bytes(self) -> int:
        return max((s.mem_bytes for s in self.samples), default=0)

    @property
    def mean_mem_bytes(self) -> int:
        if not self.samples:
            return 0
        return int(sum(s.mem_bytes for s in self.samples) / len(self.samples))

    @property
    def peak_cpu_percent(self) -> float:
        return max((s.cpu_percent for s in self.samples), default=0.0)


@dataclass(frozen=True)
class ProbeMarker:
    """A known fact planted in a source document.

    Parsing fidelity is scored by checking whether these survive into the
    platform's own chunks. Deterministic on purpose: no model judges this.
    """

    kind: str  # "table_cell" | "formula" | "image_ref" | "scanned_text" | "body_text"
    needle: str
    note: str = ""


@dataclass(frozen=True)
class Document:
    """A corpus document plus the markers used to score its parsing."""

    doc_id: str
    filename: str
    source_url: str
    doc_type: str  # "scanned_pdf" | "financial_pdf" | "paper_pdf" | "docx" | "markdown" | "html"
    markers: tuple[ProbeMarker, ...] = ()


@dataclass(frozen=True)
class Query:
    """A benchmark question with a checkable ground truth.

    `accepted` holds the strings that a correct answer must contain. Ground
    truth comes from the source document, never from a model, which is what
    keeps the benchmark from grading its own homework.
    """

    query_id: str
    question: str
    kind: str  # "factual" | "aggregate" | "multi_hop"
    doc_ids: tuple[str, ...]
    accepted: tuple[str, ...] = ()
    deterministic: bool = True
    note: str = ""


@dataclass(frozen=True)
class ParsingScore:
    platform: str
    doc_id: str
    found: tuple[str, ...]
    missed: tuple[str, ...]

    @property
    def total(self) -> int:
        return len(self.found) + len(self.missed)

    @property
    def rate(self) -> float:
        return len(self.found) / self.total if self.total else 0.0


@dataclass(frozen=True)
class QueryScore:
    platform: str
    query_id: str
    correct: bool
    method: str  # "deterministic" | "judge"
    detail: str = ""


@dataclass(frozen=True)
class RunManifest:
    """Everything needed to reproduce a run, recorded alongside its results."""

    run_id: str
    started_at: str
    embed_model: str
    chat_model: str
    host_cpu_cores: int
    host_mem_bytes: int
    platform_versions: dict[str, str] = field(default_factory=dict)
