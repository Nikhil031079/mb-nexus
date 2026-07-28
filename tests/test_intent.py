"""Tests for Intent domain models, enums, repository, and engine."""

from __future__ import annotations

import pytest

from app.core.audit.service import AuditService
from app.core.events.bus import Event, EventBus
from app.core.intent.engine import IntentEngine
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.exceptions import (
    IntentNotFoundError,
    IntentValidationError,
)
from app.core.intent.models import Intent
from app.core.intent.repository import IntentRepository
from app.core.repositories.base import PageRequest


class TestIntentModel:
    def test_intent_creation_defaults(self) -> None:
        intent = Intent(intent_type="order.create")
        assert intent.intent_type == "order.create"
        assert intent.status == IntentStatus.DRAFT
        assert intent.priority == IntentPriority.NORMAL
        assert intent.source == IntentSource.USER
        assert intent.intent_id
        assert intent.created_at
        assert intent.updated_at

    def test_intent_frozen(self) -> None:
        intent = Intent(intent_type="order.create")
        try:
            intent.intent_type = "other"  # type: ignore[misc]
            raise AssertionError("Should have raised")
        except AttributeError:
            pass

    def test_intent_equality(self) -> None:
        i1 = Intent(intent_id="123", intent_type="test")
        i2 = Intent(intent_id="123", intent_type="test")
        assert i1 == i2

    def test_intent_inequality(self) -> None:
        i1 = Intent(intent_id="123")
        i2 = Intent(intent_id="456")
        assert i1 != i2

    def test_intent_hash(self) -> None:
        i1 = Intent(intent_id="123", intent_type="test")
        i2 = Intent(intent_id="123", intent_type="test")
        assert hash(i1) == hash(i2)

    def test_to_dict(self) -> None:
        intent = Intent(
            intent_type="order.create",
            description="Test",
            source=IntentSource.AI,
            created_by="user1",
        )
        d = intent.to_dict()
        assert d["intent_type"] == "order.create"
        assert d["description"] == "Test"
        assert d["source"] == "ai"
        assert d["created_by"] == "user1"
        assert d["status"] == "draft"
        assert d["priority"] == "normal"

    def test_to_dict_with_payload(self) -> None:
        intent = Intent(
            intent_type="order.create",
            action_payload={"product_id": "p1", "quantity": "10"},
            metadata={"source": "recommendation"},
        )
        d = intent.to_dict()
        assert d["action_payload"]["product_id"] == "p1"
        assert d["metadata"]["source"] == "recommendation"


class TestIntentEnums:
    def test_intent_status_values(self) -> None:
        assert IntentStatus.DRAFT.value == "draft"
        assert IntentStatus.PENDING.value == "pending"
        assert IntentStatus.APPROVED.value == "approved"
        assert IntentStatus.REJECTED.value == "rejected"
        assert IntentStatus.EXECUTING.value == "executing"
        assert IntentStatus.COMPLETED.value == "completed"
        assert IntentStatus.FAILED.value == "failed"
        assert IntentStatus.CANCELLED.value == "cancelled"

    def test_intent_priority_values(self) -> None:
        assert IntentPriority.LOW.value == "low"
        assert IntentPriority.NORMAL.value == "normal"
        assert IntentPriority.HIGH.value == "high"
        assert IntentPriority.URGENT.value == "urgent"

    def test_intent_source_values(self) -> None:
        assert IntentSource.AI.value == "ai"
        assert IntentSource.USER.value == "user"
        assert IntentSource.SYSTEM.value == "system"
        assert IntentSource.SCHEDULED.value == "scheduled"


class TestIntentRepository:
    @pytest.mark.asyncio
    async def test_add_and_get(self) -> None:
        repo = IntentRepository()
        intent = Intent(intent_id="test-1", intent_type="order.create")
        await repo.add(intent)
        found = await repo.get_by_id("test-1")
        assert found is not None
        assert found.intent_type == "order.create"

    @pytest.mark.asyncio
    async def test_get_nonexistent(self) -> None:
        repo = IntentRepository()
        found = await repo.get_by_id("nope")
        assert found is None

    @pytest.mark.asyncio
    async def test_get_by_id_required(self) -> None:
        repo = IntentRepository()
        await repo.add(Intent(intent_id="test-1", intent_type="order.create"))
        intent = await repo.get_by_id_required("test-1")
        assert intent.intent_type == "order.create"

    @pytest.mark.asyncio
    async def test_get_by_id_required_not_found(self) -> None:
        repo = IntentRepository()
        with pytest.raises(IntentNotFoundError):
            await repo.get_by_id_required("nope")

    @pytest.mark.asyncio
    async def test_list_all(self) -> None:
        repo = IntentRepository()
        await repo.add(Intent(intent_id="1", intent_type="a"))
        await repo.add(Intent(intent_id="2", intent_type="b"))
        result = await repo.list()
        assert result.total_count == 2

    @pytest.mark.asyncio
    async def test_list_with_pagination(self) -> None:
        repo = IntentRepository()
        for i in range(5):
            await repo.add(Intent(intent_id=str(i), intent_type=f"type-{i}"))
        result = await repo.list(page=PageRequest(page=1, page_size=2))
        assert len(result.items) == 2
        assert result.total_count == 5

    @pytest.mark.asyncio
    async def test_list_by_status(self) -> None:
        repo = IntentRepository()
        await repo.add(Intent(intent_id="1", intent_type="a", status=IntentStatus.DRAFT))
        await repo.add(Intent(intent_id="2", intent_type="b", status=IntentStatus.APPROVED))
        await repo.add(Intent(intent_id="3", intent_type="c", status=IntentStatus.DRAFT))
        result = await repo.list_by_status(IntentStatus.DRAFT)
        assert result.total_count == 2

    @pytest.mark.asyncio
    async def test_list_by_creator(self) -> None:
        repo = IntentRepository()
        await repo.add(Intent(intent_id="1", intent_type="a", created_by="user1"))
        await repo.add(Intent(intent_id="2", intent_type="b", created_by="user2"))
        await repo.add(Intent(intent_id="3", intent_type="c", created_by="user1"))
        result = await repo.list_by_creator("user1")
        assert result.total_count == 2

    @pytest.mark.asyncio
    async def test_list_by_tenant(self) -> None:
        repo = IntentRepository()
        await repo.add(Intent(intent_id="1", intent_type="a", tenant_id="t1"))
        await repo.add(Intent(intent_id="2", intent_type="b", tenant_id="t2"))
        result = await repo.list_by_tenant("t1")
        assert result.total_count == 1

    @pytest.mark.asyncio
    async def test_delete(self) -> None:
        repo = IntentRepository()
        await repo.add(Intent(intent_id="1", intent_type="a"))
        assert await repo.delete("1")
        assert await repo.get_by_id("1") is None

    @pytest.mark.asyncio
    async def test_count(self) -> None:
        repo = IntentRepository()
        await repo.add(Intent(intent_id="1", intent_type="a"))
        await repo.add(Intent(intent_id="2", intent_type="b"))
        assert await repo.count() == 2


