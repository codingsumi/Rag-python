"""Embedding provider protocol — OpenAI today, swappable later."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class EmbeddingProvider(Protocol):
    """Generate dense vectors for ordered text inputs."""

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector per input text, preserving order."""

    async def aclose(self) -> None:
        """Release provider resources (HTTP client, etc.)."""
