"""Outlook authentication failure classification."""
from .constants import _FATAL_IMAP_ERROR_PATTERNS


class FatalOutlookMailError(RuntimeError):
    """Non-retryable Outlook mail error."""


def _is_fatal_imap_error(exc: Exception) -> bool:
    msg = str(exc or "").lower()
    return any(p in msg for p in _FATAL_IMAP_ERROR_PATTERNS)
