"""OpenAI chat LLM client for grounded RAG (separate from embeddings)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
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
from app.rag.models import LLMCitationIds, LLMGroundedAnswer, TokenUsage
from app.rag.prompts import (
    CITATION_SYSTEM_PROMPT,
    STREAM_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    SYSTEM_PROMPT_VERSION,
    build_citation_user_prompt,
    build_user_prompt,
)

logger = logging.getLogger("app.rag")


class OpenAILLMClient:
    """Async chat completions with structured parse, streaming, and retries."""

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

    async def stream_answer_text(
        self,
        *,
        question: str,
        context_text: str,
    ) -> AsyncIterator[tuple[str, Any]]:
        """Stream grounded answer text deltas, then a terminal ``done`` event.

        Yields:
            ``("token", text_delta)`` for each content delta.
            ``("done", answer, usage, finish_reason)`` once at the end.
        """
        messages = [
            {"role": "system", "content": STREAM_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": build_user_prompt(
                    question=question,
                    context_text=context_text,
                ),
            },
        ]

        # Retries apply only to opening the stream — never after tokens are sent.
        attempt = 0
        stream: Any = None
        while stream is None:
            try:
                stream = await self._client.chat.completions.create(
                    model=self._model,
                    messages=messages,
                    temperature=self._temperature,
                    stream=True,
                    stream_options={"include_usage": True},
                )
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

        parts: list[str] = []
        usage: TokenUsage | None = None
        finish_reason: str | None = None
        try:
            async for chunk in stream:
                chunk_usage = getattr(chunk, "usage", None)
                if chunk_usage is not None:
                    usage = self._extract_usage(chunk)
                choices = getattr(chunk, "choices", None) or []
                if not choices:
                    continue
                choice = choices[0]
                reason = getattr(choice, "finish_reason", None)
                if reason:
                    finish_reason = reason
                delta = getattr(choice, "delta", None)
                content = getattr(delta, "content", None) if delta else None
                if content:
                    parts.append(content)
                    yield ("token", content)
        except APITimeoutError as exc:
            raise LLMTimeoutError("LLM provider request timed out") from exc
        except (APIConnectionError, InternalServerError) as exc:
            raise LLMProviderError("LLM provider temporarily unavailable") from exc
        except RateLimitError as exc:
            raise LLMRateLimitError("LLM provider rate limit exceeded") from exc

        answer = "".join(parts).strip()
        if not answer:
            raise InvalidLLMResponseError("LLM stream produced empty answer")
        logger.info(
            "llm_stream_complete model=%s finish_reason=%s prompt_version=%s",
            self._model,
            finish_reason,
            SYSTEM_PROMPT_VERSION,
        )
        yield ("done", (answer, usage, finish_reason))

    async def extract_citation_ids(
        self,
        *,
        question: str,
        answer: str,
        context_text: str,
    ) -> list[str]:
        """Structured post-stream citation ID extraction (validated later)."""
        messages = [
            {"role": "system", "content": CITATION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": build_citation_user_prompt(
                    question=question,
                    answer=answer,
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
                    temperature=0.0,
                    response_format=LLMCitationIds,
                )
                parsed, _usage, _finish = self._parse_citation_completion(response)
                return list(parsed.citation_chunk_ids)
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

    def _parse_citation_completion(
        self,
        response: Any,
    ) -> tuple[LLMCitationIds, TokenUsage | None, str | None]:
        choices = getattr(response, "choices", None)
        if not choices:
            raise InvalidLLMResponseError("LLM response missing choices")
        choice = choices[0]
        finish_reason = getattr(choice, "finish_reason", None)
        message = getattr(choice, "message", None)
        if message is None:
            raise InvalidLLMResponseError("LLM response missing message")
        parsed = getattr(message, "parsed", None)
        if parsed is None:
            content = getattr(message, "content", None)
            if not content:
                raise InvalidLLMResponseError(
                    "LLM response missing structured citations"
                )
            try:
                parsed = LLMCitationIds.model_validate_json(content)
            except Exception as exc:
                raise InvalidLLMResponseError(
                    "LLM citation response could not be validated"
                ) from exc
        if not isinstance(parsed, LLMCitationIds):
            try:
                parsed = LLMCitationIds.model_validate(parsed)
            except Exception as exc:
                raise InvalidLLMResponseError(
                    "LLM citation response could not be validated"
                ) from exc
        return parsed, self._extract_usage(response), finish_reason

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
