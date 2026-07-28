"""Tests for the Domain Event Framework — Sprint 2 Milestone 4."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from app.core.events.bus import Event, EventBus
from app.core.events.domain import DomainEvent
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.events.serializer import EventSerializer
from app.core.intent.events import (
    IntentCreated,
    IntentProcessingCompleted,
    IntentProcessingStarted,
    IntentUpdated,
    IntentValidationFailed,
)


# ---------------------------------------------------------------------------
# Test helpers — custom domain events for framework testing
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OrderCreated(DomainEvent):
    event_type: str = field(default="order.created", init=False)
    order_id: str = ""
    customer_id: str = ""


@dataclass(frozen=True)
class OrderShipped(DomainEvent):
    event_type: str = field(default="order.shipped", init=False)
    order_id: str = ""
    tracking_number: str = ""


# ===========================================================================
# DomainEvent base class
# ===========================================================================

class TestDomainEvent:
    def test_defaults(self) -> None:
        event = DomainEvent()
        assert event.event_type == "domain.event"
        assert event.event_version == 1
        assert event.event_id != ""
        assert len(event.event_id) == 32
        assert event.aggregate_type == ""
        assert event.aggregate_id == ""
        assert event.occurred_at is not None
        assert event.correlation_id == ""
        assert event.causation_id == ""
        assert event.metadata == {}
        assert event.payload == {}

    def test_frozen(self) -> None:
        event = DomainEvent()
        with pytest.raises(AttributeError):
            event.event_type = "other"  # type: ignore[misc]

    def test_unique_event_ids(self) -> None:
        e1 = DomainEvent()
        e2 = DomainEvent()
        assert e1.event_id != e2.event_id

    def test_custom_fields(self) -> None:
        event = OrderCreated(
            order_id="o1",
            customer_id="c1",
            aggregate_type="order",
            aggregate_id="o1",
        )
        assert event.event_type == "order.created"
        assert event.order_id == "o1"
        assert event.customer_id == "c1"
        assert event.aggregate_type == "order"

    def test_inherited_fields(self) -> None:
        event = DomainEvent(
            event_id="custom-id",
            event_version=2,
            correlation_id="corr-1",
            causation_id="cause-1",
            metadata={"key": "val"},
            payload={"total": 100},
        )
        assert event.event_id == "custom-id"
        assert event.event_version == 2
        assert event.correlation_id == "corr-1"
        assert event.causation_id == "cause-1"
        assert event.metadata == {"key": "val"}
        assert event.payload == {"total": 100}


# ===========================================================================
# Intent domain events (inheriting from DomainEvent)
# ===========================================================================

class TestIntentDomainEvents:
    def test_intent_created_defaults(self) -> None:
        event = IntentCreated()
        assert event.event_type == "intent.created"
        assert event.intent_id == ""
        assert event.event_version == 1
        assert event.event_id != ""

    def test_intent_created_with_fields(self) -> None:
        event = IntentCreated(
            intent_id="i1",
            intent_type="order.create",
            source="ai",
            created_by="user1",
            tenant_id="t1",
            aggregate_type="intent",
            aggregate_id="i1",
        )
        assert event.intent_id == "i1"
        assert event.intent_type == "order.create"
        assert event.source == "ai"
        assert event.created_by == "user1"
        assert event.tenant_id == "t1"
        assert event.aggregate_type == "intent"
        assert event.aggregate_id == "i1"

    def test_intent_updated(self) -> None:
        event = IntentUpdated(
            intent_id="i1",
            old_status="draft",
            new_status="pending",
        )
        assert event.event_type == "intent.updated"
        assert event.old_status == "draft"
        assert event.new_status == "pending"

    def test_intent_processing_started(self) -> None:
        event = IntentProcessingStarted(
            intent_id="i1",
            intent_type="order.create",
            source="user",
        )
        assert event.event_type == "intent.processing.started"
        assert event.intent_id == "i1"

    def test_intent_processing_completed(self) -> None:
        event = IntentProcessingCompleted(
            intent_id="i1",
            intent_type="order.create",
            validator_count=4,
        )
        assert event.event_type == "intent.processing.completed"
        assert event.validator_count == 4

    def test_intent_validation_failed(self) -> None:
        event = IntentValidationFailed(
            intent_id="i1",
            intent_type="order.create",
            issue_count=2,
        )
        assert event.event_type == "intent.validation.failed"
        assert event.issue_count == 2

    def test_intent_events_are_domain_events(self) -> None:
        assert issubclass(IntentCreated, DomainEvent)
        assert issubclass(IntentUpdated, DomainEvent)
        assert issubclass(IntentProcessingStarted, DomainEvent)
        assert issubclass(IntentProcessingCompleted, DomainEvent)
        assert issubclass(IntentValidationFailed, DomainEvent)


# ===========================================================================
# EventRegistry
# ===========================================================================

class TestEventRegistry:
    def test_register_and_resolve(self) -> None:
        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        assert registry.resolve("order.created") is OrderCreated

    def test_is_registered(self) -> None:
        registry = EventRegistry()
        assert registry.is_registered("order.created") is False
        registry.register("order.created", OrderCreated)
        assert registry.is_registered("order.created") is True

    def test_resolve_unregistered_raises(self) -> None:
        registry = EventRegistry()
        with pytest.raises(KeyError, match="not registered"):
            registry.resolve("nonexistent")

    def test_register_duplicate_same_class_ok(self) -> None:
        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        registry.register("order.created", OrderCreated)
        assert registry.resolve("order.created") is OrderCreated

    def test_register_duplicate_different_class_raises(self) -> None:
        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        with pytest.raises(ValueError, match="already registered"):
            registry.register("order.created", OrderShipped)

    def test_register_non_domain_event_raises(self) -> None:
        registry = EventRegistry()
        with pytest.raises(TypeError, match="not a subclass"):
            registry.register("bad", str)  # type: ignore[arg-type]

    def test_unregister(self) -> None:
        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        assert registry.unregister("order.created") is True
        assert registry.is_registered("order.created") is False

    def test_unregister_nonexistent(self) -> None:
        registry = EventRegistry()
        assert registry.unregister("nonexistent") is False

    def test_list_registered(self) -> None:
        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        registry.register("order.shipped", OrderShipped)
        listing = registry.list_registered()
        assert listing == {
            "order.created": "OrderCreated",
            "order.shipped": "OrderShipped",
        }

    def test_clear(self) -> None:
        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        registry.clear()
        assert registry.list_registered() == {}


# ===========================================================================
# EventSerializer
# ===========================================================================

class TestEventSerializer:
    def test_to_dict_base(self) -> None:
        serializer = EventSerializer()
        event = DomainEvent(
            event_id="id1",
            event_version=2,
            aggregate_type="thing",
            aggregate_id="t1",
            correlation_id="corr",
            causation_id="cause",
            metadata={"m": 1},
            payload={"p": "v"},
        )
        data = serializer.to_dict(event)
        assert data["event_type"] == "domain.event"
        assert data["event_id"] == "id1"
        assert data["event_version"] == 2
        assert data["aggregate_type"] == "thing"
        assert data["aggregate_id"] == "t1"
        assert data["correlation_id"] == "corr"
        assert data["causation_id"] == "cause"
        assert data["metadata"] == {"m": 1}
        assert data["payload"] == {"p": "v"}
        assert isinstance(data["occurred_at"], str)

    def test_to_dict_subclass(self) -> None:
        serializer = EventSerializer()
        event = OrderCreated(order_id="o1", customer_id="c1")
        data = serializer.to_dict(event)
        assert data["event_type"] == "order.created"
        assert data["order_id"] == "o1"
        assert data["customer_id"] == "c1"

    def test_to_json_and_back(self) -> None:
        serializer = EventSerializer()
        event = OrderCreated(
            order_id="o1",
            customer_id="c1",
            aggregate_type="order",
            aggregate_id="o1",
        )
        json_str = serializer.to_json(event)
        parsed = json.loads(json_str)
        assert parsed["event_type"] == "order.created"
        assert parsed["order_id"] == "o1"
        assert parsed["customer_id"] == "c1"

    def test_from_dict_known_type(self) -> None:
        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        serializer = EventSerializer(registry)
        data = {
            "event_type": "order.created",
            "event_id": "id1",
            "event_version": 1,
            "aggregate_type": "order",
            "aggregate_id": "o1",
            "occurred_at": "2026-01-01T00:00:00+00:00",
            "correlation_id": "",
            "causation_id": "",
            "metadata": {},
            "payload": {},
            "order_id": "o1",
            "customer_id": "c1",
        }
        event = serializer.from_dict(data)
        assert isinstance(event, OrderCreated)
        assert event.order_id == "o1"
        assert event.customer_id == "c1"
        assert event.event_id == "id1"

    def test_from_dict_unknown_type(self) -> None:
        serializer = EventSerializer()
        data = {
            "event_type": "unknown.event",
            "event_id": "id1",
        }
        event = serializer.from_dict(data)
        assert isinstance(event, DomainEvent)
        assert event.event_type == "unknown.event"

    def test_from_json_round_trip(self) -> None:
        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        serializer = EventSerializer(registry)
        original = OrderCreated(order_id="o1", customer_id="c1")
        json_str = serializer.to_json(original)
        restored = serializer.from_json(json_str)
        assert isinstance(restored, OrderCreated)
        assert restored.order_id == "o1"
        assert restored.customer_id == "c1"
        assert restored.event_id == original.event_id

    def test_from_dict_datetime_parsing(self) -> None:
        serializer = EventSerializer()
        dt = datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC)
        data = {
            "event_type": "test.event",
            "occurred_at": dt.isoformat(),
        }
        event = serializer.from_dict(data)
        assert event.occurred_at == dt

    def test_from_dict_datetime_object(self) -> None:
        serializer = EventSerializer()
        dt = datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC)
        data = {
            "event_type": "test.event",
            "occurred_at": dt,
        }
        event = serializer.from_dict(data)
        assert event.occurred_at == dt


# ===========================================================================
# DomainEventPublisher
# ===========================================================================

class TestDomainEventPublisher:
    def test_publish_wraps_as_transport_event(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("order.created", lambda e: received.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        domain_event = OrderCreated(order_id="o1", customer_id="c1")
        publisher.publish(domain_event)
        assert len(received) == 1
        assert received[0].event_type == "order.created"
        assert received[0].data["order_id"] == "o1"
        assert received[0].data["customer_id"] == "c1"

    def test_publish_no_aggregate(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("domain.event", lambda e: received.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        event = DomainEvent()
        publisher.publish(event)
        assert received[0].source == "domain"

    @pytest.mark.asyncio
    async def test_publish_async(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("order.created", lambda e: received.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        domain_event = OrderCreated(order_id="o1")
        await publisher.publish_async(domain_event)
        assert len(received) == 1
        assert received[0].data["order_id"] == "o1"

    def test_uses_serializer_for_data(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("order.created", lambda e: received.append(e))
        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        serializer = EventSerializer(registry)
        publisher = DomainEventPublisher(event_bus=bus, serializer=serializer)
        publisher.publish(OrderCreated(order_id="o1", customer_id="c1"))
        assert received[0].data["customer_id"] == "c1"

    def test_default_serializer_created(self) -> None:
        publisher = DomainEventPublisher()
        assert publisher.serializer is not None
        assert isinstance(publisher.serializer, EventSerializer)

    def test_event_bus_property(self) -> None:
        bus = EventBus()
        publisher = DomainEventPublisher(event_bus=bus)
        assert publisher.event_bus is bus

    def test_serializer_property(self) -> None:
        serializer = EventSerializer()
        publisher = DomainEventPublisher(serializer=serializer)
        assert publisher.serializer is serializer


# ===========================================================================
# Integration: Intent events through DomainEventPublisher
# ===========================================================================

class TestIntentEventsIntegration:
    def test_intent_created_through_publisher(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.created", lambda e: received.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        event = IntentCreated(
            intent_id="i1",
            intent_type="order.create",
            source="ai",
            created_by="user1",
            aggregate_type="intent",
            aggregate_id="i1",
        )
        publisher.publish(event)
        assert len(received) == 1
        assert received[0].data["intent_id"] == "i1"
        assert received[0].data["intent_type"] == "order.create"

    def test_intent_processing_completed_through_publisher(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.processing.completed", lambda e: received.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        event = IntentProcessingCompleted(
            intent_id="i1",
            intent_type="order.create",
            validator_count=4,
            aggregate_type="intent",
            aggregate_id="i1",
        )
        publisher.publish(event)
        assert received[0].data["validator_count"] == 4

    def test_intent_validation_failed_through_publisher(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.validation.failed", lambda e: received.append(e))
        publisher = DomainEventPublisher(event_bus=bus)
        event = IntentValidationFailed(
            intent_id="i1",
            intent_type="order.create",
            issue_count=3,
            aggregate_type="intent",
            aggregate_id="i1",
        )
        publisher.publish(event)
        assert received[0].data["issue_count"] == 3

    def test_round_trip_serialization(self) -> None:
        registry = EventRegistry()
        registry.register("intent.created", IntentCreated)
        serializer = EventSerializer(registry)
        original = IntentCreated(
            intent_id="i1",
            intent_type="order.create",
            source="ai",
            created_by="user1",
            aggregate_type="intent",
            aggregate_id="i1",
        )
        data = serializer.to_dict(original)
        restored = serializer.from_dict(data)
        assert isinstance(restored, IntentCreated)
        assert restored.intent_id == "i1"
        assert restored.event_type == "intent.created"
