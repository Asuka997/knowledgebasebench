"""Dify adapter.

Driven through two surfaces, because Dify separates them: the console API for
administration (cookie session plus a CSRF header) and the Knowledge API for
dataset work (a `dataset-` bearer key minted through the console).

Deployment notes worth carrying into the published results:

* The compose file is not self-contained. It references nginx, squid and ssl
  material that live beside it, so downloading `docker-compose.yaml` alone
  produces a stack whose containers crash-loop on missing mounts.
* `docker compose down --volumes` does not reset Dify. State lives in
  host-mounted directories under `./volumes`, which named-volume removal leaves
  untouched, so a "clean" re-run silently inherits the previous run's database.
* `setup` accepts a plaintext password while `login` requires the same password
  base64-encoded. The two adjacent endpoints disagree and neither says so.
* No model providers ship with the product; each is a marketplace plugin, so a
  self-hosted install needs outbound access to Dify's marketplace before it can
  use any model at all.
* Installing a provider plugin does not invalidate the cached provider list.
  Every layer reports success while the console keeps returning an empty list
  until the cache is dropped.
"""

from __future__ import annotations

import base64
import json
import subprocess
import time
from pathlib import Path

from ..testaccount import EMAIL, PASSWORD
from ..httpjson import HttpError, JsonClient
from ..platform import PlatformError
from ..types import Answer, Chunk

PLATFORM = "dify"

CONSOLE = "/console/api"
KNOWLEDGE = "/v1"


