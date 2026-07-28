"""Approval request model for MB Nexus.

Represents a pending approval. Immutable after creation except for
status, current_level, updated_at, and decisions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from app.core.approval.chain import ApprovalChain
from app.core.approval.request import ApprovalDecision


class ApprovalStatus(Enum):
    """Status of an approval request."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


@dataclass
class ApprovalRequest:
    """Represents a pending approval request.

    Created when PolicyDecision is REQUIRES_APPROVAL. Tracks the
    approval chain, current level, and all decisions made so far.

    Mutable fields: status, current_level, updated_at, decisions.
    All other fields are set at creation and never change.
    """

    id: str = ""
    intent_id: str = ""
    status: ApprovalStatus = ApprovalStatus.PENDING
    approval_chain: ApprovalChain = field(default_factory=lambda: ApprovalChain())
    current_level: int = 0
    created_by: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    decisions: list[ApprovalDecision] = field(default_factory=list)

    @property
    def is_pending(self) -> bool:
        return self.status == ApprovalStatus.PENDING

    @property
    def is_approved(self) -> bool:
        return self.status == ApprovalStatus.APPROVED

    @property
    def is_rejected(self) -> bool:
        return self.status == ApprovalStatus.REJECTED

    @property
    def is_cancelled(self) -> bool:
        return self.status == ApprovalStatus.CANCELLED

    @property
    def is_expired(self) -> bool:
        return self.status == ApprovalStatus.EXPIRED

    @property
    def is_terminal(self) -> bool:
        """True if the request is in a final state."""
        return self.status in (
            ApprovalStatus.APPROVED,
            ApprovalStatus.REJECTED,
            ApprovalStatus.CANCELLED,
            ApprovalStatus.EXPIRED,
        )

    @property
    def decision_count(self) -> int:
        return len(self.decisions)

    @property
    def has_expiry(self) -> bool:
        return self.expires_at is not None

    def is_expired_now(self) -> bool:
        """Check if the request has passed its expiry time."""
        if self.expires_at is None:
            return False
        return datetime.now(UTC) > self.expires_at
