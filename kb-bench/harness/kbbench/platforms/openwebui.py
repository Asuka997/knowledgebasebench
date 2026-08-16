"""Open WebUI adapter.

Open WebUI is primarily a chat front-end that grew retrieval features, so its
knowledge handling is thinner than the purpose-built platforms. It is included
because it turns up constantly in self-hosting discussions and buyers do
compare it against the others.

Notes worth carrying into the published results:

* The first account created is silently made an administrator, and signup is
  open by default, so whoever reaches the port first owns the instance.
* Embedding settings live in a global RAG configuration rather than per
  knowledge base, so every collection shares one model whether or not that
  suits it.
"""

from __future__ import annotations

import time
from pathlib import Path

from ..testaccount import EMAIL, PASSWORD
from ..httpjson import HttpError, JsonClient
from ..platform import PlatformError
from ..types import Answer, Chunk

PLATFORM = "openwebui"


class OpenWebUI:
    """One Open WebUI deployment under test."""

    name = PLATFORM
    version = "0.11.0"

    def __init__(self, compose_dir: Path,
                 base_url: str = "http://localhost:3200",
                 email: str = EMAIL,
                 password: str = PASSWORD,
                 display_name: str = "kbbench") -> None:
        self.compose_dir = compose_dir
        self.base_url = base_url.rstrip("/")
        self.email = email
        self.password = password
        self.display_name = display_name

        self.api = JsonClient(self.base_url, timeout_s=300.0)
        self.api_key = ""
        self._collection_of: dict[str, str] = {}
        self._file_ids: dict[str, str] = {}

    # ---------- credentials ----------

    def bootstrap(self) -> None:
        """Create the first account, which the server makes an administrator."""
        token = ""
        try:
            body = self.api.post("/api/v1/auths/signup", {
                "name": self.display_name,
                "email": self.email,
                "password": self.password,
            })
            token = str((body or {}).get("token") or "")
        except HttpError:
            body = self.api.post("/api/v1/auths/signin", {
                "email": self.email,
                "password": self.password,
            })
            token = str((body or {}).get("token") or "")

        if not token:
            raise PlatformError(PLATFORM, "no token returned from signup or signin")

        self.api_key = token
        self.api = JsonClient(self.base_url, {"Authorization": f"Bearer {token}"},
                              timeout_s=300.0)

    # ---------- model wiring ----------

    def configure_models(self, embed_base_url: str, embed_model: str,
                         chat_base_url: str, chat_model: str,
                         chat_api_key: str) -> None:
        """Set the global retrieval embedding config and the chat connection."""
        try:
            self.api.post("/api/v1/retrieval/config/update", {
                "RAG_EMBEDDING_ENGINE": "ollama",
                "RAG_EMBEDDING_MODEL": embed_model,
                "RAG_OLLAMA_BASE_URL": embed_base_url,
                "RAG_EMBEDDING_BATCH_SIZE": 8,
            })
        except HttpError as exc:
            raise PlatformError(
                PLATFORM, f"could not set retrieval config: {exc}") from exc

        try:
            self.api.post("/api/v1/configs/direct_connections", {
                "OPENAI_API_BASE_URLS": [f"{chat_base_url.rstrip('/')}/v1"],
                "OPENAI_API_KEYS": [chat_api_key],
                "ENABLE_OPENAI_API": True,
            })
        except HttpError:
            pass  # chat generation is not part of the scored path

        self._embed_model = embed_model

    # ---------- knowledge base ----------

    def create_kb(self, name: str) -> str:
        self._delete_kb_named(name)
        body = self.api.post("/api/v1/knowledge/create", {
            "name": name,
            "description": "kb-bench run",
        })
        kb_id = (body or {}).get("id")
        if not kb_id:
            raise PlatformError(PLATFORM, f"unexpected create_kb response: {body!r}")
        return str(kb_id)

    def _delete_kb_named(self, name: str) -> None:
        try:
            body = self.api.get("/api/v1/knowledge/list")
        except HttpError:
            return
        rows = body if isinstance(body, list) else []
        for row in rows:
            if row.get("name") == name and row.get("id"):
                try:
                    self.api.request("DELETE",
                                     f"/api/v1/knowledge/{row['id']}/delete")
                except HttpError:
                    pass

    def upload(self, kb_id: str, path: Path, chunk_size: int = 800) -> str:
        """Upload a file, wait for its text extraction, then attach it.

        Extraction is asynchronous, and attaching too early is rejected with a
        message about empty content rather than a retryable status, so the file
        is polled until its text exists.
        """
        body = self.api.upload("/api/v1/files/", path)
        file_id = (body or {}).get("id")
        if not file_id:
            raise PlatformError(PLATFORM, f"upload returned no file id: {body!r}")

        self._wait_extracted(str(file_id))
        self.api.post(f"/api/v1/knowledge/{kb_id}/file/add", {"file_id": file_id})
        self._file_ids[str(file_id)] = kb_id
        self._collection_of[str(file_id)] = kb_id
        return str(file_id)

    def _wait_extracted(self, file_id: str, timeout_s: float = 600.0) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                body = self.api.get(f"/api/v1/files/{file_id}")
            except HttpError:
                time.sleep(3.0)
                continue

            data = (body or {}).get("data") or {}
            content = str(data.get("content") or "")
            if content.strip():
                return
            time.sleep(3.0)

        raise PlatformError(
            PLATFORM,
            f"file {file_id} produced no extracted text within {timeout_s}s",
        )

    def wait_indexed(self, kb_id: str, doc_id: str, timeout_s: float = 1800.0) -> None:
        """Block until the collection answers a retrieval query.

        There is no ingestion status endpoint, so the only honest readiness
        signal is that a search against the collection returns something.
        """
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            probe = self.query(kb_id, "readiness", "summary", top_k=1)
            if probe.ok and probe.contexts:
                return
            time.sleep(5.0)
        raise PlatformError(PLATFORM,
                            f"collection {kb_id} not searchable after {timeout_s}s")

    #: Open WebUI exposes no route listing a document's stored chunks, so the
    #: parsing measurement is approximated by exhaustive retrieval.
    chunks_are_exact = False

    def get_chunks(self, kb_id: str, doc_id: str) -> tuple[Chunk, ...]:
        """Collect stored chunks by sweeping retrieval with a wide top-N."""
        seen: dict[str, Chunk] = {}
        for probe in ("summary", "revenue", "reference", "detail", "note"):
            answer = self.query(kb_id, "sweep", probe, top_k=50)
            for text in answer.contexts:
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
            body = self.api.post("/api/v1/retrieval/query/collection", {
                "collection_names": [kb_id],
                "query": question,
                "k": top_k,
            })
        except HttpError as exc:
            return Answer(query_id=query_id, text="",
                          latency_ms=(time.monotonic() - started) * 1000,
                          error=str(exc))

        latency_ms = (time.monotonic() - started) * 1000
        documents = (body or {}).get("documents") or []
        flat: list[str] = []
        for group in documents:
            if isinstance(group, list):
                flat.extend(str(item) for item in group)
            elif group:
                flat.append(str(group))

        contexts = tuple(flat[:top_k])
        return Answer(query_id=query_id, text="\n\n".join(contexts),
                      latency_ms=latency_ms, contexts=contexts)
