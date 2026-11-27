"""RAG / LLM-layer errors (no secrets or full document text in messages)."""


class RagError(Exception):
    """Base RAG answer-generation failure."""

    def __init__(self, message: str = "RAG generation failed") -> None:
        self.message = message
        super().__init__(message)


class InvalidQuestionError(RagError):
    """User question failed validation."""


class LLMConfigurationError(RagError):
    """LLM settings or credentials are missing / invalid."""


class LLMAuthenticationError(RagError):
    """Provider rejected the API key / credentials."""


class LLMRateLimitError(RagError):
    """Provider rate limit exceeded after retries."""


class LLMTimeoutError(RagError):
    """Provider request timed out after retries."""


class LLMProviderError(RagError):
    """Retryable or unexpected provider failure."""


class InvalidLLMResponseError(RagError):
    """Provider returned an unexpected or unparseable response."""


class ContextBuildError(RagError):
    """Context construction failed (budget / formatting)."""
