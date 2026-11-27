"""OpenAI chat LLM client for grounded RAG (separate from embeddings)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    PermissionDeniedError,
    RateLimitError,
)

from app.core.config import Settings
from app.rag.exceptions import (
    InvalidLLMResponseError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from app.rag.models import LLMGroundedAnswer, TokenUsage
from app.rag.prompts import SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION, build_user_prompt

logger = logging.getLogger("app.rag")


class OpenAILLMClient:
    """Async chat completions with structured parse and bounded retries."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: AsyncOpenAI | None = None,
    ) -> None:
        api_key = (settings.openai_api_key or "").strip()
        if not api_key and client is None:
            raise LLMConfigurationError("OpenAI API key is not configured")

        self._model = settings.llm_model
        self._temperature = settings.llm_temperature
        self._timeout = settings.llm_timeout
        self._max_retries = settings.llm_max_retries
        self._owns_client = client is None
        self._client = client or AsyncOpenAI(
            api_key=api_key,
            timeout=self._timeout,
            max_retries=0,  # application-level backoff
        )

    @property
    def model(self) -> str:
        return self._model

    @property
    def prompt_version(self) -> str:
        return SYSTEM_PROMPT_VERSION

    async def generate_grounded_answer(
        self,
        *,
        question: str,
        context_text: str,
    ) -> tuple[LLMGroundedAnswer, TokenUsage | None, str | None]:
        """Call the chat model; return parsed answer, usage, finish_reason."""
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": build_user_prompt(
                    question=question,
                    context_text=context_text,
                ),
            },
        ]

        attempt = 0
        while True:
            try:
                response = await self._client.chat.completions.parse(
                    model=self._model,
                    messages=messages,
                    temperature=self._temperature,
                    response_format=LLMGroundedAnswer,
                )
                return self._parse_completion(response)
            except AuthenticationError as exc:
                raise LLMAuthenticationError(
                    "LLM provider authentication failed"
                ) from exc
            except (PermissionDeniedError, BadRequestError) as exc:
                raise InvalidLLMResponseError(
                    "LLM provider rejected the request"
                ) from exc
            except RateLimitError as exc:
                if attempt >= self._max_retries:
                    raise LLMRateLimitError("LLM provider rate limit exceeded") from exc
                await self._backoff(attempt)
                attempt += 1
            except APITimeoutError as exc:
                if attempt >= self._max_retries:
                    raise LLMTimeoutError("LLM provider request timed out") from exc
                await self._backoff(attempt)
                attempt += 1
            except (APIConnectionError, InternalServerError) as exc:
                if attempt >= self._max_retries:
                    raise LLMProviderError(
                        "LLM provider temporarily unavailable"
                    ) from exc
                await self._backoff(attempt)
                attempt += 1

    def _parse_completion(
        self,
        response: Any,
    ) -> tuple[LLMGroundedAnswer, TokenUsage | None, str | None]:
        choices = getattr(response, "choices", None)
        if not choices:
            raise InvalidLLMResponseError("LLM response missing choices")

        choice = choices[0]
        finish_reason = getattr(choice, "finish_reason", None)
        message = getattr(choice, "message", None)
        if message is None:
            raise InvalidLLMResponseError("LLM response missing message")

        refusal = getattr(message, "refusal", None)
        if refusal:
            raise InvalidLLMResponseError("LLM refused to produce an answer")

        parsed = getattr(message, "parsed", None)
        if parsed is None:
            # Fallback: try to validate raw content if parse failed soft.
            content = getattr(message, "content", None)
            if not content:
                raise InvalidLLMResponseError("LLM response missing structured answer")
            try:
                parsed = LLMGroundedAnswer.model_validate_json(content)
            except Exception as exc:
                raise InvalidLLMResponseError(
                    "LLM response could not be validated"
                ) from exc

        if not isinstance(parsed, LLMGroundedAnswer):
            try:
                parsed = LLMGroundedAnswer.model_validate(parsed)
            except Exception as exc:
                raise InvalidLLMResponseError(
                    "LLM response could not be validated"
                ) from exc

        usage = self._extract_usage(response)
        logger.info(
            "llm_completion model=%s finish_reason=%s prompt_version=%s",
            self._model,
            finish_reason,
            SYSTEM_PROMPT_VERSION,
        )
        return parsed, usage, finish_reason

    @staticmethod
    def _extract_usage(response: Any) -> TokenUsage | None:
        usage = getattr(response, "usage", None)
        if usage is None:
            return None
        return TokenUsage(
            prompt_tokens=getattr(usage, "prompt_tokens", None),
            completion_tokens=getattr(usage, "completion_tokens", None),
            total_tokens=getattr(usage, "total_tokens", None),
        )

    async def _backoff(self, attempt: int) -> None:
        delay = min(2**attempt, 8)
        logger.warning(
            "llm_retry attempt=%s delay_seconds=%s",
            attempt + 1,
            delay,
        )
        await asyncio.sleep(delay)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.close()
