"""RAGFlow adapter.

Two surfaces again: a console API under `/v1` for account and model setup, and
a documented HTTP API under `/api/v1` for dataset work, authenticated with a
token minted through the console.

Notes worth carrying into the published results:

* The login password is RSA-encrypted with a public key hard-coded in the web
  frontend, wrapping a base64 of the password — three different schemes across
  three platforms so far, none of them documented for API clients.
* Uploading a document does not start parsing. RAGFlow keeps ingestion as an
  explicit second call, so a client that only uploads will wait forever for
  chunks that were never going to be produced.
"""

from __future__ import annotations

import base64
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

from ..testaccount import EMAIL, PASSWORD
from ..httpjson import HttpError, JsonClient
from ..platform import PlatformError
from ..types import Answer, Chunk

PLATFORM = "ragflow"

# v0.26 flattened everything onto one prefix: modules under `restful_apis` are
# mounted at /api/v1 with no per-module segment, which is why paths documented
# for older releases (/v1/user/login) return 404 here.
CONSOLE = "/api/v1"
HTTP_API = "/api/v1"

# Hard-coded in RAGFlow's web frontend; the server holds the matching private
# key. Reproduced here so the adapter needs no browser to log in.
PUBLIC_KEY_B64 = (
    "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEArq9XTUSeYr2+N1h3Afl/z8Dse/2y"
    "D0ZGrKwx+EEEcdsBLca9Ynmx3nIB5obmLlSfmskLpBo0UACBmB5rEjBp2Q2f3AG3Hjd4B+gN"
    "CG6BDaawuDlgANIhGnaTLrIqWrrcm4EMzJOnAOI1fgzJRsOOUEfaS318Eq9OVO3apEyCCt0l"
    "OQK6PuksduOjVxtltDav+guVAA068NrPYmRNabVKRNLJpL8w4D44sfth5RvZ3q9t+6RTArpE"
    "tc5sh5ChzvqPOzKGMXW83C95TxmXqpbK6olN4RevSfVjEAgCydH6HN6OhtOQEcnrU97r9H0i"
    "ZOWwbw3pVrZiUkuRD1R56Wzs2wIDAQAB"
)


def encrypt_password(password: str) -> str:
    """Match the frontend: base64 the password, RSA-encrypt, base64 again."""
    pem = ("-----BEGIN PUBLIC KEY-----\n"
           + "\n".join(PUBLIC_KEY_B64[i:i + 64]
                       for i in range(0, len(PUBLIC_KEY_B64), 64))
           + "\n-----END PUBLIC KEY-----\n")
    key = serialization.load_pem_public_key(pem.encode())
    inner = base64.b64encode(password.encode()).decode()
    return base64.b64encode(key.encrypt(inner.encode(), padding.PKCS1v15())).decode()


