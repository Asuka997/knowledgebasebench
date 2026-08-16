"""Run configuration.

Every value that could change a result lives here and is written into the run
manifest, so a published number can always be traced back to the settings that
produced it. Secrets are read from the environment and never recorded.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

BENCH_ROOT = Path(os.environ.get("KBBENCH_ROOT", "/opt/bench"))


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    """Immutable run settings. Use `with_overrides` rather than mutating."""

    bench_root: Path = BENCH_ROOT

    # Shared model endpoints. Identical for every platform under test.
    embed_base_url: str = "http://host.docker.internal:11434"
    embed_model: str = "bge-m3"
    embed_dims: int = 1024
    chat_base_url: str = "https://api.deepseek.com"
    chat_model: str = "deepseek-chat"

    # Ingestion and query behaviour.
    index_timeout_s: float = 1800.0
    query_timeout_s: float = 180.0
    resource_sample_interval_s: float = 5.0

    # Retrieval settings requested of every platform where it is configurable.
    # Recorded so that a platform which cannot honour them is visibly flagged
    # rather than silently compared against different settings.
    target_chunk_size: int = 800
    target_chunk_overlap: int = 100
    target_top_k: int = 5

    @property
    def corpus_dir(self) -> Path:
        return self.bench_root / "corpus"

    @property
    def results_dir(self) -> Path:
        return self.bench_root / "results"

    @property
    def platforms_dir(self) -> Path:
        return self.bench_root / "platforms"

    def with_overrides(self, **kwargs: object) -> "Settings":
        return replace(self, **kwargs)  # type: ignore[arg-type]


def chat_api_key() -> str:
    """Read the chat API key from the environment.

    Kept out of `Settings` so it cannot end up serialised into a manifest or a
    published result file.
    """
    key = os.environ.get("KBBENCH_CHAT_API_KEY", "").strip()
    if not key:
        raise ConfigError(
            "KBBENCH_CHAT_API_KEY is not set. Export it before running; it is "
            "deliberately not stored in any config file."
        )
    return key


def load() -> Settings:
    """Build settings from defaults plus environment overrides."""
    settings = Settings()

    overrides: dict[str, object] = {}
    if raw := os.environ.get("KBBENCH_EMBED_MODEL"):
        overrides["embed_model"] = raw.strip()
    if raw := os.environ.get("KBBENCH_CHAT_MODEL"):
        overrides["chat_model"] = raw.strip()
    if raw := os.environ.get("KBBENCH_CHAT_BASE_URL"):
        overrides["chat_base_url"] = raw.strip().rstrip("/")
    if raw := os.environ.get("KBBENCH_EMBED_BASE_URL"):
        overrides["embed_base_url"] = raw.strip().rstrip("/")

    if raw := os.environ.get("KBBENCH_TOP_K"):
        try:
            overrides["target_top_k"] = int(raw)
        except ValueError as exc:
            raise ConfigError(f"KBBENCH_TOP_K must be an integer, got {raw!r}") from exc

    settings = settings.with_overrides(**overrides)

    for path in (settings.corpus_dir, settings.results_dir, settings.platforms_dir):
        path.mkdir(parents=True, exist_ok=True)

    return settings
