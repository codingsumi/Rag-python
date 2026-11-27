"""Retrieval-layer validation errors."""


class RetrievalError(Exception):
    """Base retrieval failure."""

    def __init__(self, message: str = "Retrieval failed") -> None:
        self.message = message
        super().__init__(message)


class InvalidQueryError(RetrievalError):
    """Query text failed validation."""


class InvalidSearchParamsError(RetrievalError):
    """top_k, threshold, or filters are invalid."""
