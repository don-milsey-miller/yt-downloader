"""Application-specific exceptions."""


class AppError(RuntimeError):
    """Base class for an expected application failure."""


class DependencyError(AppError):
    """Raised when a required external executable is unavailable."""


class InvalidUrlError(AppError):
    """Raised when input is not a supported YouTube URL."""


class ProcessingCancelled(AppError):
    """Raised when a user cancels processing."""
