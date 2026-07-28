"""Policy decision for MB Nexus.

Represents the aggregated outcome of evaluating all policy rules
against an Intent. Immutable and serializable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.core.policy.result import RuleResult


class DecisionValue(Enum):
    """Final policy decision value."""

    ALLOW = "allow"
    DENY = "deny"
    REQUIRES_APPROVAL = "requires_approval"
    DEFER = "defer"


@dataclass(frozen=True)
class PolicyDecision:
    """Aggregated decision from policy evaluation.

    Contains the final decision, all individual rule results,
    a human-readable explanation, processing time, and metadata.

    Example usage::

        decision = PolicyDecision(
            decision=DecisionValue.ALLOW,
            rule_results=(result1, result2),
            explanation="All rules passed",
        )
    """

    decision: DecisionValue = DecisionValue.DEFER
    rule_results: tuple[RuleResult, ...] = ()
    explanation: str = ""
    processing_time_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_allowed(self) -> bool:
        """True if the decision is ALLOW."""
        return self.decision == DecisionValue.ALLOW

    @property
    def is_denied(self) -> bool:
        """True if the decision is DENY."""
        return self.decision == DecisionValue.DENY

    @property
    def requires_approval(self) -> bool:
        """True if the decision is REQUIRES_APPROVAL."""
        return self.decision == DecisionValue.REQUIRES_APPROVAL

    @property
    def is_deferred(self) -> bool:
        """True if the decision is DEFER."""
        return self.decision == DecisionValue.DEFER

    @property
    def failed_rules(self) -> tuple[RuleResult, ...]:
        """Return only the rule results that failed."""
        return tuple(r for r in self.rule_results if r.failed)

    @property
    def passed_rules(self) -> tuple[RuleResult, ...]:
        """Return only the rule results that passed."""
        return tuple(r for r in self.rule_results if r.passed)

    @property
    def warning_rules(self) -> tuple[RuleResult, ...]:
        """Return only the rule results that are warnings."""
        return tuple(r for r in self.rule_results if r.is_warning)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "decision": self.decision.value,
            "rule_results": [r.to_dict() for r in self.rule_results],
            "explanation": self.explanation,
            "processing_time_ms": self.processing_time_ms,
            "metadata": self.metadata,
        }
