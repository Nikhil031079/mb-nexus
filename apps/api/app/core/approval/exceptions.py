"""Approval framework exceptions for MB Nexus."""

from __future__ import annotations


class ApprovalError(Exception):
    """Base exception for approval framework errors."""


class ApprovalRequestNotFoundError(ApprovalError):
    """Requested approval request does not exist."""


class ApprovalConflictError(ApprovalError):
    """An approval request for this intent already exists."""


class ApprovalChainNotRegisteredError(ApprovalError):
    """No approval chain registered for the given intent type."""


class ApprovalInvalidTransitionError(ApprovalError):
    """Invalid status transition for the approval request."""


class ApprovalExpiredError(ApprovalError):
    """The approval request has expired."""


class ApprovalAlreadyDecidedError(ApprovalError):
    """The approval request has already received a final decision."""
