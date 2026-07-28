"""Policy rule interface and built-in generic rules for MB Nexus.

All rules must be stateless, pure, and deterministic. Each rule
evaluates a PolicyContext and returns a RuleResult.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import Any

from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus


class PolicyRule(ABC):
    """Abstract base class for all policy rules.

    Every rule must implement ``evaluate``. Rules are stateless,
    pure functions: given the same context, they always return
    the same result.

    Properties:
        name: Unique rule identifier.
        priority: Lower values execute first (deterministic ordering).
        enabled: Whether the rule is active.
    """

    def __init__(self) -> None:
        self._enabled = True

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique rule identifier."""

    @property
    def priority(self) -> int:
        """Execution order — lower values run first. Default 100."""
        return 100

    @property
    def enabled(self) -> bool:
        """Whether this rule is active. Default True."""
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = value

    @abstractmethod
    def evaluate(self, context: PolicyContext) -> RuleResult:
        """Evaluate the rule against the given context.

        Args:
            context: The immutable policy evaluation context.

        Returns:
            A RuleResult with the outcome.
        """

    def _timed_evaluate(self, context: PolicyContext) -> RuleResult:
        """Wrap evaluate with timing. Used by the engine."""
        if not self.enabled:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="Rule is disabled",
            )
        start = time.perf_counter()
        try:
            result = self.evaluate(context)
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Rule raised an exception: {exc}",
                execution_time_ms=elapsed_ms,
            )
        elapsed_ms = (time.perf_counter() - start) * 1000
        return RuleResult(
            rule_name=result.rule_name or self.name,
            status=result.status,
            message=result.message,
            metadata=result.metadata,
            execution_time_ms=elapsed_ms,
        )


# ---------------------------------------------------------------------------
# Built-in generic platform rules
# ---------------------------------------------------------------------------


class IntentNotExpiredRule(PolicyRule):
    """Ensures the Intent has not exceeded its expiry window.

    Intents older than 24 hours are considered expired and fail
    this rule.
    """

    MAX_AGE_HOURS: int = 24

    @property
    def name(self) -> str:
        return "intent_not_expired"

    @property
    def priority(self) -> int:
        return 10

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No intent provided in context",
            )
        created_at = getattr(intent, "created_at", None)
        if created_at is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="Intent has no created_at timestamp",
            )
        age = context.evaluated_at - created_at
        if age.total_seconds() > self.MAX_AGE_HOURS * 3600:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Intent expired: age {age.total_seconds() / 3600:.1f}h exceeds {self.MAX_AGE_HOURS}h limit",
                metadata={"age_hours": str(age.total_seconds() / 3600)},
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message="Intent is within expiry window",
        )


class ValidLifecycleStateRule(PolicyRule):
    """Ensures the Intent is in a lifecycle state eligible for policy evaluation.

    Only DRAFT and PENDING intents may be evaluated.
    """

    ALLOWED_STATES: frozenset[str] = frozenset({"draft", "pending"})

    @property
    def name(self) -> str:
        return "valid_lifecycle_state"

    @property
    def priority(self) -> int:
        return 20

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No intent provided in context",
            )
        status = getattr(intent, "status", None)
        status_value = status.value if hasattr(status, "value") else str(status) if status else ""
        if status_value not in self.ALLOWED_STATES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Intent lifecycle state '{status_value}' is not eligible for policy evaluation",
                metadata={"current_state": status_value},
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Intent lifecycle state '{status_value}' is eligible",
        )


class CorrelationIdExistsRule(PolicyRule):
    """Ensures a correlation ID is present in the context for traceability."""

    @property
    def name(self) -> str:
        return "correlation_id_exists"

    @property
    def priority(self) -> int:
        return 30

    def evaluate(self, context: PolicyContext) -> RuleResult:
        if not context.correlation_id:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No correlation ID provided — tracing will be limited",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message="Correlation ID present",
        )


class MetadataPresentRule(PolicyRule):
    """Ensures the Intent carries at least minimal metadata."""

    @property
    def name(self) -> str:
        return "metadata_present"

    @property
    def priority(self) -> int:
        return 40

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — cannot check metadata",
            )
        metadata = getattr(intent, "metadata", None)
        if not metadata:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="Intent has no metadata",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Intent has {len(metadata)} metadata entries",
        )


class SupportedEventVersionRule(PolicyRule):
    """Ensures the Intent's metadata event_version is supported.

    Looks for ``event_version`` in the intent metadata. If absent,
    version 1 is assumed. Versions > 1 trigger a warning for
    forward-compatibility awareness.
    """

    SUPPORTED_VERSIONS: frozenset[int] = frozenset({1})

    @property
    def name(self) -> str:
        return "supported_event_version"

    @property
    def priority(self) -> int:
        return 50

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.PASS,
                message="No intent — version check skipped",
            )
        metadata = getattr(intent, "metadata", {}) or {}
        version_raw = metadata.get("event_version", "1") if isinstance(metadata, dict) else "1"
        try:
            version = int(version_raw)
        except (TypeError, ValueError):
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message=f"Could not parse event_version '{version_raw}'",
            )
        if version in self.SUPPORTED_VERSIONS:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.PASS,
                message=f"Event version {version} is supported",
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.WARNING,
            message=f"Event version {version} may not be fully supported",
            metadata={"event_version": str(version)},
        )


def get_builtin_rules() -> list[PolicyRule]:
    """Return all built-in platform policy rules in priority order."""
    rules: list[PolicyRule] = [
        IntentNotExpiredRule(),
        ValidLifecycleStateRule(),
        CorrelationIdExistsRule(),
        MetadataPresentRule(),
        SupportedEventVersionRule(),
    ]
    return sorted(rules, key=lambda r: r.priority)
