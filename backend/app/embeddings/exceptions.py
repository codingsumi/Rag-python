"""Embedding-layer errors (no secrets or document text in messages)."""


class EmbeddingError(Exception):
    """Base embedding failure."""

    def __init__(self, message: str = "Embedding failed") -> None:
        self.message = message
        super().__init__(message)


class MissingAPIKeyError(EmbeddingError):
    """OpenAI API key is not configured."""


class EmbeddingAuthenticationError(EmbeddingError):
    """Provider rejected the API key / credentials."""


class EmbeddingRateLimitError(EmbeddingError):
    """Provider rate limit exceeded after retries."""


class EmbeddingTimeoutError(EmbeddingError):
    """Provider request timed out after retries."""


class EmbeddingTransientError(EmbeddingError):
    """Retryable provider failure exhausted retries."""


class InvalidEmbeddingResponseError(EmbeddingError):
    """Provider returned an unexpected or malformed embedding payload."""


class EmbeddingDimensionError(EmbeddingError):
    """Embedding vector length does not match configured dimensions."""


class EmptyChunkTextError(EmbeddingError):
    """Chunk text is empty or whitespace-only."""