class RAGFlow:
    """One RAGFlow deployment under test."""

    name = PLATFORM
    version = "0.26.4"

    def __init__(self, compose_dir: Path, base_url: str = "http://localhost",
                 email: str = EMAIL,
                 password: str = PASSWORD,
                 nickname: str = "kbbench") -> None:
        self.compose_dir = compose_dir
        self.base_url = base_url.rstrip("/")
        self.email = email
        self.password = password
        self.nickname = nickname

        self.console = JsonClient(self.base_url, timeout_s=180.0)
        self.api = JsonClient(self.base_url, timeout_s=180.0)
        self.api_key = ""
        self._embed_model = ""

    # ---------- credentials ----------

    def bootstrap(self) -> None:
        """Register if needed, log in, and mint an API token."""
        secret = encrypt_password(self.password)

        try:
            self.console.post(f"{CONSOLE}/users", {
                "email": self.email,
                "nickname": self.nickname,
                "password": secret,
            })
        except HttpError:
            pass  # already registered on a previous run

        login = self.console.post(f"{CONSOLE}/auth/login", {
            "email": self.email,
            "password": secret,
        })
        if (login or {}).get("code") not in (0, 200, None):
            raise PlatformError(PLATFORM, f"login rejected: {login!r}")

        # The session arrives as a cookie; some builds also echo a bearer token
        # in the body, so both are accepted and whichever exists is used.
        session = (login or {}).get("data") or {}
        token = ""
        if isinstance(session, dict):
            token = str(session.get("access_token") or session.get("token") or "")

        console = (self.console.with_headers(Authorization=token)
                   if token else self.console)
        created = console.post(f"{CONSOLE}/system/tokens", {})
        payload = (created or {}).get("data") or {}
        api_key = payload.get("token") if isinstance(payload, dict) else ""
        if not api_key:
            raise PlatformError(PLATFORM, f"could not mint API token: {created!r}")

        self.console = console
        self.api_key = api_key
        self.api = JsonClient(self.base_url,
                              {"Authorization": f"Bearer {api_key}"},
                              timeout_s=180.0)

    # ---------- model wiring ----------

    @staticmethod
    def _ok(body: object, what: str) -> dict:
        """Raise unless RAGFlow's own status code says the call succeeded.

        RAGFlow answers HTTP 200 with a small non-zero `code` on failure, so
        trusting the transport status alone would let a rejected call read as a
        success and carry a silent misconfiguration into the results.
        """
        if not isinstance(body, dict):
            raise PlatformError(PLATFORM, f"{what}: unexpected response {body!r}")
        code = body.get("code")
        if code not in (0, None, 200):
            raise PlatformError(PLATFORM,
                                f"{what}: code {code} — {body.get('message')}")
        return body

    def configure_models(self, embed_base_url: str, embed_model: str,
                         chat_base_url: str, chat_model: str,
                         chat_api_key: str) -> None:
        """Register both providers, then attach one model instance to each.

        v0.26 replaced the single add-a-model call with a two-step provider then
        instance flow; a provider must exist for the tenant before an instance
        can name it.
        """
        self._add_provider("Ollama")
        self._add_provider("OpenAI-API-Compatible")

        # model_type is a list here, not a string, and the server probes the
        # endpoint before accepting the instance.
        self._add_instance("Ollama", "kbbench-embed", "", embed_base_url,
                           [{"model_name": embed_model,
                             "model_type": ["embedding"],
                             "max_tokens": 8192}])
        self._add_instance("OpenAI-API-Compatible", "kbbench-chat", chat_api_key,
                           f"{chat_base_url.rstrip('/')}/v1",
                           [{"model_name": chat_model,
                             "model_type": ["chat"],
                             "max_tokens": 8192}])

        self._embed_model = f"{embed_model}@Ollama"

    def _add_provider(self, provider_name: str) -> None:
        try:
            body = self.console.request("PUT", f"{CONSOLE}/providers",
                                        payload={"provider_name": provider_name})
        except HttpError as exc:
            raise PlatformError(PLATFORM,
                                f"adding provider {provider_name!r}: {exc}") from exc
        if isinstance(body, dict) and body.get("code") not in (0, None, 200):
            message = str(body.get("message") or "")
            if "exist" not in message.lower():  # already added on a prior run
                raise PlatformError(
                    PLATFORM, f"adding provider {provider_name!r}: {message}")

    def _add_instance(self, provider: str, instance_name: str, api_key: str,
                      base_url: str, model_info: list[dict]) -> None:
        body = self.console.post(f"{CONSOLE}/providers/{provider}/instances", {
            "instance_name": instance_name,
            "api_key": api_key,
            "base_url": base_url,
            "region": "",
            "model_info": model_info,
        })
        if isinstance(body, dict) and body.get("code") not in (0, None, 200):
            message = str(body.get("message") or "")
            if "exist" not in message.lower():
                raise PlatformError(
                    PLATFORM, f"adding instance {instance_name!r}: {message}")

    # ---------- knowledge base ----------

    def create_kb(self, name: str) -> str:
        if not self._embed_model:
            raise PlatformError(PLATFORM, "configure_models must run before create_kb")

        self._delete_kb_named(name)
        data = self.api.post(f"{HTTP_API}/datasets", {
            "name": name,
            "embedding_model": self._embed_model,
            "chunk_method": "naive",
        })
        kb_id = ((data or {}).get("data") or {}).get("id")
        if not kb_id:
            raise PlatformError(PLATFORM, f"unexpected create_kb response: {data!r}")
        return str(kb_id)

    def _delete_kb_named(self, name: str) -> None:
        try:
            body = self.api.get(f"{HTTP_API}/datasets?page=1&page_size=100")
        except HttpError:
            return
        ids = [d.get("id") for d in ((body or {}).get("data") or [])
               if d.get("name") == name and d.get("id")]
        if ids:
            try:
                self.api.request("DELETE", f"{HTTP_API}/datasets", payload={"ids": ids})
            except HttpError:
                pass

    def upload(self, kb_id: str, path: Path, chunk_size: int = 800) -> str:
        data = self.api.upload(f"{HTTP_API}/datasets/{kb_id}/documents", path)
        rows = (data or {}).get("data") or []
        if not rows:
            raise PlatformError(PLATFORM, f"upload returned no document: {data!r}")
        doc_id = str(rows[0].get("id"))

        # Uploading only stores the file. Parsing is a separate call, and
        # without it the document sits at zero chunks indefinitely.
        self.api.post(f"{HTTP_API}/datasets/{kb_id}/chunks",
                      {"document_ids": [doc_id]})
        return doc_id

    def wait_indexed(self, kb_id: str, doc_id: str, timeout_s: float = 1800.0) -> None:
        deadline = time.monotonic() + timeout_s
        last = "unknown"

        while time.monotonic() < deadline:
            body = self.api.get(
                f"{HTTP_API}/datasets/{kb_id}/documents?id={doc_id}&page=1&page_size=1"
            )
            docs = ((body or {}).get("data") or {}).get("docs") or []
            if docs:
                last = str(docs[0].get("run", ""))
                progress = docs[0].get("progress", 0)
                if last in ("DONE", "3") or progress == 1:
                    return
                if last in ("FAIL", "4"):
                    raise PlatformError(
                        PLATFORM,
                        f"parsing failed: {docs[0].get('progress_msg') or 'no detail'}")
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
        page, page_size = 1, 100
        guard = 500  # a stuck pager must not loop forever

        while page <= guard:
            body = self.api.get(
                f"{HTTP_API}/datasets/{kb_id}/documents/{doc_id}/chunks"
                f"?page={page}&page_size={page_size}"
            )
            rows = ((body or {}).get("data") or {}).get("chunks") or []
            if not rows:
                break
            for row in rows:
                chunks.append(Chunk(
                    doc_id=doc_id,
                    index=len(chunks),
                    text=str(row.get("content") or row.get("content_with_weight") or ""),
                ))
            page += 1

        return tuple(chunks)

    # ---------- retrieval ----------

    def query(self, kb_id: str, query_id: str, question: str,
              top_k: int = 5) -> Answer:
        started = time.monotonic()
        try:
            body = self.api.post(f"{HTTP_API}/retrieval", {
                "question": question,
                "dataset_ids": [kb_id],
                "page": 1,
                "page_size": top_k,
                "similarity_threshold": 0.0,
                "vector_similarity_weight": 1.0,
                "keyword": False,
                "highlight": False,
            })
        except HttpError as exc:
            return Answer(query_id=query_id, text="",
                          latency_ms=(time.monotonic() - started) * 1000,
                          error=str(exc))

        latency_ms = (time.monotonic() - started) * 1000
        rows = ((body or {}).get("data") or {}).get("chunks") or []
        contexts = tuple(str(r.get("content") or "") for r in rows[:top_k])
        return Answer(query_id=query_id, text="\n\n".join(contexts),
                      latency_ms=latency_ms, contexts=contexts)
