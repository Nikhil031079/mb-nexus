"""Policy domain events for MB Nexus.

Typed DomainEvents published by the PolicyEngine during evaluation.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class PolicyEvaluationStarted(DomainEvent):
    """Published when policy evaluation begins for an Intent."""

    event_type: str = field(default="policy.evaluation.started", init=False)
    intent_id: str = ""
    intent_type: str = ""
    rule_count: int = 0


@dataclass(frozen=True)
class PolicyEvaluationCompleted(DomainEvent):
    """Published when policy evaluation finishes."""

    event_type: str = field(default="policy.evaluation.completed", init=False)
    intent_id: str = ""
    intent_type: str = ""
    decision: str = ""
    rule_count: int = 0
    failed_rule_count: int = 0
    processing_time_ms: float = 0.0


@dataclass(frozen=True)
class PolicyDenied(DomainEvent):
    """Published when policy evaluation results in a DENY."""

    event_type: str = field(default="policy.denied", init=False)
    intent_id: str = ""
    intent_type: str = ""
    failed_rules: tuple[str, ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class PolicyRequiresApproval(DomainEvent):
    """Published when policy evaluation results in REQUIRES_APPROVAL."""

    event_type: str = field(default="policy.requires_approval", init=False)
    intent_id: str = ""
    intent_type: str = ""
    warning_count: int = 0
