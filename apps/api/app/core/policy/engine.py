"""Policy Engine for MB Nexus.

Core service that evaluates Intents against registered PolicyRules
and produces a PolicyDecision. Publishes typed DomainEvents during
evaluation. Does NOT change Intent state or access business repositories.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import Any

from app.core.events.bus import EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.policy.context import PolicyContext
from app.core.policy.decision import DecisionValue, PolicyDecision
from app.core.policy.events import (
    PolicyDenied,
    PolicyEvaluationCompleted,
    PolicyEvaluationStarted,
    PolicyRequiresApproval,
)
from app.core.policy.exceptions import PolicyEvaluationError
from app.core.policy.registry import PolicyRegistry
from app.core.policy.result import RuleResult, RuleStatus

logger = logging.getLogger(__name__)

# Decision aggregation weights: any FAIL → DENY, any WARNING → REQUIRES_APPROVAL, all PASS → ALLOW
_DECISION_MAP: dict[RuleStatus, DecisionValue] = {
    RuleStatus.FAIL: DecisionValue.DENY,
    RuleStatus.WARNING: DecisionValue.REQUIRES_APPROVAL,
    RuleStatus.PASS: DecisionValue.ALLOW,
    RuleStatus.SKIPPED: DecisionValue.ALLOW,
}


class PolicyEngine:
    """Evaluates Intents against registered PolicyRules.

    Builds a PolicyContext from the provided Intent, loads registered
    rules from the PolicyRegistry, executes them in priority order,
    aggregates results into a PolicyDecision, and publishes typed
    DomainEvents.

    The engine is strictly deterministic and side-effect free with
    respect to business state — it never changes Intent state,
    executes workflows, or accesses business repositories.

    Example usage::

        engine = PolicyEngine(
            registry=registry,
            event_bus=bus,
            publisher=publisher,
        )
        decision = await engine.evaluate(intent)
    """

    def __init__(
        self,
        registry: PolicyRegistry | None = None,
        event_bus: EventBus | None = None,
        publisher: DomainEventPublisher | None = None,
    ) -> None:
        self._registry = registry or PolicyRegistry()
        self._event_bus = event_bus or EventBus()
        self._publisher = publisher or DomainEventPublisher(event_bus=self._event_bus)

    @property
    def registry(self) -> PolicyRegistry:
        """Access the underlying PolicyRegistry."""
        return self._registry

    @property
    def publisher(self) -> DomainEventPublisher:
        """Access the underlying DomainEventPublisher."""
        return self._publisher

    async def evaluate(
        self,
        intent: Any,
        *,
        correlation_id: str = "",
        tenant_id: str = "",
        user_id: str = "",
        environment: str = "development",
        configuration: dict[str, Any] | None = None,
    ) -> PolicyDecision:
        """Evaluate an Intent against all registered policy rules.

        Args:
            intent: The Intent to evaluate.
            correlation_id: Optional correlation ID for tracing.
            tenant_id: Optional tenant context.
            user_id: Optional user context.
            environment: Runtime environment name.
            configuration: Optional extra configuration.

        Returns:
            The aggregated PolicyDecision.

        Raises:
            PolicyEvaluationError: If evaluation fails unexpectedly.
        """
        start = time.perf_counter()

        intent_id = getattr(intent, "intent_id", "")
        intent_type = getattr(intent, "intent_type", "")

        context = PolicyContext(
            intent=intent,
            evaluated_at=datetime.now(UTC),
            tenant_id=tenant_id,
            user_id=user_id,
            correlation_id=correlation_id,
            environment=environment,
            configuration=configuration or {},
        )

        rules = self._registry.resolve()
        rule_count = len(rules)

        self._publisher.publish(
            PolicyEvaluationStarted(
                intent_id=intent_id,
                intent_type=intent_type,
                rule_count=rule_count,
                aggregate_type="intent",
                aggregate_id=intent_id,
                correlation_id=correlation_id,
            )
        )

        rule_results: list[RuleResult] = []
        for rule in rules:
            try:
                result = rule._timed_evaluate(context)
            except Exception as exc:
                result = RuleResult(
                    rule_name=rule.name,
                    status=RuleStatus.FAIL,
                    message=f"Unexpected error: {exc}",
                )
            rule_results.append(result)

        elapsed_ms = (time.perf_counter() - start) * 1000
        decision = self._aggregate(rule_results)
        decision = PolicyDecision(
            decision=decision,
            rule_results=tuple(rule_results),
            explanation=self._build_explanation(decision, rule_results),
            processing_time_ms=elapsed_ms,
            metadata={
                "intent_id": intent_id,
                "rule_count": rule_count,
                "environment": environment,
            },
        )

        failed_rules = tuple(r.rule_name for r in rule_results if r.failed)
        warning_count = sum(1 for r in rule_results if r.is_warning)

        self._publisher.publish(
            PolicyEvaluationCompleted(
                intent_id=intent_id,
                intent_type=intent_type,
                decision=decision.decision.value,
                rule_count=rule_count,
                failed_rule_count=len(failed_rules),
                processing_time_ms=elapsed_ms,
                aggregate_type="intent",
                aggregate_id=intent_id,
                correlation_id=correlation_id,
            )
        )

        if decision.is_denied:
            self._publisher.publish(
                PolicyDenied(
                    intent_id=intent_id,
                    intent_type=intent_type,
                    failed_rules=failed_rules,
                    reason=decision.explanation,
                    aggregate_type="intent",
                    aggregate_id=intent_id,
                    correlation_id=correlation_id,
                )
            )
        elif decision.requires_approval:
            self._publisher.publish(
                PolicyRequiresApproval(
                    intent_id=intent_id,
                    intent_type=intent_type,
                    warning_count=warning_count,
                    aggregate_type="intent",
                    aggregate_id=intent_id,
                    correlation_id=correlation_id,
                )
            )

        logger.info(
            "Policy evaluation completed: intent=%s decision=%s rules=%d elapsed=%.1fms",
            intent_id,
            decision.decision.value,
            rule_count,
            elapsed_ms,
        )

        return decision

    def _aggregate(self, results: list[RuleResult]) -> DecisionValue:
        """Aggregate rule results into a single decision.

        Priority: any FAIL → DENY, any WARNING → REQUIRES_APPROVAL,
        all PASS/SKIPPED → ALLOW.
        """
        worst = DecisionValue.ALLOW
        for result in results:
            mapped = _DECISION_MAP.get(result.status, DecisionValue.ALLOW)
            if mapped == DecisionValue.DENY:
                return DecisionValue.DENY
            if mapped == DecisionValue.REQUIRES_APPROVAL:
                worst = DecisionValue.REQUIRES_APPROVAL
        return worst

    def _build_explanation(
        self,
        decision: DecisionValue,
        results: list[RuleResult],
    ) -> str:
        """Build a human-readable explanation string."""
        if decision == DecisionValue.ALLOW:
            passed = sum(1 for r in results if r.passed)
            return f"All {passed} rules passed"
        if decision == DecisionValue.DENY:
            failed = [r.rule_name for r in results if r.failed]
            return f"Denied by rules: {', '.join(failed)}"
        if decision == DecisionValue.REQUIRES_APPROVAL:
            warnings = [r.rule_name for r in results if r.is_warning]
            return f"Requires approval due to warnings from: {', '.join(warnings)}"
        return "Evaluation deferred"
