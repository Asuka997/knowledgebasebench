"""Flowise adapter — deployment measurements only.

Flowise is included because it appears constantly in self-hosting comparisons,
but two findings stop it short of a full run, and both are results rather than
obstacles to work around:

1. The current published image does not start. `flowiseai/flowise:3.1.4`, also
   tagged `latest` at time of testing, crashes during startup with
   `TypeError: this.db.exec is not a function` on a clean container using the
   project's own quickstart command — no volumes, no custom configuration.
   3.0.6 and 2.2.8 both start normally, so 3.0.6 is what gets deployed here.

2. The open-source build's API cannot be authenticated without a browser.
   `/api/v1/document-store/*` requires an API key; `/api/v1/apikey` requires an
   API key to read; HTTP basic auth with `FLOWISE_USERNAME`/`FLOWISE_PASSWORD`
   is rejected by the API routes; and `POST /api/v1/account/basic-auth` reports
   success without issuing a session the API accepts. Keys are creatable only
   through the web UI.

Deployment figures are still measured and reported. Parsing and retrieval are
reported as unavailable with the reason attached, rather than as zeros — a
platform that could not be driven is not the same as one that scored badly.
"""

from __future__ import annotations

from pathlib import Path

from ..platform import NotSupported
from ..types import Answer, Chunk

PLATFORM = "flowise"

REASON = (
    "the open-source build exposes no way to obtain an API credential without "
    "using the browser UI: the document-store routes require an API key, the "
    "key-listing route requires one already, basic auth is rejected by the API "
    "routes, and the basic-auth endpoint returns success without a session the "
    "API accepts"
)


class Flowise:
    """One Flowise deployment. Deployment metrics only; see module docstring."""

    name = PLATFORM
    version = "3.0.6"
    #: Recorded so the published results can state plainly which release was
    #: measured and which one is broken.
    current_release = "3.1.4"
    current_release_starts = False
    measurable = False
    unmeasurable_reason = REASON

    def __init__(self, compose_dir: Path,
                 base_url: str = "http://localhost:3100") -> None:
        self.compose_dir = compose_dir
        self.base_url = base_url.rstrip("/")
        self.api_key = ""

    def bootstrap(self) -> None:
        raise NotSupported(PLATFORM, REASON)

    def configure_models(self, *args: object, **kwargs: object) -> None:
        raise NotSupported(PLATFORM, REASON)

    def create_kb(self, name: str) -> str:
        raise NotSupported(PLATFORM, REASON)

    def upload(self, kb_id: str, path: Path, chunk_size: int = 800) -> str:
        raise NotSupported(PLATFORM, REASON)

    def wait_indexed(self, kb_id: str, doc_id: str,
                     timeout_s: float = 1800.0) -> None:
        raise NotSupported(PLATFORM, REASON)

    def get_chunks(self, kb_id: str, doc_id: str) -> tuple[Chunk, ...]:
        raise NotSupported(PLATFORM, REASON)

    def query(self, kb_id: str, query_id: str, question: str,
              top_k: int = 5) -> Answer:
        raise NotSupported(PLATFORM, REASON)
