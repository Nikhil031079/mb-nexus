"""Immutable execution context for MB Nexus."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.intent.models import Intent
from app.core.policy.decision import PolicyDecision


@dataclass(frozen=True)
class ExecutionContext:
    """Immutable context passed to an ExecutionHandler.

    Carries everything the handler needs: the validated Intent,
    the PolicyDecision that approved it, user/tenant identity,
    correlation ID, and arbitrary configuration.
    """

    intent: Intent = field(default_factory=lambda: Intent())
    decision: PolicyDecision = field(default_factory=lambda: PolicyDecision())
    user_id: str = ""
    tenant_id: str = ""
    correlation_id: str = ""
    configuration: dict[str, Any] = field(default_factory=dict)