class Dify:
    """One Dify deployment under test."""

    name = PLATFORM
    version = "1.16.1"

    def __init__(self, compose_dir: Path, base_url: str = "http://localhost",
                 email: str = EMAIL,
                 password: str = PASSWORD,
                 workspace: str = "kbbench") -> None:
        self.compose_dir = compose_dir
        self.base_url = base_url.rstrip("/")
        self.email = email
        self.password = password
        self.workspace = workspace

        self.console = JsonClient(self.base_url, timeout_s=180.0)
        self.knowledge = JsonClient(self.base_url, timeout_s=180.0)
        self.dataset_key = ""
        self._embed_model = ""
        self._embed_provider = ""
        # Indexing status is keyed by the upload batch, not the document, so the
        # mapping has to be kept from the upload response.
        self._batch_of: dict[str, str] = {}

    # ---------- credentials ----------

    def bootstrap(self) -> None:
        """Create the first account if needed, log in, and mint a dataset key."""
        state = self.console.get(f"{CONSOLE}/setup") or {}
        if state.get("step") != "finished":
            self.console.post(f"{CONSOLE}/setup", {
                "email": self.email,
                "name": self.workspace,
                "password": self.password,  # setup takes it plain
            })

        # Only the login route base64-decodes the password.
        self.console.post(f"{CONSOLE}/login", {
            "email": self.email,
            "password": base64.b64encode(self.password.encode()).decode(),
            "language": "en-US",
            "remember_me": True,
        })

        csrf = next((c.value for c in self.console.jar
                     if c.name == "csrf_token"), "")
        if not csrf:
            raise PlatformError(PLATFORM, "login set no csrf_token cookie")
        self.console = self.console.with_headers(**{"X-CSRF-Token": csrf})

        created = self.console.post(f"{CONSOLE}/datasets/api-keys", {})
        key = (created or {}).get("token") or ""
        if not key.startswith("dataset-"):
            raise PlatformError(PLATFORM,
                                f"unexpected dataset key response: {created!r}")
        self.dataset_key = key
        self.knowledge = JsonClient(self.base_url,
                                    {"Authorization": f"Bearer {key}"},
                                    timeout_s=180.0)

    # ---------- model wiring ----------

    def install_provider_plugins(self, slugs: tuple[str, ...],
                                 marketplace: str = "https://marketplace.dify.ai",
                                 timeout_s: float = 900.0) -> None:
        """Install provider plugins and wait until they are actually visible.

        The install task reporting success is not sufficient: the console keeps
        serving a cached provider list, so readiness is confirmed against the
        list itself rather than the task status.
        """
        market = JsonClient(marketplace, timeout_s=120.0)
        identifiers = []
        for slug in slugs:
            body = market.get(f"/api/v1/plugins/{slug}")
            plugin = ((body or {}).get("data") or {}).get("plugin") or {}
            identifier = plugin.get("latest_package_identifier")
            if not identifier:
                raise PlatformError(PLATFORM, f"marketplace has no package for {slug}")
            identifiers.append(identifier)

        self.console.post(
            f"{CONSOLE}/workspaces/current/plugin/install/marketplace",
            {"plugin_unique_identifiers": identifiers},
        )

        deadline = time.monotonic() + timeout_s
        flushed = False
        while time.monotonic() < deadline:
            if len(self._providers()) >= len(slugs):
                return

            # The provider list is cached and installing a plugin does not
            # invalidate that cache: the daemon reports the install finished,
            # both database tables carry the records, and the console still
            # returns an empty list. There is no API that clears it, so the
            # cache is dropped directly — once, and only after giving the
            # normal path a chance first.
            if not flushed and time.monotonic() > deadline - timeout_s + 60:
                self._flush_provider_cache()
                flushed = True

            time.sleep(10)

        raise PlatformError(
            PLATFORM,
            f"only {len(self._providers())} of {len(slugs)} providers became "
            f"visible even after dropping the cached provider list",
        )

    def _flush_provider_cache(self) -> None:
        """Drop Dify's cached provider list.

        Reaching into the platform's Redis is not something a benchmark should
        normally do. It is done here because the alternative is worse: without
        it the run reports a platform as broken when in fact the install
        succeeded and only the cache disagrees. The need for it is recorded as
        a finding rather than hidden.
        """
        subprocess.run(
            ["docker", "compose", "exec", "-T", "redis",
             "redis-cli", "-a", "difyai123456", "FLUSHALL"],
            cwd=str(self.compose_dir), capture_output=True, text=True,
            timeout=120, check=False,
        )

    def _providers(self) -> list[dict]:
        body = self.console.get(f"{CONSOLE}/workspaces/current/model-providers")
        return (body or {}).get("data") or []

    def configure_models(self, embed_provider: str, embed_model: str,
                         embed_base_url: str, chat_provider: str,
                         chat_api_key: str) -> None:
        """Supply credentials for both providers.

        The two providers take different shapes: one is configured once at the
        provider level, the other requires every model to be declared with its
        own endpoint.
        """
        self.console.post(
            f"{CONSOLE}/workspaces/current/model-providers/{chat_provider}/credentials",
            {"credentials": {"api_key": chat_api_key}},
        )

        self.console.post(
            f"{CONSOLE}/workspaces/current/model-providers/{embed_provider}"
            f"/models/credentials",
            {
                "model": embed_model,
                "model_type": "text-embedding",
                "credentials": {
                    "base_url": embed_base_url,
                    "mode": "chat",
                    "context_size": "8192",
                    "max_tokens": "8192",
                },
            },
        )

        self._embed_model = embed_model
        self._embed_provider = embed_provider

    # ---------- knowledge base ----------

    def create_kb(self, name: str) -> str:
        if not self._embed_model:
            raise PlatformError(PLATFORM, "configure_models must run before create_kb")

        # Dify rejects a duplicate name outright, so a re-run would fail on a
        # leftover from the previous one. Removing it first keeps runs
        # independent of each other.
        self._delete_kb_named(name)

        data = self.knowledge.post(f"{KNOWLEDGE}/datasets", {
            "name": name,
            "indexing_technique": "high_quality",
            "permission": "only_me",
            "embedding_model": self._embed_model,
            "embedding_model_provider": self._embed_provider,
        })
        kb_id = (data or {}).get("id")
        if not kb_id:
            raise PlatformError(PLATFORM, f"unexpected create_kb response: {data!r}")
        return str(kb_id)

    def _delete_kb_named(self, name: str) -> None:
        try:
            body = self.knowledge.get(f"{KNOWLEDGE}/datasets?page=1&limit=100")
        except HttpError:
            return

        for dataset in ((body or {}).get("data") or []):
            if dataset.get("name") != name:
                continue
            dataset_id = dataset.get("id")
            if not dataset_id:
                continue
            try:
                self.knowledge.request("DELETE", f"{KNOWLEDGE}/datasets/{dataset_id}")
            except HttpError:
                pass  # a leftover dataset is noisy, not fatal

    def upload(self, kb_id: str, path: Path, chunk_size: int = 800) -> str:
        process_rule = {
            "indexing_technique": "high_quality",
            "process_rule": {
                "mode": "custom",
                "rules": {
                    "pre_processing_rules": [
                        {"id": "remove_extra_spaces", "enabled": False},
                        {"id": "remove_urls_emails", "enabled": False},
                    ],
                    "segmentation": {"separator": "\n\n", "max_tokens": chunk_size},
                },
            },
        }
        data = self.knowledge.upload(
            f"{KNOWLEDGE}/datasets/{kb_id}/document/create-by-file",
            path,
            fields={"data": json.dumps(process_rule)},
        )
        document = (data or {}).get("document") or {}
        doc_id = document.get("id")
        if not doc_id:
            raise PlatformError(PLATFORM, f"upload returned no document id: {data!r}")

        batch = (data or {}).get("batch")
        if batch:
            self._batch_of[str(doc_id)] = str(batch)
        return str(doc_id)

    def wait_indexed(self, kb_id: str, doc_id: str, timeout_s: float = 1800.0) -> None:
        batch = self._batch_of.get(doc_id)
        if not batch:
            raise PlatformError(
                PLATFORM,
                f"no upload batch recorded for {doc_id}; indexing status is "
                f"addressed by batch rather than by document id",
            )

        deadline = time.monotonic() + timeout_s
        last = "unknown"

        while time.monotonic() < deadline:
            body = self.knowledge.get(
                f"{KNOWLEDGE}/datasets/{kb_id}/documents/{batch}/indexing-status"
            )
            rows = (body or {}).get("data") or []
            if rows:
                last = str(rows[0].get("indexing_status"))
                if last == "completed":
                    return
                if last == "error":
                    raise PlatformError(
                        PLATFORM,
                        f"indexing failed: {rows[0].get('error') or 'no detail'}")
            time.sleep(5.0)

        raise PlatformError(PLATFORM,
                            f"document {doc_id} stuck at {last!r} after {timeout_s}s")

    def get_chunks(self, kb_id: str, doc_id: str) -> tuple[Chunk, ...]:
        """Page until a page comes back empty, not until one comes back short.

        These APIs cap the page size below what is asked for, so stopping on a
        short page reads only the first page and under-reports every document
        with more chunks than the cap.
        """
        chunks: list[Chunk] = []
        page, limit = 1, 100
        guard = 500  # a stuck pager must not loop forever

        while page <= guard:
            body = self.knowledge.get(
                f"{KNOWLEDGE}/datasets/{kb_id}/documents/{doc_id}/segments"
                f"?page={page}&limit={limit}"
            )
            rows = (body or {}).get("data") or []
            if not rows:
                break
            for row in rows:
                chunks.append(Chunk(
                    doc_id=doc_id,
                    index=int(row.get("position") or len(chunks)),
                    text=str(row.get("content") or ""),
                ))
            page += 1

        return tuple(chunks)

    # ---------- retrieval ----------

    def query(self, kb_id: str, query_id: str, question: str,
              top_k: int = 5) -> Answer:
        """Run retrieval only, matching how the other platforms are measured."""
        started = time.monotonic()
        try:
            body = self.knowledge.post(f"{KNOWLEDGE}/datasets/{kb_id}/retrieve", {
                "query": question,
                "retrieval_model": {
                    "search_method": "semantic_search",
                    "reranking_enable": False,
                    "top_k": top_k,
                    "score_threshold_enabled": False,
                },
            })
        except HttpError as exc:
            return Answer(query_id=query_id, text="",
                          latency_ms=(time.monotonic() - started) * 1000,
                          error=str(exc))

        latency_ms = (time.monotonic() - started) * 1000
        records = (body or {}).get("records") or []
        contexts = tuple(
            str((r.get("segment") or {}).get("content") or "")
            for r in records[:top_k]
        )
        return Answer(query_id=query_id, text="\n\n".join(contexts),
                      latency_ms=latency_ms, contexts=contexts)
