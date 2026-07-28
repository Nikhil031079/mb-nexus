"""Policy-specific exceptions for MB Nexus."""

from __future__ import annotations

from app.core.exceptions import MBNexusError


class PolicyError(MBNexusError):
    """Base exception for all Policy operations."""


class PolicyRuleNotFoundError(PolicyError):
    """Requested policy rule does not exist."""


class PolicyRuleConflictError(PolicyError):
    """A rule with the same name is already registered."""


class PolicyEvaluationError(PolicyError):
    """Policy evaluation failed due to an internal error."""
