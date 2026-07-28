"""Policy evaluation context for MB Nexus.

An immutable snapshot of all data needed to evaluate policy rules
against an Intent. Contains no business logic — only evaluation data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class PolicyContext:
    """Immutable context for policy rule evaluation.

    Built by the PolicyEngine before evaluation. Carries the Intent,
    current timestamp, tenant/user identity, correlation ID, environment,
    and arbitrary configuration.

    Example usage::

        ctx = PolicyContext(
            intent=some_intent,
            correlation_id="corr-123",
            environment="production",
        )
    """

    intent: Any = None
    evaluated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    tenant_id: str = ""
    user_id: str = ""
    correlation_id: str = ""
    environment: str = "development"
    configuration: dict[str, Any] = field(default_factory=dict)
