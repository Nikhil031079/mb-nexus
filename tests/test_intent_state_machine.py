"""Tests for IntentStateMachine and IntentRepository.update_status."""

from __future__ import annotations

import pytest

from app.core.events.bus import Event, EventBus
from app.core.intent.enums import IntentStatus, IntentSource
from app.core.intent.exceptions import IntentStateError
from app.core.intent.models import Intent
from app.core.intent.repository import IntentRepository
from app.core.intent.state_machine import IntentStateMachine


def _make_intent(
    status: IntentStatus = IntentStatus.DRAFT,
    intent_id: str = "test-intent",
) -> Intent:
    return Intent(
        intent_id=intent_id,
        intent_type="order.create",
        description="Create order",
        source=IntentSource.AI,
        status=status,
        created_by="user1",
        action_payload={"product_id": "p1"},
    )


def _make_sm(
    event_bus: EventBus | None = None,
    repository: IntentRepository | None = None,
) -> IntentStateMachine:
    return IntentStateMachine(
        event_bus=event_bus or EventBus(),
        repository=repository or IntentRepository(),
    )


# ---------------------------------------------------------------------------
# IntentRepository.update_status tests
# ---------------------------------------------------------------------------


class TestIntentRepositoryUpdateStatus:
    @pytest.mark.asyncio
    async def test_update_status(self) -> None:
        repo = IntentRepository()
        intent = _make_intent()
        await repo.add(intent)
        updated = await repo.update_status("test-intent", IntentStatus.PENDING)
        assert updated.status == IntentStatus.PENDING
        assert updated.updated_at >= intent.updated_at

    @pytest.mark.asyncio
    async def test_update_status_preserves_other_fields(self) -> None:
        repo = IntentRepository()
        intent = _make_intent()
        await repo.add(intent)
        updated = await repo.update_status("test-intent", IntentStatus.APPROVED)
        assert updated.intent_type == "order.create"
        assert updated.description == "Create order"
        assert updated.source == IntentSource.AI
        assert updated.created_by == "user1"
        assert updated.action_payload == {"product_id": "p1"}

    @pytest.mark.asyncio
    async def test_update_status_not_found(self) -> None:
        repo = IntentRepository()
        with pytest.raises(Exception):
            await repo.update_status("nonexistent", IntentStatus.PENDING)


# ---------------------------------------------------------------------------
# IntentStateMachine basic lifecycle
# ---------------------------------------------------------------------------


