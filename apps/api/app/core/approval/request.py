"""Approval decision value for MB Nexus."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum


class ApprovalDecisionValue(Enum):
    """Decision an approver can make."""

    APPROVE = "approve"
    REJECT = "reject"
    DELEGATE = "delegate"
    REQUEST_CHANGES = "request_changes"


@dataclass(frozen=True)
class ApprovalDecision:
    """A single approval decision from an approver.

    Attributes:
        approver_id: The ID of the user who made the decision.
        decision: The decision value.
        comment: Optional comment explaining the decision.
        timestamp: When the decision was made.
        metadata: Arbitrary key-value metadata.
    """

    approver_id: str = ""
    decision: ApprovalDecisionValue = ApprovalDecisionValue.APPROVE
    comment: str = ""
    level: int = 0
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def is_approved(self) -> bool:
        return self.decision == ApprovalDecisionValue.APPROVE

    @property
    def is_rejected(self) -> bool:
        return self.decision == ApprovalDecisionValue.REJECT

    @property
    def is_delegated(self) -> bool:
        return self.decision == ApprovalDecisionValue.DELEGATE

    @property
    def is_changes_requested(self) -> bool:
        return self.decision == ApprovalDecisionValue.REQUEST_CHANGES
