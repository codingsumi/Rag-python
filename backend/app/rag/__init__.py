"""RAG answer generation (retrieval + grounded LLM + citations)."""

from app.rag.context_builder import build_context, count_tokens
from app.rag.llm import OpenAILLMClient
from app.rag.models import Citation, RagAnswerResult, RagStreamEvent, TokenUsage
from app.rag.prompts import SYSTEM_PROMPT_VERSION
from app.rag.service import (
    NO_CONTEXT_ANSWER,
    generate_answer,
    prepare_rag,
    resolve_citations,
    stream_answer,
)

__all__ = [
    "NO_CONTEXT_ANSWER",
    "SYSTEM_PROMPT_VERSION",
    "Citation",
    "OpenAILLMClient",
    "RagAnswerResult",
    "RagStreamEvent",
    "TokenUsage",
    "build_context",
    "count_tokens",
    "generate_answer",
    "prepare_rag",
    "resolve_citations",
    "stream_answer",
]
