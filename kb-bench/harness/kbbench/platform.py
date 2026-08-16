"""The contract every platform under test must satisfy.

Each platform is driven only through its own public HTTP API — the same surface
a real user would automate against. No database pokes, no UI scripting except
where a platform offers no other way to mint an API key, and that exception is
recorded in the adapter so readers can see where it was needed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from .types import Answer, Chunk, DeployResult


class PlatformError(RuntimeError):
    """Raised when a platform cannot complete a step the benchmark requires.

    Carries the platform name so a failure in one adapter is never mistaken for
    a failure of the harness itself.
    """

    def __init__(self, platform: str, message: str) -> None:
        super().__init__(f"[{platform}] {message}")
        self.platform = platform
        self.message = message


class NotSupported(PlatformError):
    """Raised when a platform genuinely lacks a capability.

    This is a result, not a bug: 'this platform does not expose its chunks' is
    itself a finding worth publishing, so it must be distinguishable from a
    transport error.
    """


@runtime_checkable
class Platform(Protocol):
    """One system under test.

    Implementations are stateful across a run: `bootstrap` establishes
    credentials that later calls reuse. They are not reused across runs — every
    run starts from a torn-down stack so nothing carries over.
    """

    name: str
    version: str
    compose_dir: Path
    base_url: str

    def deploy(self) -> DeployResult:
        """Bring the stack up and block until the platform answers requests."""
        ...

    def bootstrap(self) -> None:
        """Create the first admin account and obtain an API credential."""
        ...

    def configure_models(self, embed_base_url: str, embed_model: str,
                         chat_base_url: str, chat_model: str,
                         chat_api_key: str) -> None:
        """Point the platform at the shared embedding and chat endpoints.

        Every platform gets the same two models. Retrieval differences after
        this call are attributable to the platform, not to model choice.
        """
        ...

    def create_kb(self, name: str) -> str:
        """Create an empty knowledge base and return its identifier."""
        ...

    def upload(self, kb_id: str, path: Path) -> str:
        """Submit one document for ingestion and return its identifier."""
        ...

    def wait_indexed(self, kb_id: str, doc_id: str, timeout_s: float = 900.0) -> None:
        """Block until the document is fully embedded and searchable."""
        ...

    def get_chunks(self, kb_id: str, doc_id: str) -> tuple[Chunk, ...]:
        """Return the stored chunks for a document.

        Raise `NotSupported` if the platform does not expose them; the parsing
        score for that platform is then reported as unavailable rather than zero.
        """
        ...

    def query(self, kb_id: str, query_id: str, question: str) -> Answer:
        """Ask one question against the knowledge base and time the response."""
        ...

    def teardown(self) -> None:
        """Stop the stack and remove its volumes so the next run starts clean."""
        ...
