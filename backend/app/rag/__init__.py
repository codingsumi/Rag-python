"""RAG answer generation (retrieval + grounded LLM + citations)."""

from app.rag.context_builder import build_context, count_tokens
from app.rag.llm import OpenAILLMClient
from app.rag.models import Citation, RagAnswerResult, TokenUsage
from app.rag.prompts import SYSTEM_PROMPT_VERSION
from app.rag.service import NO_CONTEXT_ANSWER, generate_answer, resolve_citations

__all__ = [
    "NO_CONTEXT_ANSWER",
    "SYSTEM_PROMPT_VERSION",
    "Citation",
    "OpenAILLMClient",
    "RagAnswerResult",
    "TokenUsage",
    "build_context",
    "count_tokens",
    "generate_answer",
    "resolve_citations",
]
