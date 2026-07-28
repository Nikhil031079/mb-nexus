"""Intent-specific exceptions for MB Nexus."""

from __future__ import annotations

from app.core.exceptions import MBNexusError


class IntentError(MBNexusError):
    """Base exception for all Intent operations."""


class IntentNotFoundError(IntentError):
    """Requested Intent does not exist."""


class IntentValidationError(IntentError):
    """Intent input validation failed."""


class IntentStateError(IntentError):
    """Intent operation is not valid in the current state."""
