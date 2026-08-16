"""Platform adapters.

Each module drives one product through its own public API. Adapters are
registered here by name so the runner can select platforms from the command
line without importing them individually.
"""

from __future__ import annotations

from .fastgpt import FastGPT

REGISTRY = {
    FastGPT.name: FastGPT,
}

__all__ = ["FastGPT", "REGISTRY"]
