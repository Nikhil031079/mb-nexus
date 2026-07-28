"""Tests for the Policy Framework — Sprint 3 Milestone 1."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest

from app.core.events.bus import Event, EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.models import Intent
from app.core.policy.context import PolicyContext
from app.core.policy.decision import DecisionValue, PolicyDecision
from app.core.policy.engine import PolicyEngine
from app.core.policy.events import (
    PolicyDenied,
    PolicyEvaluationCompleted,
    PolicyEvaluationStarted,
    PolicyRequiresApproval,
)
from app.core.policy.exceptions import (
    PolicyError,
    PolicyEvaluationError,
    PolicyRuleConflictError,
    PolicyRuleNotFoundError,
)
from app.core.policy.registry import PolicyRegistry
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import (
    CorrelationIdExistsRule,
    IntentNotExpiredRule,
    MetadataPresentRule,
    PolicyRule,
    SupportedEventVersionRule,
    ValidLifecycleStateRule,
    get_builtin_rules,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_intent(**overrides: object) -> Intent:
    defaults: dict[str, object] = {
        "intent_type": "order.create",
        "description": "Create order",
        "source": IntentSource.USER,
        "status": IntentStatus.DRAFT,
        "priority": IntentPriority.NORMAL,
        "created_by": "user1",
        "tenant_id": "t1",
        "action_payload": {"product_id": "p1"},
        "metadata": {"event_version": "1"},
    }
    defaults.update(overrides)
    return Intent(**defaults)  # type: ignore[arg-type]


class _PassRule(PolicyRule):
    @property
    def name(self) -> str:
        return "always_pass"

    @property
    def priority(self) -> int:
        return 1

    def evaluate(self, context: PolicyContext) -> RuleResult:
        return RuleResult(rule_name=self.name, status=RuleStatus.PASS, message="ok")


class _FailRule(PolicyRule):
    @property
    def name(self) -> str:
        return "always_fail"

    @property
    def priority(self) -> int:
        return 1

    def evaluate(self, context: PolicyContext) -> RuleResult:
        return RuleResult(rule_name=self.name, status=RuleStatus.FAIL, message="denied")


class _WarnRule(PolicyRule):
    @property
    def name(self) -> str:
        return "always_warn"

    @property
    def priority(self) -> int:
        return 1

    def evaluate(self, context: PolicyContext) -> RuleResult:
        return RuleResult(rule_name=self.name, status=RuleStatus.WARNING, message="be careful")


class _DisabledRule(PolicyRule):
    @property
    def name(self) -> str:
        return "disabled_rule"

    @property
    def priority(self) -> int:
        return 1

    @property
    def enabled(self) -> bool:
        return False

    def evaluate(self, context: PolicyContext) -> RuleResult:
        return RuleResult(rule_name=self.name, status=RuleStatus.PASS, message="should not run")


class _ExceptionRule(PolicyRule):
    @property
    def name(self) -> str:
        return "exception_rule"

    @property
    def priority(self) -> int:
        return 1

    def evaluate(self, context: PolicyContext) -> RuleResult:
        raise RuntimeError("boom")


class _HighPriority(PolicyRule):
    @property
    def name(self) -> str:
        return "high_priority"

    @property
    def priority(self) -> int:
        return 10

    def evaluate(self, context: PolicyContext) -> RuleResult:
        return RuleResult(rule_name=self.name, status=RuleStatus.PASS, message="first")


class _LowPriority(PolicyRule):
    @property
    def name(self) -> str:
        return "low_priority"

    @property
    def priority(self) -> int:
        return 100

    def evaluate(self, context: PolicyContext) -> RuleResult:
        return RuleResult(rule_name=self.name, status=RuleStatus.PASS, message="last")


# ===========================================================================
# RuleResult
# ===========================================================================

class TestRuleResult:
    def test_defaults(self) -> None:
        r = RuleResult()
        assert r.rule_name == ""
        assert r.status == RuleStatus.SKIPPED
        assert r.message == ""
        assert r.metadata == {}
        assert r.execution_time_ms == 0.0

    def test_passed(self) -> None:
        r = RuleResult(rule_name="r1", status=RuleStatus.PASS)
        assert r.passed is True
        assert r.failed is False
        assert r.is_warning is False
        assert r.is_skipped is False

    def test_failed(self) -> None:
        r = RuleResult(rule_name="r1", status=RuleStatus.FAIL)
        assert r.failed is True
        assert r.passed is False

    def test_warning(self) -> None:
        r = RuleResult(rule_name="r1", status=RuleStatus.WARNING)
        assert r.is_warning is True

    def test_skipped(self) -> None:
        r = RuleResult(rule_name="r1", status=RuleStatus.SKIPPED)
        assert r.is_skipped is True

    def test_to_dict(self) -> None:
        r = RuleResult(rule_name="r1", status=RuleStatus.PASS, message="ok")
        d = r.to_dict()
        assert d["rule_name"] == "r1"
        assert d["status"] == "pass"
        assert d["message"] == "ok"

    def test_frozen(self) -> None:
        r = RuleResult(rule_name="r1")
        with pytest.raises(AttributeError):
            r.rule_name = "x"  # type: ignore[misc]

    def test_metadata(self) -> None:
        r = RuleResult(rule_name="r1", metadata={"k": "v"})
        assert r.metadata == {"k": "v"}


# ===========================================================================
# RuleStatus
# ===========================================================================

class TestRuleStatus:
    def test_values(self) -> None:
        assert RuleStatus.PASS.value == "pass"
        assert RuleStatus.FAIL.value == "fail"
        assert RuleStatus.WARNING.value == "warning"
        assert RuleStatus.SKIPPED.value == "skipped"


# ===========================================================================
# PolicyContext
# ===========================================================================

class TestPolicyContext:
    def test_defaults(self) -> None:
        ctx = PolicyContext()
        assert ctx.intent is None
        assert ctx.tenant_id == ""
        assert ctx.user_id == ""
        assert ctx.correlation_id == ""
        assert ctx.environment == "development"
        assert ctx.configuration == {}
        assert ctx.evaluated_at is not None

    def test_with_intent(self) -> None:
        intent = _make_intent()
        ctx = PolicyContext(intent=intent, correlation_id="c1", tenant_id="t1")
        assert ctx.intent is intent
        assert ctx.correlation_id == "c1"
        assert ctx.tenant_id == "t1"

    def test_frozen(self) -> None:
        ctx = PolicyContext()
        with pytest.raises(AttributeError):
            ctx.correlation_id = "x"  # type: ignore[misc]


# ===========================================================================
# PolicyDecision
# ===========================================================================

class TestPolicyDecision:
    def test_defaults(self) -> None:
        d = PolicyDecision()
        assert d.decision == DecisionValue.DEFER
        assert d.rule_results == ()
        assert d.is_deferred is True

    def test_allow(self) -> None:
        d = PolicyDecision(decision=DecisionValue.ALLOW)
        assert d.is_allowed is True
        assert d.is_denied is False

    def test_deny(self) -> None:
        d = PolicyDecision(decision=DecisionValue.DENY)
        assert d.is_denied is True

    def test_requires_approval(self) -> None:
        d = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        assert d.requires_approval is True

    def test_failed_rules(self) -> None:
        results = (
            RuleResult(rule_name="a", status=RuleStatus.PASS),
            RuleResult(rule_name="b", status=RuleStatus.FAIL),
            RuleResult(rule_name="c", status=RuleStatus.WARNING),
        )
        d = PolicyDecision(rule_results=results)
        assert len(d.failed_rules) == 1
        assert d.failed_rules[0].rule_name == "b"

    def test_passed_rules(self) -> None:
        results = (
            RuleResult(rule_name="a", status=RuleStatus.PASS),
            RuleResult(rule_name="b", status=RuleStatus.FAIL),
        )
        d = PolicyDecision(rule_results=results)
        assert len(d.passed_rules) == 1

    def test_warning_rules(self) -> None:
        results = (
            RuleResult(rule_name="a", status=RuleStatus.WARNING),
            RuleResult(rule_name="b", status=RuleStatus.PASS),
        )
        d = PolicyDecision(rule_results=results)
        assert len(d.warning_rules) == 1

    def test_to_dict(self) -> None:
        d = PolicyDecision(
            decision=DecisionValue.ALLOW,
            rule_results=(RuleResult(rule_name="r1", status=RuleStatus.PASS),),
            explanation="all good",
            processing_time_ms=1.5,
        )
        out = d.to_dict()
        assert out["decision"] == "allow"
        assert out["explanation"] == "all good"
        assert len(out["rule_results"]) == 1

    def test_frozen(self) -> None:
        d = PolicyDecision()
        with pytest.raises(AttributeError):
            d.decision = DecisionValue.ALLOW  # type: ignore[misc]


# ===========================================================================
# DecisionValue
# ===========================================================================

class TestDecisionValue:
    def test_values(self) -> None:
        assert DecisionValue.ALLOW.value == "allow"
        assert DecisionValue.DENY.value == "deny"
        assert DecisionValue.REQUIRES_APPROVAL.value == "requires_approval"
        assert DecisionValue.DEFER.value == "defer"


# ===========================================================================
# PolicyRule ABC
# ===========================================================================

class TestPolicyRule:
    def test_concrete_rule(self) -> None:
        rule = _PassRule()
        assert rule.name == "always_pass"
        assert rule.priority == 1
        assert rule.enabled is True

    def test_disabled_rule(self) -> None:
        rule = _DisabledRule()
        assert rule.enabled is False

    def test_timed_evaluate_pass(self) -> None:
        rule = _PassRule()
        ctx = PolicyContext()
        result = rule._timed_evaluate(ctx)
        assert result.passed is True
        assert result.execution_time_ms >= 0

    def test_timed_evaluate_disabled(self) -> None:
        rule = _DisabledRule()
        ctx = PolicyContext()
        result = rule._timed_evaluate(ctx)
        assert result.is_skipped is True
        assert "disabled" in result.message.lower()

    def test_timed_evaluate_exception(self) -> None:
        rule = _ExceptionRule()
        ctx = PolicyContext()
        result = rule._timed_evaluate(ctx)
        assert result.failed is True
        assert "boom" in result.message


# ===========================================================================
# Built-in rules
# ===========================================================================

class TestGetBuiltinRules:
    def test_returns_five(self) -> None:
        rules = get_builtin_rules()
        assert len(rules) == 5

    def test_sorted_by_priority(self) -> None:
        rules = get_builtin_rules()
        priorities = [r.priority for r in rules]
        assert priorities == sorted(priorities)

    def test_names(self) -> None:
        rules = get_builtin_rules()
        names = {r.name for r in rules}
        assert names == {
            "intent_not_expired",
            "valid_lifecycle_state",
            "correlation_id_exists",
            "metadata_present",
            "supported_event_version",
        }


class TestIntentNotExpiredRule:
    def test_fresh_intent_passes(self) -> None:
        rule = IntentNotExpiredRule()
        intent = _make_intent()
        ctx = PolicyContext(intent=intent, evaluated_at=intent.created_at + timedelta(hours=1))
        result = rule.evaluate(ctx)
        assert result.passed is True

    def test_expired_intent_fails(self) -> None:
        rule = IntentNotExpiredRule()
        old_time = datetime.now(UTC) - timedelta(hours=25)
        intent = _make_intent()
        intent = Intent(
            intent_type=intent.intent_type,
            status=intent.status,
            source=intent.source,
            created_at=old_time,
        )
        ctx = PolicyContext(intent=intent, evaluated_at=datetime.now(UTC))
        result = rule.evaluate(ctx)
        assert result.failed is True
        assert "expired" in result.message.lower()

    def test_no_intent_fails(self) -> None:
        rule = IntentNotExpiredRule()
        ctx = PolicyContext()
        result = rule.evaluate(ctx)
        assert result.failed is True

    def test_no_created_at_warns(self) -> None:
        rule = IntentNotExpiredRule()
        ctx = PolicyContext(intent="not-an-intent-object")
        result = rule.evaluate(ctx)
        assert result.is_warning is True


class TestValidLifecycleStateRule:
    def test_draft_passes(self) -> None:
        rule = ValidLifecycleStateRule()
        intent = _make_intent(status=IntentStatus.DRAFT)
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.passed is True

    def test_pending_passes(self) -> None:
        rule = ValidLifecycleStateRule()
        intent = _make_intent(status=IntentStatus.PENDING)
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.passed is True

    def test_completed_fails(self) -> None:
        rule = ValidLifecycleStateRule()
        intent = _make_intent(status=IntentStatus.COMPLETED)
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.failed is True
        assert "completed" in result.message.lower()

    def test_executing_fails(self) -> None:
        rule = ValidLifecycleStateRule()
        intent = _make_intent(status=IntentStatus.EXECUTING)
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.failed is True

    def test_no_intent_fails(self) -> None:
        rule = ValidLifecycleStateRule()
        ctx = PolicyContext()
        result = rule.evaluate(ctx)
        assert result.failed is True


class TestCorrelationIdExistsRule:
    def test_present_passes(self) -> None:
        rule = CorrelationIdExistsRule()
        ctx = PolicyContext(correlation_id="c1")
        result = rule.evaluate(ctx)
        assert result.passed is True

    def test_missing_warns(self) -> None:
        rule = CorrelationIdExistsRule()
        ctx = PolicyContext()
        result = rule.evaluate(ctx)
        assert result.is_warning is True


class TestMetadataPresentRule:
    def test_with_metadata_passes(self) -> None:
        rule = MetadataPresentRule()
        intent = _make_intent(metadata={"k": "v"})
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.passed is True

    def test_empty_metadata_warns(self) -> None:
        rule = MetadataPresentRule()
        intent = _make_intent(metadata={})
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.is_warning is True

    def test_no_intent_warns(self) -> None:
        rule = MetadataPresentRule()
        ctx = PolicyContext()
        result = rule.evaluate(ctx)
        assert result.is_warning is True


class TestSupportedEventVersionRule:
    def test_version_1_passes(self) -> None:
        rule = SupportedEventVersionRule()
        intent = _make_intent(metadata={"event_version": "1"})
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.passed is True

    def test_unknown_version_warns(self) -> None:
        rule = SupportedEventVersionRule()
        intent = _make_intent(metadata={"event_version": "99"})
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.is_warning is True

    def test_unparseable_version_warns(self) -> None:
        rule = SupportedEventVersionRule()
        intent = _make_intent(metadata={"event_version": "abc"})
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.is_warning is True

    def test_no_intent_passes(self) -> None:
        rule = SupportedEventVersionRule()
        ctx = PolicyContext()
        result = rule.evaluate(ctx)
        assert result.passed is True

    def test_no_metadata_defaults_v1(self) -> None:
        rule = SupportedEventVersionRule()
        intent = _make_intent(metadata={})
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.passed is True


# ===========================================================================
# PolicyRegistry
# ===========================================================================

class TestPolicyRegistry:
    def test_builtins_loaded(self) -> None:
        reg = PolicyRegistry()
        assert reg.count() == 5

    def test_register_custom(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        assert reg.count() == 1
        assert reg.has("always_pass")

    def test_register_duplicate_raises(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        with pytest.raises(PolicyRuleConflictError):
            reg.register(_PassRule())

    def test_unregister(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        reg.unregister("always_pass")
        assert reg.count() == 0

    def test_unregister_nonexistent_raises(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        with pytest.raises(PolicyRuleNotFoundError):
            reg.unregister("nonexistent")

    def test_get(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        rule = reg.get("always_pass")
        assert rule.name == "always_pass"

    def test_get_nonexistent_raises(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        with pytest.raises(PolicyRuleNotFoundError):
            reg.get("nonexistent")

    def test_has(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        assert reg.has("x") is False
        reg.register(_PassRule())
        assert reg.has("always_pass") is True

    def test_resolve_sorted_by_priority(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_LowPriority())
        reg.register(_HighPriority())
        resolved = reg.resolve()
        assert resolved[0].name == "high_priority"
        assert resolved[1].name == "low_priority"

    def test_list_names(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_LowPriority())
        reg.register(_HighPriority())
        names = reg.list_names()
        assert names == ["high_priority", "low_priority"]

    def test_clear(self) -> None:
        reg = PolicyRegistry()
        assert reg.count() > 0
        reg.clear()
        assert reg.count() == 0

    def test_disable_enable(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        reg.disable("always_pass")
        rule = reg.get("always_pass")
        assert rule.enabled is False
        reg.enable("always_pass")
        assert rule.enabled is True

    def test_disable_nonexistent_raises(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        with pytest.raises(PolicyRuleNotFoundError):
            reg.disable("nonexistent")

    def test_enable_nonexistent_raises(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        with pytest.raises(PolicyRuleNotFoundError):
            reg.enable("nonexistent")


# ===========================================================================
# PolicyEngine
# ===========================================================================

class TestPolicyEngine:
    @pytest.mark.asyncio
    async def test_all_pass(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.is_allowed is True
        assert len(decision.rule_results) == 1

    @pytest.mark.asyncio
    async def test_fail_produces_deny(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_FailRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.is_denied is True

    @pytest.mark.asyncio
    async def test_warning_produces_requires_approval(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_WarnRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.requires_approval is True

    @pytest.mark.asyncio
    async def test_mixed_fail_overrides_warning(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_WarnRule())
        reg.register(_FailRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.is_denied is True

    @pytest.mark.asyncio
    async def test_empty_rules_allows(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.is_allowed is True

    @pytest.mark.asyncio
    async def test_disabled_rule_skipped(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_DisabledRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.is_allowed is True
        assert decision.rule_results[0].is_skipped is True

    @pytest.mark.asyncio
    async def test_exception_rule_handled(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_ExceptionRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.is_denied is True
        assert "boom" in decision.rule_results[0].message

    @pytest.mark.asyncio
    async def test_deterministic_ordering(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_LowPriority())
        reg.register(_HighPriority())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        names = [r.rule_name for r in decision.rule_results]
        assert names == ["high_priority", "low_priority"]

    @pytest.mark.asyncio
    async def test_explanation_allow(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert "passed" in decision.explanation.lower()

    @pytest.mark.asyncio
    async def test_explanation_deny(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_FailRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert "denied" in decision.explanation.lower()
        assert "always_fail" in decision.explanation

    @pytest.mark.asyncio
    async def test_explanation_requires_approval(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_WarnRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert "approval" in decision.explanation.lower()

    @pytest.mark.asyncio
    async def test_processing_time_recorded(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.processing_time_ms >= 0

    @pytest.mark.asyncio
    async def test_metadata_populated(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.metadata["intent_id"] == intent.intent_id
        assert decision.metadata["rule_count"] == 1

    @pytest.mark.asyncio
    async def test_to_dict(self) -> None:
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        engine = PolicyEngine(registry=reg)
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        d = decision.to_dict()
        assert d["decision"] == "allow"
        assert len(d["rule_results"]) == 1


# ===========================================================================
# PolicyEngine events
# ===========================================================================

class TestPolicyEngineEvents:
    @pytest.mark.asyncio
    async def test_publishes_started_and_completed(self) -> None:
        bus = EventBus()
        started: list[Event] = []
        completed: list[Event] = []
        bus.subscribe("policy.evaluation.started", lambda e: started.append(e))
        bus.subscribe("policy.evaluation.completed", lambda e: completed.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        engine = PolicyEngine(registry=reg, event_bus=bus, publisher=publisher)
        intent = _make_intent()
        await engine.evaluate(intent)
        assert len(started) == 1
        assert started[0].data["intent_id"] == intent.intent_id
        assert len(completed) == 1
        assert completed[0].data["decision"] == "allow"

    @pytest.mark.asyncio
    async def test_publishes_denied_event(self) -> None:
        bus = EventBus()
        denied_events: list[Event] = []
        bus.subscribe("policy.denied", lambda e: denied_events.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_FailRule())
        engine = PolicyEngine(registry=reg, event_bus=bus, publisher=publisher)
        intent = _make_intent()
        await engine.evaluate(intent)
        assert len(denied_events) == 1
        assert denied_events[0].data["intent_id"] == intent.intent_id

    @pytest.mark.asyncio
    async def test_publishes_requires_approval_event(self) -> None:
        bus = EventBus()
        approval_events: list[Event] = []
        bus.subscribe("policy.requires_approval", lambda e: approval_events.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_WarnRule())
        engine = PolicyEngine(registry=reg, event_bus=bus, publisher=publisher)
        intent = _make_intent()
        await engine.evaluate(intent)
        assert len(approval_events) == 1

    @pytest.mark.asyncio
    async def test_no_denied_on_allow(self) -> None:
        bus = EventBus()
        denied_events: list[Event] = []
        bus.subscribe("policy.denied", lambda e: denied_events.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        reg = PolicyRegistry(load_builtins=False)
        reg.register(_PassRule())
        engine = PolicyEngine(registry=reg, event_bus=bus, publisher=publisher)
        intent = _make_intent()
        await engine.evaluate(intent)
        assert len(denied_events) == 0


# ===========================================================================
# PolicyEngine with built-in rules
# ===========================================================================

class TestPolicyEngineWithBuiltins:
    @pytest.mark.asyncio
    async def test_fresh_intent_allows(self) -> None:
        engine = PolicyEngine()
        intent = _make_intent(
            status=IntentStatus.DRAFT,
            metadata={"event_version": "1"},
        )
        ctx = PolicyContext(
            intent=intent,
            correlation_id="c1",
            evaluated_at=intent.created_at + timedelta(minutes=1),
        )
        # Override the context timing by evaluating directly through engine
        decision = await engine.evaluate(
            intent,
            correlation_id="c1",
        )
        assert decision.is_allowed is True

    @pytest.mark.asyncio
    async def test_completed_intent_denies(self) -> None:
        engine = PolicyEngine()
        intent = _make_intent(status=IntentStatus.COMPLETED)
        decision = await engine.evaluate(intent)
        assert decision.is_denied is True

    @pytest.mark.asyncio
    async def test_no_correlation_warns(self) -> None:
        engine = PolicyEngine()
        intent = _make_intent()
        decision = await engine.evaluate(intent)
        assert decision.requires_approval is True
        warning_names = [r.rule_name for r in decision.warning_rules]
        assert "correlation_id_exists" in warning_names

    @pytest.mark.asyncio
    async def test_no_metadata_warns(self) -> None:
        engine = PolicyEngine()
        intent = _make_intent(metadata={})
        decision = await engine.evaluate(intent, correlation_id="c1")
        assert decision.requires_approval is True
        warning_names = [r.rule_name for r in decision.warning_rules]
        assert "metadata_present" in warning_names
