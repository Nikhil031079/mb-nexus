"""Rule evaluation result for MB Nexus Policy Framework.

Represents the outcome of evaluating a single PolicyRule against
a PolicyContext. Immutable and serializable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class RuleStatus(Enum):
    """Outcome status of a single rule evaluation."""

    PASS = "pass"
    FAIL = "fail"
    WARNING = "warning"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class RuleResult:
    """Result of evaluating a single PolicyRule.

    Immutable data object capturing the rule's name, outcome status,
    human-readable message, optional metadata, and execution time.

    Example usage::

        result = RuleResult(
            rule_name="intent_not_expired",
            status=RuleStatus.PASS,
            message="Intent is within expiry window",
        )
    """

    rule_name: str = ""
    status: RuleStatus = RuleStatus.SKIPPED
    message: str = ""
    metadata: dict[str, str] = field(default_factory=dict)
    execution_time_ms: float = 0.0

    @property
    def passed(self) -> bool:
        """True if the rule passed."""
        return self.status == RuleStatus.PASS

    @property
    def failed(self) -> bool:
        """True if the rule failed."""
        return self.status == RuleStatus.FAIL

    @property
    def is_warning(self) -> bool:
        """True if the rule issued a warning."""
        return self.status == RuleStatus.WARNING

    @property
    def is_skipped(self) -> bool:
        """True if the rule was skipped."""
        return self.status == RuleStatus.SKIPPED

    def to_dict(self) -> dict[str, str | float | dict[str, str]]:
        """Serialize to dictionary."""
        return {
            "rule_name": self.rule_name,
            "status": self.status.value,
            "message": self.message,
            "metadata": self.metadata,
            "execution_time_ms": self.execution_time_ms,
        }
