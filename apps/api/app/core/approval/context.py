"""Approval evaluation context for MB Nexus.

An immutable snapshot of all data needed to process an approval.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.core.approval.models import ApprovalRequest
from app.core.intent.models import Intent
from app.core.policy.decision import PolicyDecision


@dataclass(frozen=True)
class ApprovalContext:
    """Immutable context for approval processing.

    Built by the ApprovalEngine. Carries the Intent, PolicyDecision,
    the ApprovalRequest, user identity, and configuration.
    """

    intent: Intent = field(default_factory=lambda: Intent())
    decision: PolicyDecision = field(default_factory=lambda: PolicyDecision())
    approval_request: ApprovalRequest = field(default_factory=lambda: ApprovalRequest())
    user_id: str = ""
    tenant_id: str = ""
    correlation_id: str = ""
    configuration: dict[str, Any] = field(default_factory=dict)
    evaluated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
