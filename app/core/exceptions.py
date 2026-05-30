class FIPError(Exception):
    """Base application error."""


class ProviderError(FIPError):
    """External API provider failure."""


class RiskVetoError(FIPError):
    """Risk Manager vetoed a recommendation."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class UnauthorizedError(FIPError):
    """User not authorized."""


class NotFoundError(FIPError):
    """Resource not found."""


class InvalidStateError(FIPError):
    """Invalid state transition."""
