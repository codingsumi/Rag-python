"""Injectable embedding / LLM providers for routes and tests."""

from __future__ import annotations

from fastapi import Request

from app.core.config import Settings
from app.embeddings.base import EmbeddingProvider
from app.embeddings.service import create_embedding_provider
from app.rag.llm import OpenAILLMClient


def _app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_embedding_provider(request: Request) -> EmbeddingProvider:
    """Build the configured embedding provider from app settings."""
    return create_embedding_provider(_app_settings(request))


def get_llm_client(request: Request) -> OpenAILLMClient:
    """Build the configured chat LLM client from app settings."""
    return OpenAILLMClient(_app_settings(request))
