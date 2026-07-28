"""Approval framework for MB Nexus.

Manages human approvals after Policy evaluation and before Execution.
Reusable by every capability.
"""

from __future__ import annotations

from app.core.approval.chain import ApprovalChain, ApprovalLevel
from app.core.approval.context import ApprovalContext
from app.core.approval.engine import ApprovalEngine
from app.core.approval.events import (
    ApprovalCompleted,
    ApprovalDelegated,
    ApprovalGranted,
    ApprovalRejected,
    ApprovalRequested,
)
from app.core.approval.exceptions import (
    ApprovalAlreadyDecidedError,
    ApprovalChainNotRegisteredError,
    ApprovalConflictError,
    ApprovalError,
    ApprovalExpiredError,
    ApprovalInvalidTransitionError,
    ApprovalRequestNotFoundError,
)
from app.core.approval.models import ApprovalRequest, ApprovalStatus
from app.core.approval.registry import ApprovalRegistry
from app.core.approval.repository import ApprovalRepository
from app.core.approval.request import ApprovalDecision, ApprovalDecisionValue

__all__ = [
    "ApprovalChain",
    "ApprovalCompleted",
    "ApprovalContext",
    "ApprovalDelegated",
    "ApprovalDecision",
    "ApprovalDecisionValue",
    "ApprovalEngine",
    "ApprovalError",
    "ApprovalAlreadyDecidedError",
    "ApprovalChainNotRegisteredError",
    "ApprovalCompleted",
    "ApprovalConflictError",
    "ApprovalExpiredError",
    "ApprovalGranted",
    "ApprovalInvalidTransitionError",
    "ApprovalLevel",
    "ApprovalRejected",
    "ApprovalRegistry",
    "ApprovalRepository",
    "ApprovalRequest",
    "ApprovalRequestNotFoundError",
    "ApprovalRequested",
    "ApprovalStatus",
]
