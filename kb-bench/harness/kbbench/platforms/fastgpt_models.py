"""Model activation for FastGPT.

FastGPT keeps a catalogue of a few hundred model definitions, all inactive by
default, separate from the gateway that actually reaches the provider. Both
halves must be set up before a knowledge base can be created:

  1. a channel on the bundled gateway, so requests can leave the box;
  2. an activated entry in FastGPT's own catalogue, so the model is selectable.

The update route accepts a partial body and returns success without persisting
it, so the whole definition is read back and returned under a `metadata` key.
"""

from __future__ import annotations

from ..httpjson import HttpError, JsonClient
from ..platform import PlatformError

PLATFORM = "fastgpt"


def catalogue(client: JsonClient) -> list[dict]:
    return (client.get("/api/core/ai/model/list") or {}).get("data") or []


def active_names(client: JsonClient) -> set[str]:
    return {str(m.get("model")) for m in catalogue(client) if m.get("isActive")}


def detail(client: JsonClient, model: str) -> dict:
    body = client.get(f"/api/core/ai/model/detail?model={model}")
    data = (body or {}).get("data") or {}
    if not data:
        raise PlatformError(PLATFORM, f"model {model!r} is not in the catalogue")
    return data


def activate(client: JsonClient, model: str) -> None:
    """Turn on one catalogue entry, verifying it actually took effect."""
    definition = {**detail(client, model), "isActive": True}
    try:
        client.post("/api/core/ai/model/update",
                    {"model": model, "metadata": definition})
    except HttpError as exc:
        raise PlatformError(PLATFORM,
                            f"activating {model!r} failed: {exc}") from exc

    if model not in active_names(client):
        raise PlatformError(
            PLATFORM,
            f"{model!r} still inactive after update; the route reports success "
            f"even when it does not persist, so this is checked explicitly",
        )
