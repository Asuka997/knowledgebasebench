"""FastGPT adapter.

Driven entirely through the HTTP API using the system ROOT_KEY, so no browser
automation is needed anywhere in this platform's path.

Two deployment notes worth carrying into the published results:

* The official compose file ships `FE_DOMAIN` and the sandbox proxy URL as empty
  strings, and the app refuses to start until both are filled in. The failure
  surfaces as a generic environment-validation error rather than pointing at the
  file, and the guidance is a Chinese-language comment even in the repository's
  `global` variant.
* Models are not configured on FastGPT itself but on the bundled `aiproxy`
  gateway, which is a second service with its own auth token and its own
  Postgres instance.
* Obtaining a machine-usable credential takes three calls, and the password must
  be SHA-256 hashed by the caller before it is sent. The documented ROOT_KEY is
  not accepted by the dataset routes; a team API key has to be minted first.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from . import fastgpt_models
from ..httpjson import HttpError, JsonClient
from ..platform import NotSupported, PlatformError
from ..types import Answer, Chunk

PLATFORM = "fastgpt"


class FastGPT:
    """One FastGPT deployment under test."""

    name = PLATFORM
    version = "4.15.8"

    def __init__(self, compose_dir: Path, base_url: str = "http://localhost:3000",
                 aiproxy_url: str = "http://localhost:3005",
                 root_user: str = "root", root_password: str = "1234",
                 aiproxy_token: str = "token") -> None:
        self.compose_dir = compose_dir
        self.base_url = base_url.rstrip("/")
        self.root_user = root_user
        self.root_password = root_password
        self.api = JsonClient(self.base_url)
        self.aiproxy = JsonClient(aiproxy_url.rstrip("/"),
                                  {"Authorization": f"Bearer {aiproxy_token}"})
        self.api_key = ""
        self._embed_model = ""
        self._chat_model = ""

    # ---------- credentials ----------

    def bootstrap(self) -> None:
        """Log in as the seeded root account and mint an API key.

        Three round trips, because the login is guarded by a single-use
        anti-replay code and the password is expected pre-hashed. None of this
        needs a browser, which is why FastGPT is fully scriptable.
        """
        pre = self.api.get(
            f"/api/support/user/account/preLogin?username={self.root_user}"
        )
        code = ((pre or {}).get("data") or {}).get("code", "")
        if not code:
            raise PlatformError(PLATFORM, f"preLogin returned no code: {pre!r}")

        hashed = hashlib.sha256(self.root_password.encode()).hexdigest()
        try:
            login = self.api.post("/api/support/user/account/loginByPassword", {
                "username": self.root_user,
                "password": hashed,
                "code": code,
            })
        except HttpError as exc:
            raise PlatformError(PLATFORM, f"root login rejected: {exc}") from exc

        session = (login or {}).get("data") or {}
        token = session.get("token", "")
        if not token:
            raise PlatformError(PLATFORM, f"login returned no token: {login!r}")

        authed = self.api.with_headers(Authorization=f"Bearer {token}")
        created = authed.post("/api/support/openapi/create", {
            "name": "kbbench",
            "limit": {"maxUsagePoints": -1},
        })
        key = (created or {}).get("data")
        if not isinstance(key, str) or not key.startswith("fastgpt-"):
            raise PlatformError(PLATFORM, f"unexpected API key response: {created!r}")

        self.api_key = key
        self.api = JsonClient(self.base_url, {"Authorization": f"Bearer {key}"},
                              jar=self.api.jar)

    # ---------- model wiring ----------

    def _openai_channel_type(self) -> int:
        """Find the gateway's OpenAI-compatible channel type.

        Looked up rather than hard-coded: the numeric ids come from the
        gateway's own table and are free to change between versions.
        """
        metas = self.aiproxy.get("/api/channels/type_metas").get("data") or {}
        for key, meta in metas.items():
            if str(meta.get("name", "")).strip().lower() == "openai":
                return int(key)
        raise PlatformError(PLATFORM, "aiproxy exposes no 'openai' channel type")

    def configure_models(self, embed_base_url: str, embed_model: str,
                         chat_base_url: str, chat_model: str,
                         chat_api_key: str) -> None:
        """Register the shared embedding and chat endpoints on the gateway."""
        channel_type = self._openai_channel_type()

        # The embedding server needs no key, but the gateway requires the field.
        self._create_channel(channel_type, "kbbench-embeddings",
                             f"{embed_base_url.rstrip('/')}/v1",
                             "ollama", [embed_model])
        self._create_channel(channel_type, "kbbench-chat",
                             chat_base_url.rstrip("/"),
                             chat_api_key, [chat_model])

        # A channel only makes the model reachable. FastGPT keeps its own
        # catalogue, inactive by default, and a knowledge base cannot be created
        # until the entries there are switched on.
        for model in (embed_model, chat_model):
            fastgpt_models.activate(self.api, model)

        self._embed_model = embed_model
        self._chat_model = chat_model

    def _create_channel(self, channel_type: int, name: str, base_url: str,
                        key: str, models: list[str]) -> None:
        """Register a gateway channel, replacing any earlier one of that name.

        The gateway happily accepts duplicates, which would leave requests
        load-balancing across stale entries and make a re-run behave differently
        from a first run.
        """
        self._delete_channels_named(name)

        payload = {
            "type": channel_type,
            "name": name,
            "base_url": base_url,
            "key": key,
            "models": models,
            "model_mapping": {},
            "priority": 1,
            "status": 1,
        }
        try:
            self.aiproxy.post("/api/channel/", payload)
        except HttpError as exc:
            raise PlatformError(
                PLATFORM, f"could not register gateway channel {name!r}: {exc}"
            ) from exc

    def _delete_channels_named(self, name: str) -> None:
        try:
            body = self.aiproxy.get("/api/channels/?page=1&per_page=200")
        except HttpError:
            return

        channels = ((body or {}).get("data") or {}).get("channels") or []
        for channel in channels:
            if channel.get("name") != name:
                continue
            channel_id = channel.get("id")
            if channel_id is None:
                continue
            try:
                self.aiproxy.request("DELETE", f"/api/channel/{channel_id}")
            except HttpError:
                pass  # a leftover channel is noisy, not fatal

    # ---------- knowledge base ----------

    def create_kb(self, name: str) -> str:
        if not self._embed_model:
            raise PlatformError(PLATFORM, "configure_models must run before create_kb")

        payload = {
            "type": "dataset",
            "name": name,
            "intro": "kb-bench run",
            "avatar": "",  # required by the schema even when unused
            "vectorModel": self._embed_model,
            "agentModel": self._chat_model,
        }
        data = self.api.post("/api/core/dataset/create", payload)
        kb_id = data.get("data") if isinstance(data, dict) else None
        if not isinstance(kb_id, str) or not kb_id:
            raise PlatformError(PLATFORM, f"unexpected create_kb response: {data!r}")
        return kb_id

    def upload(self, kb_id: str, path: Path, chunk_size: int = 800) -> str:
        """Submit one file for ingestion, returning its collection id."""
        meta = {
            "datasetId": kb_id,
            "parentId": None,
            "trainingType": "chunk",
            "chunkSize": chunk_size,
            "chunkSplitter": "",
            "qaPrompt": "",
            "metadata": {},
        }
        data = self.api.upload(
            "/api/core/dataset/collection/create/localFile",
            path,
            fields={"data": json.dumps(meta)},
        )
        payload = (data or {}).get("data") or {}
        collection_id = payload.get("collectionId")
        if not collection_id:
            raise PlatformError(PLATFORM, f"upload returned no collectionId: {data!r}")
        return str(collection_id)

    def wait_indexed(self, kb_id: str, doc_id: str, timeout_s: float = 1800.0) -> None:
        """Block until the collection stops gaining chunks.

        FastGPT exposes no explicit 'training finished' flag on this route, so
        readiness is inferred from the chunk count going stable while non-zero.
        """
        deadline = time.monotonic() + timeout_s
        last_count = -1
        stable_for = 0

        while time.monotonic() < deadline:
            count = self._chunk_count(doc_id)
            if count > 0 and count == last_count:
                stable_for += 1
                if stable_for >= 3:
                    return
            else:
                stable_for = 0
            last_count = count
            time.sleep(5.0)

        raise PlatformError(
            PLATFORM,
            f"collection {doc_id} still not stable after {timeout_s}s "
            f"(last chunk count {last_count})",
        )

    def _chunk_count(self, collection_id: str) -> int:
        data = self.api.post("/api/core/dataset/data/v2/list",
                             {"offset": 0, "pageSize": 1,
                              "collectionId": collection_id, "searchText": ""})
        payload = (data or {}).get("data") or {}
        total = payload.get("total")
        return int(total) if isinstance(total, int) else 0

    def get_chunks(self, kb_id: str, doc_id: str) -> tuple[Chunk, ...]:
        """Page through every stored chunk for one collection.

        Paging continues until a page comes back empty, not until a page comes
        back short. The API silently caps the page size below what is asked
        for, so treating a short page as the last one stops after the first and
        under-reports every document with more chunks than the cap — which
        would quietly depress the parsing score.
        """
        chunks: list[Chunk] = []
        offset, page_size = 0, 100
        expected: int | None = None

        while True:
            data = self.api.post("/api/core/dataset/data/v2/list",
                                 {"offset": offset, "pageSize": page_size,
                                  "collectionId": doc_id, "searchText": ""})
            payload = (data or {}).get("data") or {}
            rows = payload.get("list") or payload.get("data") or []
            if expected is None and isinstance(payload.get("total"), int):
                expected = payload["total"]
            if not rows:
                break

            for row in rows:
                question = str(row.get("q") or "")
                answer = str(row.get("a") or "")
                text = f"{question}\n{answer}".strip()
                chunks.append(Chunk(doc_id=doc_id,
                                    index=int(row.get("chunkIndex") or len(chunks)),
                                    text=text))

            offset += len(rows)
            if expected is not None and len(chunks) >= expected:
                break

        return tuple(chunks)

    # ---------- retrieval ----------

    def query(self, kb_id: str, query_id: str, question: str,
              top_k: int = 5) -> Answer:
        """Run retrieval only.

        Scoring retrieval at the retrieval layer keeps generation variance out
        of the measurement entirely; end-to-end answering is a separate metric.
        """
        started = time.monotonic()
        try:
            data = self.api.post("/api/core/dataset/searchTest", {
                "datasetId": kb_id,
                "text": question,
                "limit": top_k * 1000,
                "similarity": 0,
                "searchMode": "embedding",
                "usingReRank": False,
            })
        except HttpError as exc:
            return Answer(query_id=query_id, text="",
                          latency_ms=(time.monotonic() - started) * 1000,
                          error=str(exc))

        latency_ms = (time.monotonic() - started) * 1000
        payload = (data or {}).get("data") or {}
        rows = payload.get("list") or payload.get("searchRes") or []
        contexts = tuple(
            f"{r.get('q', '')}\n{r.get('a', '')}".strip()
            for r in rows[:top_k]
        )
        return Answer(query_id=query_id, text="\n\n".join(contexts),
                      latency_ms=latency_ms, contexts=contexts)

    def get_answer(self, app_id: str, query_id: str, question: str) -> Answer:
        raise NotSupported(
            PLATFORM,
            "end-to-end answering requires a configured app; retrieval is "
            "measured through searchTest instead",
        )