class TestIntentStateMachineLifecycle:
    @pytest.mark.asyncio
    async def test_happy_path_draft_to_completed(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)

        r1 = await sm.transition(intent, "submit")
        assert r1.success is True
        assert r1.new_state == "pending"

        r2 = await sm.transition(intent, "approve")
        assert r2.success is True
        assert r2.new_state == "approved"

        r3 = await sm.transition(intent, "execute")
        assert r3.success is True
        assert r3.new_state == "executing"

        r4 = await sm.transition(intent, "complete")
        assert r4.success is True
        assert r4.new_state == "completed"

        # Verify persisted
        updated = await repo.get_by_id("test-intent")
        assert updated is not None
        assert updated.status == IntentStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_draft_to_pending(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        result = await sm.transition(intent, "submit")
        assert result.success is True
        assert result.old_state == "draft"
        assert result.new_state == "pending"

    @pytest.mark.asyncio
    async def test_pending_to_approved(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.PENDING)
        await repo.add(intent)
        result = await sm.transition(intent, "approve")
        assert result.success is True
        assert result.new_state == "approved"

    @pytest.mark.asyncio
    async def test_pending_to_rejected(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.PENDING)
        await repo.add(intent)
        result = await sm.transition(intent, "reject", payload={"reason": "bad"})
        assert result.success is True
        assert result.new_state == "rejected"

    @pytest.mark.asyncio
    async def test_pending_to_cancelled(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.PENDING)
        await repo.add(intent)
        result = await sm.transition(intent, "cancel", payload={"reason": "changed"})
        assert result.success is True
        assert result.new_state == "cancelled"

    @pytest.mark.asyncio
    async def test_approved_to_executing(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.APPROVED)
        await repo.add(intent)
        result = await sm.transition(intent, "execute")
        assert result.success is True
        assert result.new_state == "executing"

    @pytest.mark.asyncio
    async def test_executing_to_completed(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.EXECUTING)
        await repo.add(intent)
        result = await sm.transition(intent, "complete")
        assert result.success is True
        assert result.new_state == "completed"

    @pytest.mark.asyncio
    async def test_executing_to_failed(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.EXECUTING)
        await repo.add(intent)
        result = await sm.transition(intent, "fail")
        assert result.success is True
        assert result.new_state == "failed"

    @pytest.mark.asyncio
    async def test_executing_to_cancelled(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.EXECUTING)
        await repo.add(intent)
        result = await sm.transition(intent, "cancel", payload={"reason": "timeout"})
        assert result.success is True
        assert result.new_state == "cancelled"


# ---------------------------------------------------------------------------
# Invalid transitions
# ---------------------------------------------------------------------------


class TestIntentStateMachineInvalidTransitions:
    @pytest.mark.asyncio
    async def test_invalid_transition_raises(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        with pytest.raises(IntentStateError):
            await sm.transition(intent, "approve")  # draft -> approved is not valid

    @pytest.mark.asyncio
    async def test_draft_to_executing_raises(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        with pytest.raises(IntentStateError):
            await sm.transition(intent, "execute")

    @pytest.mark.asyncio
    async def test_terminal_blocks_transition(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.COMPLETED)
        await repo.add(intent)
        with pytest.raises(IntentStateError):
            await sm.transition(intent, "submit")


# ---------------------------------------------------------------------------
# Guard behavior
# ---------------------------------------------------------------------------


class TestIntentStateMachineGuards:
    @pytest.mark.asyncio
    async def test_reject_requires_reason(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.PENDING)
        await repo.add(intent)
        result = await sm.transition(intent, "reject")
        assert result.success is False
        assert result.guard_failures
        assert any("reason" in f.lower() for f in result.guard_failures)

    @pytest.mark.asyncio
    async def test_reject_with_reason_succeeds(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.PENDING)
        await repo.add(intent)
        result = await sm.transition(intent, "reject", payload={"reason": "no"})
        assert result.success is True

    @pytest.mark.asyncio
    async def test_cancel_requires_reason(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent(status=IntentStatus.PENDING)
        await repo.add(intent)
        result = await sm.transition(intent, "cancel")
        assert result.success is False

    @pytest.mark.asyncio
    async def test_custom_guard(self) -> None:
        def deny_all(ctx: TransitionContext) -> str:
            return "not allowed"

        repo = IntentRepository()
        sm = IntentStateMachine(
            event_bus=EventBus(),
            repository=repo,
            guards={"submit": [deny_all]},
        )
        intent = _make_intent()
        await repo.add(intent)
        result = await sm.transition(intent, "submit")
        assert result.success is False
        assert "not allowed" in result.guard_failures


# ---------------------------------------------------------------------------
# Event publishing
# ---------------------------------------------------------------------------


class TestIntentStateMachineEvents:
    @pytest.mark.asyncio
    async def test_publishes_state_changed(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.state.changed", lambda e: received.append(e))
        repo = IntentRepository()
        sm = _make_sm(event_bus=bus, repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        await sm.transition(intent, "submit")
        assert len(received) == 1
        assert received[0].data["old_state"] == "draft"
        assert received[0].data["new_state"] == "pending"

    @pytest.mark.asyncio
    async def test_publishes_invalid_transition(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.invalid.transition", lambda e: received.append(e))
        repo = IntentRepository()
        sm = _make_sm(event_bus=bus, repository=repo)
        intent = _make_intent(status=IntentStatus.PENDING)
        await repo.add(intent)
        result = await sm.transition(intent, "reject")
        assert result.success is False
        assert len(received) == 1
        assert received[0].data["source"] == "pending"
        assert received[0].data["event"] == "reject"

    @pytest.mark.asyncio
    async def test_publishes_multiple_events_on_chain(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.state.changed", lambda e: received.append(e))
        repo = IntentRepository()
        sm = _make_sm(event_bus=bus, repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        await sm.transition(intent, "submit")
        await sm.transition(intent, "approve")
        await sm.transition(intent, "execute")
        assert len(received) == 3


# ---------------------------------------------------------------------------
# Machine state tracking
# ---------------------------------------------------------------------------


class TestIntentStateMachineTracking:
    @pytest.mark.asyncio
    async def test_get_state(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        assert sm.get_state(intent.intent_id) is None
        await sm.transition(intent, "submit")
        assert sm.get_state(intent.intent_id) == "pending"

    @pytest.mark.asyncio
    async def test_get_valid_events(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        await sm.transition(intent, "submit")
        events = sm.get_valid_events(intent.intent_id)
        assert "approve" in events
        assert "reject" in events
        assert "cancel" in events

    @pytest.mark.asyncio
    async def test_get_history(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        await sm.transition(intent, "submit")
        await sm.transition(intent, "approve")
        history = sm.get_history(intent.intent_id)
        assert len(history) == 2

    @pytest.mark.asyncio
    async def test_get_machine(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        assert sm.get_machine(intent.intent_id) is None
        await sm.transition(intent, "submit")
        assert sm.get_machine(intent.intent_id) is not None

    @pytest.mark.asyncio
    async def test_transition_by_id(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        result = await sm.transition_by_id("test-intent", "submit")
        assert result.success is True
        updated = await repo.get_by_id("test-intent")
        assert updated is not None
        assert updated.status == IntentStatus.PENDING


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


class TestIntentStateMachineExport:
    @pytest.mark.asyncio
    async def test_export_mermaid(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        await sm.transition(intent, "submit")
        mermaid = sm.export_mermaid(intent.intent_id)
        assert "stateDiagram-v2" in mermaid
        assert "draft" in mermaid
        assert "pending" in mermaid

    @pytest.mark.asyncio
    async def test_export_dot(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        await sm.transition(intent, "submit")
        dot = sm.export_dot(intent.intent_id)
        assert 'digraph "intent"' in dot

    @pytest.mark.asyncio
    async def test_export_text(self) -> None:
        repo = IntentRepository()
        sm = _make_sm(repository=repo)
        intent = _make_intent()
        await repo.add(intent)
        await sm.transition(intent, "submit")
        text = sm.export_text(intent.intent_id)
        assert "State Machine: intent" in text
