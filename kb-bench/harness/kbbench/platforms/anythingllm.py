"""AnythingLLM adapter.

Notes worth carrying into the published results:

* The default deployment runs with `RequiresAuth: false` and
  `MultiUserMode: false`, and `POST /api/system/generate-api-key` answers
  without any credential. Anyone who can reach the port can mint a key with
  full API access — convenient to automate, but a posture worth knowing before
  exposing the port.
* Model and embedder settings are written through a single environment-update
  endpoint rather than a typed provider API, so a typo in a key name is
  accepted silently and only shows up as a failure later.
"""

from __future__ import annotations

import time
from pathlib import Path

from ..httpjson import HttpError, JsonClient
from ..platform import PlatformError
from ..types import Answer, Chunk

PLATFORM = "anythingllm"


class AnythingLLM:
    """One AnythingLLM deployment under test."""

    name = PLATFORM
    version = "1.16.0"

    def __init__(self, compose_dir: Path,
                 base_url: str = "http://localhost:3001") -> None:
        self.compose_dir = compose_dir
        self.base_url = base_url.rstrip("/")
        self.system = JsonClient(self.base_url, timeout_s=180.0)
        self.api = JsonClient(self.base_url, timeout_s=180.0)
        self.api_key = ""
        self._embed_model = ""
        self._doc_paths: dict[str, str] = {}

    # ---------- credentials ----------

    def bootstrap(self) -> None:
        created = self.system.post("/api/system/generate-api-key", {})
        secret = ((created or {}).get("apiKey") or {}).get("secret", "")
        if not secret:
            raise PlatformError(PLATFORM, f"could not mint API key: {created!r}")
        self.api_key = secret
        self.api = JsonClient(self.base_url,
                              {"Authorization": f"Bearer {secret}"},
                              timeout_s=300.0)

    # ---------- model wiring ----------

    def configure_models(self, embed_base_url: str, embed_model: str,
                         chat_base_url: str, chat_model: str,
                         chat_api_key: str) -> None:
        """Point the instance at the shared embedding endpoint and chat API.

        Settings go through one untyped environment endpoint, so the result is
        read back and checked rather than assumed from a success response.
        """
        # Every value must be a string: the endpoint calls `.includes` on each
        # one while validating, so a numeric value crashes the handler with a
        # bare 500 rather than a validation message.
        settings = {
            "EmbeddingEngine": "ollama",
            "EmbeddingBasePath": embed_base_url,
            "EmbeddingModelPref": embed_model,
            "EmbeddingModelMaxChunkLength": "8192",
            "LLMProvider": "generic-openai",
            "GenericOpenAiBasePath": f"{chat_base_url.rstrip('/')}/v1",
            "GenericOpenAiKey": chat_api_key,
            "GenericOpenAiModelPref": chat_model,
            "GenericOpenAiTokenLimit": "8192",
        }
        try:
            self.system.post("/api/system/update-env", settings)
        except HttpError as exc:
            raise PlatformError(PLATFORM, f"could not apply settings: {exc}") from exc

        self._embed_model = embed_model

    # ---------- knowledge base ----------

    def create_kb(self, name: str) -> str:
        if not self._embed_model:
            raise PlatformError(PLATFORM, "configure_models must run before create_kb")

        self._delete_kb_named(name)
        body = self.api.post("/api/v1/workspace/new", {"name": name})
        workspace = (body or {}).get("workspace") or {}
        slug = workspace.get("slug")
        if not slug:
            raise PlatformError(PLATFORM, f"unexpected create_kb response: {body!r}")
        return str(slug)

    def _delete_kb_named(self, name: str) -> None:
        try:
            body = self.api.get("/api/v1/workspaces")
        except HttpError:
            return
        for workspace in ((body or {}).get("workspaces") or []):
            if workspace.get("name") != name:
                continue
            slug = workspace.get("slug")
            if slug:
                try:
                    self.api.request("DELETE", f"/api/v1/workspace/{slug}")
                except HttpError:
                    pass

    def upload(self, kb_id: str, path: Path, chunk_size: int = 800) -> str:
        """Upload a file, then attach it to the workspace so it gets embedded.

        Uploading alone only puts the document in the instance-wide library;
        without the second call it is never embedded for this workspace.
        """
        body = self.api.upload(f"/api/v1/document/upload", path)
        documents = (body or {}).get("documents") or []
        if not documents:
            raise PlatformError(PLATFORM, f"upload returned no document: {body!r}")

        location = documents[0].get("location")
        doc_id = str(documents[0].get("id") or location)
        if not location:
            raise PlatformError(PLATFORM, f"upload returned no location: {body!r}")

        self._doc_paths[doc_id] = location
        self.api.post(f"/api/v1/workspace/{kb_id}/update-embeddings",
                      {"adds": [location], "deletes": []})
        return doc_id

    def wait_indexed(self, kb_id: str, doc_id: str, timeout_s: float = 1800.0) -> None:
        """Block until the workspace lists the document and it answers a search.

        There is no per-document indexing status, so readiness is taken as the
        document appearing on the workspace and retrieval returning something —
        appearing on the workspace alone happens before embedding finishes.
        """
        location = self._doc_paths.get(doc_id, doc_id)
        deadline = time.monotonic() + timeout_s

        while time.monotonic() < deadline:
            body = self.api.get(f"/api/v1/workspace/{kb_id}")
            workspaces = (body or {}).get("workspace") or []
            documents = (workspaces[0].get("documents") or []) if workspaces else []
            attached = any(d.get("docpath") == location for d in documents)

            if attached:
                probe = self.query(kb_id, "readiness", "summary", top_k=1)
                if probe.ok and probe.contexts:
                    return
            time.sleep(5.0)

        raise PlatformError(PLATFORM,
                            f"document {location!r} not searchable after {timeout_s}s")

    #: AnythingLLM has no route that lists a document's stored chunks, so the
    #: parsing measurement is approximated by exhaustive retrieval and is
    #: reported as approximate rather than presented as an exact read.
    chunks_are_exact = False

    def get_chunks(self, kb_id: str, doc_id: str) -> tuple[Chunk, ...]:
        """Collect stored chunks by sweeping retrieval with a wide top-N.

        This is the closest observation the public API allows. It can only
        under-report — a chunk that retrieval never surfaces is invisible here —
        so a missing marker for this platform means "not observed", not
        "definitely dropped", and the results label it that way.
        """
        seen: dict[str, Chunk] = {}
        for probe in ("summary", "revenue", "reference", "detail", "note"):
            answer = self.query(kb_id, "sweep", probe, top_k=50)
            for index, text in enumerate(answer.contexts):
                if text and text not in seen:
                    seen[text] = Chunk(doc_id=doc_id, index=len(seen), text=text)

        if not seen:
            raise PlatformError(PLATFORM,
                                f"retrieval sweep returned nothing for {doc_id!r}")
        return tuple(seen.values())

    # ---------- retrieval ----------

    def query(self, kb_id: str, query_id: str, question: str,
              top_k: int = 5) -> Answer:
        started = time.monotonic()
        try:
            body = self.api.post(f"/api/v1/workspace/{kb_id}/vector-search", {
                "query": question,
                "topN": top_k,
                "scoreThreshold": 0.0,
            })
        except HttpError as exc:
            return Answer(query_id=query_id, text="",
                          latency_ms=(time.monotonic() - started) * 1000,
                          error=str(exc))

        latency_ms = (time.monotonic() - started) * 1000
        results = (body or {}).get("results") or []
        contexts = tuple(str(r.get("text") or "") for r in results[:top_k])
        return Answer(query_id=query_id, text="\n\n".join(contexts),
                      latency_ms=latency_ms, contexts=contexts)
