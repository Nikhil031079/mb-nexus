"""Tests for the Approval Framework — Sprint 3 Milestone 4."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import pytest

from app.core.approval.chain import ApprovalChain, ApprovalLevel
from app.core.approval.context import ApprovalContext
from app.core.approval.engine import ApprovalEngine
from app.core.approval.events import (
    ApprovalCompleted,
    ApprovalDelegated,
    ApprovalGranted,
    ApprovalRejected,
    ApprovalRequested,
)
from app.core.approval.exceptions import (
    ApprovalAlreadyDecidedError,
    ApprovalChainNotRegisteredError,
    ApprovalConflictError,
    ApprovalError,
    ApprovalExpiredError,
    ApprovalInvalidTransitionError,
    ApprovalRequestNotFoundError,
)
from app.core.approval.models import ApprovalRequest, ApprovalStatus
from app.core.approval.registry import ApprovalRegistry
from app.core.approval.repository import ApprovalRepository
from app.core.approval.request import ApprovalDecision, ApprovalDecisionValue
from app.core.events.bus import Event, EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.events.serializer import EventSerializer
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.models import Intent
from app.core.policy.decision import DecisionValue, PolicyDecision
from app.core.policy.result import RuleResult, RuleStatus


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_intent(**overrides: object) -> Intent:
    defaults: dict[str, object] = {
        "intent_type": "inventory.stock_adjustment",
        "description": "Adjust stock",
        "source": IntentSource.USER,
        "status": IntentStatus.PENDING,
        "priority": IntentPriority.NORMAL,
        "created_by": "user1",
        "tenant_id": "t1",
        "action_payload": {"product_id": "p1", "quantity": "50"},
        "metadata": {"event_version": "1"},
    }
    defaults.update(overrides)
    return Intent(**defaults)  # type: ignore[arg-type]


def _make_chain(intent_type: str = "inventory.stock_adjustment", **overrides: object) -> ApprovalChain:
    return ApprovalChain(
        intent_type=intent_type,
        levels=(
            ApprovalLevel(level=0, role="inventory_manager", approval_required=True),
        ),
        description="Single inventory manager approval",
        **overrides,
    )


def _make_multi_level_chain() -> ApprovalChain:
    return ApprovalChain(
        intent_type="inventory.stock_adjustment",
        levels=(
            ApprovalLevel(level=0, role="inventory_manager", approval_required=True),
            ApprovalLevel(level=1, role="finance_admin", approval_required=True),
        ),
        description="Two-level sequential approval",
    )


def _make_decision(
    approver_id: str = "approver1",
    decision: ApprovalDecisionValue = ApprovalDecisionValue.APPROVE,
    comment: str = "",
) -> ApprovalDecision:
    return ApprovalDecision(
        approver_id=approver_id,
        decision=decision,
        comment=comment,
    )


def _make_engine(
    chain: ApprovalChain | None = None,
) -> ApprovalEngine:
    event_bus = EventBus()
    event_registry = EventRegistry()
    event_serializer = EventSerializer(registry=event_registry)
    publisher = DomainEventPublisher(event_bus=event_bus, serializer=event_serializer)

    registry = ApprovalRegistry()
    if chain is not None:
        registry.register(chain)
    else:
        registry.register(_make_chain())

    repository = ApprovalRepository()

    return ApprovalEngine(
        registry=registry,
        repository=repository,
        publisher=publisher,
    )


# ===========================================================================
# ApprovalDecisionValue
# ===========================================================================

class TestApprovalDecisionValue:
    def test_values(self) -> None:
        assert ApprovalDecisionValue.APPROVE.value == "approve"
        assert ApprovalDecisionValue.REJECT.value == "reject"
        assert ApprovalDecisionValue.DELEGATE.value == "delegate"
        assert ApprovalDecisionValue.REQUEST_CHANGES.value == "request_changes"

    def test_all_values(self) -> None:
        assert len(ApprovalDecisionValue) == 4


# ===========================================================================
# ApprovalDecision
# ===========================================================================

class TestApprovalDecision:
    def test_defaults(self) -> None:
        decision = ApprovalDecision()
        assert decision.approver_id == ""
        assert decision.decision == ApprovalDecisionValue.APPROVE
        assert decision.comment == ""
        assert decision.metadata == {}

    def test_approve_properties(self) -> None:
        d = ApprovalDecision(decision=ApprovalDecisionValue.APPROVE)
        assert d.is_approved is True
        assert d.is_rejected is False
        assert d.is_delegated is False
        assert d.is_changes_requested is False

    def test_reject_properties(self) -> None:
        d = ApprovalDecision(decision=ApprovalDecisionValue.REJECT)
        assert d.is_approved is False
        assert d.is_rejected is True

    def test_delegate_properties(self) -> None:
        d = ApprovalDecision(decision=ApprovalDecisionValue.DELEGATE, comment="user2")
        assert d.is_delegated is True
        assert d.comment == "user2"

    def test_changes_requested_properties(self) -> None:
        d = ApprovalDecision(decision=ApprovalDecisionValue.REQUEST_CHANGES, comment="Fix amount")
        assert d.is_changes_requested is True

    def test_frozen(self) -> None:
        d = ApprovalDecision()
        with pytest.raises(AttributeError):
            d.approver_id = "other"  # type: ignore[misc]


# ===========================================================================
# ApprovalLevel
# ===========================================================================

class TestApprovalLevel:
    def test_defaults(self) -> None:
        lv = ApprovalLevel()
        assert lv.level == 0
        assert lv.role == ""
        assert lv.user_id == ""
        assert lv.approval_required is True

    def test_custom(self) -> None:
        lv = ApprovalLevel(level=1, role="manager", user_id="u1", approval_required=False)
        assert lv.level == 1
        assert lv.role == "manager"
        assert lv.user_id == "u1"
        assert lv.approval_required is False


# ===========================================================================
# ApprovalChain
# ===========================================================================

class TestApprovalChain:
    def test_defaults(self) -> None:
        chain = ApprovalChain()
        assert chain.intent_type == ""
        assert chain.levels == ()
        assert chain.description == ""

    def test_level_count(self) -> None:
        chain = _make_chain()
        assert chain.level_count == 1

    def test_required_levels(self) -> None:
        chain = _make_chain()
        required = chain.required_levels
        assert len(required) == 1
        assert required[0].level == 0

    def test_required_level_count(self) -> None:
        chain = _make_chain()
        assert chain.required_level_count == 1

    def test_get_level(self) -> None:
        chain = _make_chain()
        lv = chain.get_level(0)
        assert lv is not None
        assert lv.role == "inventory_manager"

    def test_get_level_not_found(self) -> None:
        chain = _make_chain()
        assert chain.get_level(99) is None

    def test_multi_level(self) -> None:
        chain = _make_multi_level_chain()
        assert chain.level_count == 2
        assert chain.required_level_count == 2


# ===========================================================================
# ApprovalStatus
# ===========================================================================

class TestApprovalStatus:
    def test_values(self) -> None:
        assert ApprovalStatus.PENDING.value == "pending"
        assert ApprovalStatus.APPROVED.value == "approved"
        assert ApprovalStatus.REJECTED.value == "rejected"
        assert ApprovalStatus.CANCELLED.value == "cancelled"
        assert ApprovalStatus.EXPIRED.value == "expired"

    def test_all_statuses(self) -> None:
        assert len(ApprovalStatus) == 5


# ===========================================================================
# ApprovalRequest
# ===========================================================================

class TestApprovalRequest:
    def test_defaults(self) -> None:
        req = ApprovalRequest()
        assert req.id == ""
        assert req.intent_id == ""
        assert req.status == ApprovalStatus.PENDING
        assert req.current_level == 0
        assert req.decision_count == 0
        assert req.has_expiry is False
        assert req.is_terminal is False

    def test_status_properties(self) -> None:
        assert ApprovalRequest(status=ApprovalStatus.PENDING).is_pending is True
        assert ApprovalRequest(status=ApprovalStatus.APPROVED).is_approved is True
        assert ApprovalRequest(status=ApprovalStatus.REJECTED).is_rejected is True
        assert ApprovalRequest(status=ApprovalStatus.CANCELLED).is_cancelled is True
        assert ApprovalRequest(status=ApprovalStatus.EXPIRED).is_expired is True

    def test_terminal_states(self) -> None:
        for s in (ApprovalStatus.APPROVED, ApprovalStatus.REJECTED, ApprovalStatus.CANCELLED, ApprovalStatus.EXPIRED):
            req = ApprovalRequest(status=s)
            assert req.is_terminal is True
        assert ApprovalRequest(status=ApprovalStatus.PENDING).is_terminal is False

    def test_is_expired_now(self) -> None:
        past = datetime.now(UTC) - timedelta(hours=1)
        req = ApprovalRequest(expires_at=past)
        assert req.is_expired_now() is True

        future = datetime.now(UTC) + timedelta(hours=1)
        req2 = ApprovalRequest(expires_at=future)
        assert req2.is_expired_now() is False

        req3 = ApprovalRequest()
        assert req3.is_expired_now() is False


# ===========================================================================
# ApprovalRepository
# ===========================================================================

class TestApprovalRepository:
    def test_save_and_get(self) -> None:
        repo = ApprovalRepository()
        req = ApprovalRequest(id="r1", intent_id="i1")
        repo.save(req)
        loaded = repo.get("r1")
        assert loaded is not None
        assert loaded.intent_id == "i1"

    def test_get_not_found(self) -> None:
        repo = ApprovalRepository()
        assert repo.get("nonexistent") is None

    def test_get_by_intent_id(self) -> None:
        repo = ApprovalRepository()
        repo.save(ApprovalRequest(id="r1", intent_id="i1"))
        repo.save(ApprovalRequest(id="r2", intent_id="i2"))
        found = repo.get_by_intent_id("i2")
        assert found is not None
        assert found.id == "r2"

    def test_get_by_intent_id_not_found(self) -> None:
        repo = ApprovalRepository()
        assert repo.get_by_intent_id("nonexistent") is None

    def test_delete(self) -> None:
        repo = ApprovalRepository()
        repo.save(ApprovalRequest(id="r1", intent_id="i1"))
        assert repo.delete("r1") is True
        assert repo.get("r1") is None
        assert repo.delete("r1") is False

    def test_list_requests(self) -> None:
        repo = ApprovalRepository()
        repo.save(ApprovalRequest(id="r1", intent_id="i1", status=ApprovalStatus.PENDING, created_by="u1"))
        repo.save(ApprovalRequest(id="r2", intent_id="i2", status=ApprovalStatus.APPROVED, created_by="u2"))
        repo.save(ApprovalRequest(id="r3", intent_id="i3", status=ApprovalStatus.PENDING, created_by="u1"))

        pending = repo.list_requests(status=ApprovalStatus.PENDING)
        assert len(pending) == 2

        by_user = repo.list_requests(created_by="u2")
        assert len(by_user) == 1

    def test_list_pending(self) -> None:
        repo = ApprovalRepository()
        repo.save(ApprovalRequest(id="r1", intent_id="i1", status=ApprovalStatus.PENDING))
        repo.save(ApprovalRequest(id="r2", intent_id="i2", status=ApprovalStatus.APPROVED))
        assert len(repo.list_pending()) == 1

    def test_count(self) -> None:
        repo = ApprovalRepository()
        repo.save(ApprovalRequest(id="r1", intent_id="i1", status=ApprovalStatus.PENDING))
        repo.save(ApprovalRequest(id="r2", intent_id="i2", status=ApprovalStatus.APPROVED))
        assert repo.count() == 2
        assert repo.count(status=ApprovalStatus.PENDING) == 1

    def test_clear(self) -> None:
        repo = ApprovalRepository()
        repo.save(ApprovalRequest(id="r1", intent_id="i1"))
        repo.clear()
        assert repo.count() == 0


# ===========================================================================
# ApprovalRegistry
# ===========================================================================

class TestApprovalRegistry:
    def test_register_and_resolve(self) -> None:
        registry = ApprovalRegistry()
        chain = _make_chain()
        registry.register(chain)
        resolved = registry.resolve("inventory.stock_adjustment")
        assert resolved is not None
        assert resolved.intent_type == "inventory.stock_adjustment"

    def test_resolve_not_found(self) -> None:
        registry = ApprovalRegistry()
        assert registry.resolve("nonexistent") is None

    def test_register_duplicate(self) -> None:
        registry = ApprovalRegistry()
        registry.register(_make_chain())
        with pytest.raises(ApprovalConflictError):
            registry.register(_make_chain())

    def test_unregister(self) -> None:
        registry = ApprovalRegistry()
        registry.register(_make_chain())
        registry.unregister("inventory.stock_adjustment")
        assert registry.resolve("inventory.stock_adjustment") is None

    def test_unregister_not_found(self) -> None:
        registry = ApprovalRegistry()
        with pytest.raises(ApprovalChainNotRegisteredError):
            registry.unregister("nonexistent")

    def test_has(self) -> None:
        registry = ApprovalRegistry()
        assert registry.has("inventory.stock_adjustment") is False
        registry.register(_make_chain())
        assert registry.has("inventory.stock_adjustment") is True

    def test_list_chains(self) -> None:
        registry = ApprovalRegistry()
        registry.register(_make_chain())
        chains = registry.list_chains()
        assert len(chains) == 1

    def test_list_intent_types(self) -> None:
        registry = ApprovalRegistry()
        registry.register(_make_chain())
        types = registry.list_intent_types()
        assert types == ["inventory.stock_adjustment"]

    def test_count(self) -> None:
        registry = ApprovalRegistry()
        assert registry.count() == 0
        registry.register(_make_chain())
        assert registry.count() == 1

    def test_clear(self) -> None:
        registry = ApprovalRegistry()
        registry.register(_make_chain())
        registry.clear()
        assert registry.count() == 0


# ===========================================================================
# ApprovalContext
# ===========================================================================

class TestApprovalContext:
    def test_defaults(self) -> None:
        ctx = ApprovalContext()
        assert ctx.intent is not None
        assert ctx.decision is not None
        ctx2 = ApprovalContext()
        assert ctx2.approval_request is not None

    def test_custom(self) -> None:
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.ALLOW)
        req = ApprovalRequest(id="r1")
        ctx = ApprovalContext(
            intent=intent,
            decision=decision,
            approval_request=req,
            user_id="u1",
            tenant_id="t1",
        )
        assert ctx.user_id == "u1"
        assert ctx.tenant_id == "t1"


# ===========================================================================
# ApprovalEngine
# ===========================================================================

class TestApprovalEngine:
    @pytest.mark.asyncio
    async def test_receive_allow(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.ALLOW)
        result = await engine.receive(intent, decision)
        assert result is None

    @pytest.mark.asyncio
    async def test_receive_deny_raises(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.DENY, explanation="Not allowed")
        with pytest.raises(ApprovalInvalidTransitionError):
            await engine.receive(intent, decision)

    @pytest.mark.asyncio
    async def test_receive_requires_approval_creates_request(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL, explanation="Needs review")
        request = await engine.receive(intent, decision)
        assert request is not None
        assert request.status == ApprovalStatus.PENDING
        assert request.intent_id == intent.intent_id

    @pytest.mark.asyncio
    async def test_receive_no_chain_raises(self) -> None:
        engine = _make_engine()
        # Register a chain for a different intent type
        engine.registry.clear()
        engine.registry.register(ApprovalChain(
            intent_type="other.type",
            levels=(ApprovalLevel(level=0, role="admin"),),
        ))
        intent = _make_intent(intent_type="inventory.stock_adjustment")
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        with pytest.raises(ApprovalChainNotRegisteredError):
            await engine.receive(intent, decision)

    @pytest.mark.asyncio
    async def test_receive_duplicate_pending_raises(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        await engine.receive(intent, decision)
        with pytest.raises(ApprovalConflictError):
            await engine.receive(intent, decision)


# ===========================================================================
# ApprovalEngine — submit_decision
# ===========================================================================

class TestApprovalEngineSubmitDecision:
    @pytest.mark.asyncio
    async def test_approve_single_level(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)
        assert request is not None

        approve = _make_decision(approver_id="mgr1")
        updated = await engine.submit_decision(request.id, approve)
        assert updated.is_approved
        assert updated.decision_count == 1

    @pytest.mark.asyncio
    async def test_reject(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        reject = _make_decision(decision=ApprovalDecisionValue.REJECT, comment="Denied")
        updated = await engine.submit_decision(request.id, reject)
        assert updated.is_rejected

    @pytest.mark.asyncio
    async def test_delegate(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        delegate = _make_decision(
            decision=ApprovalDecisionValue.DELEGATE,
            approver_id="mgr1",
            comment="user2",
        )
        updated = await engine.submit_decision(request.id, delegate)
        assert updated.decision_count == 1

    @pytest.mark.asyncio
    async def test_request_changes(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        changes = _make_decision(
            decision=ApprovalDecisionValue.REQUEST_CHANGES,
            comment="Please verify quantity",
        )
        updated = await engine.submit_decision(request.id, changes)
        assert updated.is_pending

    @pytest.mark.asyncio
    async def test_not_found(self) -> None:
        engine = _make_engine()
        approve = _make_decision()
        with pytest.raises(ApprovalRequestNotFoundError):
            await engine.submit_decision("nonexistent", approve)

    @pytest.mark.asyncio
    async def test_already_decided(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        # Approve to terminal state
        approve = _make_decision()
        await engine.submit_decision(request.id, approve)

        # Second decision should fail
        with pytest.raises(ApprovalAlreadyDecidedError):
            await engine.submit_decision(request.id, approve)

    @pytest.mark.asyncio
    async def test_expired(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        # Manually expire the request
        engine.repository.get(request.id).expires_at = datetime.now(UTC) - timedelta(hours=1)

        approve = _make_decision()
        with pytest.raises(ApprovalExpiredError):
            await engine.submit_decision(request.id, approve)


# ===========================================================================
# ApprovalEngine — multi-level sequential approval
# ===========================================================================

class TestApprovalEngineMultiLevel:
    @pytest.mark.asyncio
    async def test_two_level_approval(self) -> None:
        chain = _make_multi_level_chain()
        engine = _make_engine(chain=chain)
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)
        assert request is not None
        assert request.current_level == 0

        # Level 0 approves
        approve0 = _make_decision(approver_id="mgr1")
        updated = await engine.submit_decision(request.id, approve0)
        assert updated.is_pending
        assert updated.current_level == 1

        # Level 1 approves → fully approved
        approve1 = _make_decision(approver_id="finance1")
        updated = await engine.submit_decision(request.id, approve1)
        assert updated.is_approved
        assert updated.decision_count == 2

    @pytest.mark.asyncio
    async def test_rejection_at_level_1(self) -> None:
        chain = _make_multi_level_chain()
        engine = _make_engine(chain=chain)
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        # Level 0 approves
        approve0 = _make_decision(approver_id="mgr1")
        await engine.submit_decision(request.id, approve0)

        # Level 1 rejects
        reject1 = _make_decision(approver_id="finance1", decision=ApprovalDecisionValue.REJECT)
        updated = await engine.submit_decision(request.id, reject1)
        assert updated.is_rejected


# ===========================================================================
# ApprovalEngine — cancel
# ===========================================================================

class TestApprovalEngineCancel:
    @pytest.mark.asyncio
    async def test_cancel_pending(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        cancelled = await engine.cancel(request.id, user_id="admin")
        assert cancelled.is_cancelled

    @pytest.mark.asyncio
    async def test_cancel_not_found(self) -> None:
        engine = _make_engine()
        with pytest.raises(ApprovalRequestNotFoundError):
            await engine.cancel("nonexistent")

    @pytest.mark.asyncio
    async def test_cancel_terminal_raises(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        approve = _make_decision()
        await engine.submit_decision(request.id, approve)

        with pytest.raises(ApprovalAlreadyDecidedError):
            await engine.cancel(request.id)


# ===========================================================================
# ApprovalEngine — get/list
# ===========================================================================

class TestApprovalEngineGetList:
    @pytest.mark.asyncio
    async def test_get_request(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        found = engine.get_request(request.id)
        assert found is not None
        assert found.id == request.id

    @pytest.mark.asyncio
    async def test_get_request_by_intent(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        found = engine.get_request_by_intent(intent.intent_id)
        assert found is not None

    @pytest.mark.asyncio
    async def test_list_pending(self) -> None:
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        await engine.receive(intent, decision)

        pending = engine.list_pending()
        assert len(pending) == 1


# ===========================================================================
# Domain Events
# ===========================================================================

class TestApprovalEvents:
    @pytest.mark.asyncio
    async def test_events_published(self) -> None:
        event_bus = EventBus()
        event_registry = EventRegistry()
        event_serializer = EventSerializer(registry=event_registry)
        publisher = DomainEventPublisher(event_bus=event_bus, serializer=event_serializer)

        received_events: list[Event] = []

        def on_event(event: Event) -> None:
            received_events.append(event)

        for et in ("approval.requested", "approval.granted", "approval.rejected",
                    "approval.delegated", "approval.completed"):
            event_bus.subscribe(et, on_event)

        registry = ApprovalRegistry()
        registry.register(_make_chain())
        repository = ApprovalRepository()

        engine = ApprovalEngine(
            registry=registry,
            repository=repository,
            publisher=publisher,
        )

        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)

        approve = _make_decision()
        await engine.submit_decision(request.id, approve)

        event_types = [e.event_type for e in received_events]
        assert "approval.requested" in event_types
        assert "approval.granted" in event_types
        assert "approval.completed" in event_types

    def test_event_dataclass_fields(self) -> None:
        req_event = ApprovalRequested(
            approval_request_id="apr1",
            intent_id="i1",
            intent_type="inventory.stock_adjustment",
            required_levels=1,
            aggregate_type="intent",
            aggregate_id="i1",
        )
        assert req_event.event_type == "approval.requested"
        assert req_event.approval_request_id == "apr1"

        granted = ApprovalGranted(
            approval_request_id="apr1",
            intent_id="i1",
            approver_id="mgr1",
            level=0,
        )
        assert granted.event_type == "approval.granted"

        rejected = ApprovalRejected(
            approval_request_id="apr1",
            intent_id="i1",
            approver_id="mgr1",
            reason="Denied",
        )
        assert rejected.event_type == "approval.rejected"

        delegated = ApprovalDelegated(
            approval_request_id="apr1",
            intent_id="i1",
            approver_id="mgr1",
            delegated_to="user2",
        )
        assert delegated.event_type == "approval.delegated"

        completed = ApprovalCompleted(
            approval_request_id="apr1",
            intent_id="i1",
            intent_type="inventory.stock_adjustment",
            total_decisions=2,
        )
        assert completed.event_type == "approval.completed"


# ===========================================================================
# Exceptions
# ===========================================================================

class TestApprovalExceptions:
    def test_hierarchy(self) -> None:
        assert issubclass(ApprovalError, Exception)
        assert issubclass(ApprovalRequestNotFoundError, ApprovalError)
        assert issubclass(ApprovalConflictError, ApprovalError)
        assert issubclass(ApprovalChainNotRegisteredError, ApprovalError)
        assert issubclass(ApprovalInvalidTransitionError, ApprovalError)
        assert issubclass(ApprovalExpiredError, ApprovalError)
        assert issubclass(ApprovalAlreadyDecidedError, ApprovalError)

    def test_message(self) -> None:
        exc = ApprovalError("test")
        assert str(exc) == "test"


# ===========================================================================
# Integration: full flow
# ===========================================================================

class TestApprovalIntegration:
    @pytest.mark.asyncio
    async def test_full_single_level_flow(self) -> None:
        """Test complete flow: receive → approve → verify."""
        engine = _make_engine()
        intent = _make_intent()
        decision = PolicyDecision(
            decision=DecisionValue.REQUIRES_APPROVAL,
            explanation="High-value adjustment",
        )

        request = await engine.receive(intent, decision)
        assert request is not None
        assert request.status == ApprovalStatus.PENDING
        assert request.approval_chain.required_level_count == 1

        approve = _make_decision(approver_id="inventory_manager_1")
        updated = await engine.submit_decision(request.id, approve)

        assert updated.is_approved
        assert updated.decision_count == 1
        assert updated.decisions[0].is_approved

    @pytest.mark.asyncio
    async def test_full_multi_level_flow(self) -> None:
        """Test complete two-level flow: receive → approve L0 → approve L1."""
        chain = _make_multi_level_chain()
        engine = _make_engine(chain=chain)
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)

        request = await engine.receive(intent, decision)
        assert request.current_level == 0

        approve0 = _make_decision(approver_id="mgr1")
        await engine.submit_decision(request.id, approve0)

        approve1 = _make_decision(approver_id="finance1")
        final = await engine.submit_decision(request.id, approve1)

        assert final.is_approved
        assert final.current_level == 2
        assert final.decision_count == 2

    @pytest.mark.asyncio
    async def test_reject_halts_flow(self) -> None:
        """Test that rejection prevents further approvals."""
        chain = _make_multi_level_chain()
        engine = _make_engine(chain=chain)
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)

        request = await engine.receive(intent, decision)

        approve0 = _make_decision(approver_id="mgr1")
        await engine.submit_decision(request.id, approve0)

        reject1 = _make_decision(
            approver_id="finance1",
            decision=ApprovalDecisionValue.REJECT,
            comment="Budget exceeded",
        )
        final = await engine.submit_decision(request.id, reject1)
        assert final.is_rejected
        assert final.decision_count == 2
