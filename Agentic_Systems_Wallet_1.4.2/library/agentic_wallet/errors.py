"""Explicit recording failures; a result can exist even if storage failed."""
class RecordingError(RuntimeError):
    def __init__(self, message, *, stage, result=None):
        super().__init__(message)
        self.stage = stage
        self.result = result


class ConfigurationError(ValueError):
    """Missing, invalid or incompatible wallet configuration."""


class ScopeChangedError(RuntimeError):
    """The current ADA identity no longer matches the activated scope."""


class CaptureError(RuntimeError):
    """Native capture could not be enabled safely."""


class ReadOnlyError(PermissionError):
    """A write was attempted on a read-only wallet."""


class NotFoundError(LookupError):
    """No accessible execution has this identifier."""