class TestIntentEngine:
    def _make_engine(self) -> IntentEngine:
        return IntentEngine(
            event_bus=EventBus(),
            audit_service=AuditService(),
            repository=IntentRepository(),
        )

    @pytest.mark.asyncio
    async def test_create_intent(self) -> None:
        engine = self._make_engine()
        intent = await engine.create_intent(
            intent_type="order.create",
            description="Create order",
            source=IntentSource.AI,
            created_by="user1",
            tenant_id="t1",
        )
        assert intent.intent_type == "order.create"
        assert intent.description == "Create order"
        assert intent.source == IntentSource.AI
        assert intent.status == IntentStatus.DRAFT
        assert intent.created_by == "user1"
        assert intent.tenant_id == "t1"

    @pytest.mark.asyncio
    async def test_create_intent_empty_type_raises(self) -> None:
        engine = self._make_engine()
        with pytest.raises(IntentValidationError):
            await engine.create_intent(intent_type="")

    @pytest.mark.asyncio
    async def test_create_intent_whitespace_type_raises(self) -> None:
        engine = self._make_engine()
        with pytest.raises(IntentValidationError):
            await engine.create_intent(intent_type="   ")

    @pytest.mark.asyncio
    async def test_create_intent_publishes_event(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.created", lambda e: received.append(e))
        engine = IntentEngine(event_bus=bus, audit_service=AuditService())
        await engine.create_intent(intent_type="order.create", created_by="user1")
        assert len(received) == 1
        assert received[0].data["intent_type"] == "order.create"
        assert received[0].data["created_by"] == "user1"

    @pytest.mark.asyncio
    async def test_create_intent_records_audit(self) -> None:
        audit = AuditService()
        engine = IntentEngine(event_bus=EventBus(), audit_service=audit)
        intent = await engine.create_intent(
            intent_type="order.create",
            created_by="user1",
        )
        entries = audit.query(action="intent.created", user_id="user1")
        assert len(entries) == 1
        assert entries[0].resource_type == "intent"
        assert entries[0].resource_id == intent.intent_id

    @pytest.mark.asyncio
    async def test_get_intent(self) -> None:
        engine = self._make_engine()
        created = await engine.create_intent(intent_type="order.create")
        found = await engine.get_intent(created.intent_id)
        assert found.intent_type == "order.create"

    @pytest.mark.asyncio
    async def test_get_intent_not_found(self) -> None:
        engine = self._make_engine()
        with pytest.raises(IntentNotFoundError):
            await engine.get_intent("nonexistent")

    @pytest.mark.asyncio
    async def test_list_intents(self) -> None:
        engine = self._make_engine()
        await engine.create_intent(intent_type="order.create")
        await engine.create_intent(intent_type="stock.adjust")
        result = await engine.list_intents()
        assert result.total_count == 2

    @pytest.mark.asyncio
    async def test_list_intents_empty(self) -> None:
        engine = self._make_engine()
        result = await engine.list_intents()
        assert result.total_count == 0
        assert len(result.items) == 0

    @pytest.mark.asyncio
    async def test_list_intents_by_status(self) -> None:
        engine = self._make_engine()
        await engine.create_intent(intent_type="order.create")
        await engine.create_intent(intent_type="stock.adjust")
        result = await engine.list_intents_by_status(IntentStatus.DRAFT)
        assert result.total_count == 2

    @pytest.mark.asyncio
    async def test_create_intent_with_payload(self) -> None:
        engine = self._make_engine()
        intent = await engine.create_intent(
            intent_type="order.create",
            action_payload={"product_id": "p1", "quantity": "10"},
            metadata={"source": "recommendation"},
        )
        assert intent.action_payload["product_id"] == "p1"
        assert intent.metadata["source"] == "recommendation"

    @pytest.mark.asyncio
    async def test_create_intent_with_priority(self) -> None:
        engine = self._make_engine()
        intent = await engine.create_intent(
            intent_type="order.create",
            priority=IntentPriority.URGENT,
        )
        assert intent.priority == IntentPriority.URGENT
