#!/usr/bin/env python3
"""Run the benchmark across every platform and write raw results.

Platforms are run one at a time. That is partly practical — several of them
claim the same ports — but mostly it is what makes the resource figures mean
anything: a stack measured while five others compete for the same host is
measuring the host, not the stack.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kbbench.platforms.anythingllm import AnythingLLM  # noqa: E402
from kbbench.platforms.dify import Dify  # noqa: E402
from kbbench.platforms.fastgpt import FastGPT  # noqa: E402
from kbbench.platforms.flowise import Flowise  # noqa: E402
from kbbench.platforms.openwebui import OpenWebUI  # noqa: E402
from kbbench.platforms.ragflow import RAGFlow  # noqa: E402
from kbbench.queries import load as load_queries  # noqa: E402
from kbbench.runner import run_platform, save_run  # noqa: E402
from kbbench.types import Document, ProbeMarker  # noqa: E402

BENCH = Path("/opt/bench")
CORPUS = BENCH / "corpus"
RESULTS = BENCH / "results"
PLATFORMS_DIR = BENCH / "platforms"

EMBED_URL = "http://kbbench-ollama:11434"
EMBED_MODEL = "bge-m3"
CHAT_BASE = "https://api.deepseek.com"
CHAT_MODEL = "deepseek-chat"


def _shared(chat_key: str) -> dict:
    return {"embed_base_url": EMBED_URL, "embed_model": EMBED_MODEL,
            "chat_base_url": CHAT_BASE, "chat_model": CHAT_MODEL,
            "chat_api_key": chat_key}


def make_platforms(chat_key: str) -> dict:
    """Build every adapter with its configure step already bound.

    Configuration differs enough between products that a single signature would
    hide real differences; binding it here keeps the runner uniform without
    pretending the platforms are.
    """
    fastgpt = FastGPT(compose_dir=PLATFORMS_DIR / "fastgpt")
    dify = Dify(compose_dir=PLATFORMS_DIR / "dify")
    ragflow = RAGFlow(compose_dir=PLATFORMS_DIR / "ragflow")
    anythingllm = AnythingLLM(compose_dir=PLATFORMS_DIR / "anythingllm")
    openwebui = OpenWebUI(compose_dir=PLATFORMS_DIR / "openwebui")
    flowise = Flowise(compose_dir=PLATFORMS_DIR / "flowise")

    return {
        "fastgpt": (fastgpt, lambda: fastgpt.configure_models(**_shared(chat_key))),
        # Dify ships with no model providers at all, so the plugins must be
        # installed before any credential can be supplied. On a clean volume
        # that step is mandatory rather than optional, and skipping it fails
        # later with a validation error that does not mention plugins.
        "dify": (dify, lambda: (
            dify.install_provider_plugins(
                ("langgenius/ollama", "langgenius/deepseek")),
            dify.configure_models(
                embed_provider="langgenius/ollama/ollama",
                embed_model=EMBED_MODEL, embed_base_url=EMBED_URL,
                chat_provider="langgenius/deepseek/deepseek",
                chat_api_key=chat_key),
        )),
        "ragflow": (ragflow, lambda: ragflow.configure_models(**_shared(chat_key))),
        "anythingllm": (anythingllm,
                        lambda: anythingllm.configure_models(**_shared(chat_key))),
        "openwebui": (openwebui,
                      lambda: openwebui.configure_models(**_shared(chat_key))),
        "flowise": (flowise, lambda: None),
    }


def load_documents() -> tuple[Document, ...]:
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    return tuple(
        Document(
            doc_id=row["doc_id"], filename=row["filename"],
            source_url=row["source_url"], doc_type=row["doc_type"],
            markers=tuple(ProbeMarker(kind=m["kind"], needle=m["needle"],
                                      note=m.get("note", ""))
                          for m in row["markers"]),
        )
        for row in manifest["documents"]
    )


def compose(platform: str, *args: str) -> None:
    subprocess.run(["docker", "compose", *args], cwd=str(PLATFORMS_DIR / platform),
                   capture_output=True, text=True, timeout=900, check=False)


def stop_all_except(keep: str, names: list[str]) -> None:
    for name in names:
        if name != keep:
            compose(name, "stop")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platforms", default="",
                        help="comma-separated subset; default is all")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--settle", type=int, default=45,
                        help="seconds to wait after starting a stack")
    parser.add_argument("--index-timeout", type=int, default=600,
                        help="per-document ingestion timeout; a document that "
                             "exceeds it is recorded as failed rather than "
                             "allowed to stall the whole run")
    args = parser.parse_args()

    chat_key = os.environ.get("KBBENCH_CHAT_API_KEY", "")
    if not chat_key:
        print("KBBENCH_CHAT_API_KEY is not set")
        return 1

    documents = load_documents()
    queries = load_queries(CORPUS / "queries.json")
    print(f"corpus: {len(documents)} documents, {len(queries)} queries\n")

    registry = make_platforms(chat_key)
    selected = [p.strip() for p in args.platforms.split(",") if p.strip()] \
        or list(registry)

    for name in selected:
        if name not in registry:
            print(f"!! unknown platform {name!r}, skipping")
            continue

        platform, configure = registry[name]
        print(f"=== {name} ===")
        stop_all_except(name, list(registry))
        compose(name, "up", "-d")
        time.sleep(args.settle)

        started = time.monotonic()
        run = run_platform(platform, documents, CORPUS, queries, configure,
                           top_k=args.top_k,
                           index_timeout_s=args.index_timeout)
        elapsed = time.monotonic() - started

        path = save_run(run, RESULTS)
        ingested = sum(1 for d in run.documents if d.ingested)
        correct = sum(1 for r in run.retrieval if r.correct)

        if run.unmeasurable_reason:
            print(f"  not measurable: {run.unmeasurable_reason[:90]}…")
        elif run.fatal_error:
            print(f"  FATAL: {run.fatal_error[:140]}")
        else:
            print(f"  ingested   {ingested}/{len(documents)} documents")
            print(f"  retrieval  {correct}/{len(run.retrieval)} queries correct")
            print(f"  elapsed    {elapsed / 60:.1f} min")
        print(f"  wrote      {path}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
