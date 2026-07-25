from __future__ import annotations

from app.core.events.bus import Event, EventBus


class TestEvent:
    def test_event_creation(self) -> None:
        event = Event(event_type="test.event")
        assert event.event_type == "test.event"
        assert event.source == "core"
        assert event.data == {}
        assert event.timestamp is not None

    def test_event_with_data(self) -> None:
        event = Event(event_type="test.event", data={"key": "value"}, source="test")
        assert event.data == {"key": "value"}
        assert event.source == "test"

    def test_event_frozen(self) -> None:
        event = Event(event_type="test.event")
        try:
            event.event_type = "other"  # type: ignore[misc]
            raise AssertionError("Should have raised")
        except AttributeError:
            pass


class TestEventBus:
    def test_subscribe_and_publish(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("test.event", lambda e: received.append(e))
        event = Event(event_type="test.event")
        bus.publish(event)
        assert len(received) == 1
        assert received[0] is event

    def test_multiple_subscribers(self) -> None:
        bus = EventBus()
        count = 0

        def handler1(e: Event) -> None:
            nonlocal count
            count += 1

        def handler2(e: Event) -> None:
            nonlocal count
            count += 1

        bus.subscribe("test.event", handler1)
        bus.subscribe("test.event", handler2)
        bus.publish(Event(event_type="test.event"))
        assert count == 2

    def test_unsubscribe(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        def handler(e):
            return received.append(e)
        bus.subscribe("test.event", handler)
        bus.unsubscribe("test.event", handler)
        bus.publish(Event(event_type="test.event"))
        assert len(received) == 0

    def test_unsubscribe_nonexistent(self) -> None:
        bus = EventBus()
        try:
            bus.unsubscribe("test.event", lambda e: None)
            raise AssertionError("Should have raised")
        except ValueError:
            pass

    def test_publish_no_subscribers(self) -> None:
        bus = EventBus()
        bus.publish(Event(event_type="test.event"))

    def test_get_subscribers(self) -> None:
        bus = EventBus()
        bus.subscribe("test.event", lambda e: None)
        subs = bus.get_subscribers("test.event")
        assert len(subs) == 1

    def test_get_published_events(self) -> None:
        bus = EventBus()
        bus.publish(Event(event_type="e1"))
        bus.publish(Event(event_type="e2"))
        events = bus.get_published_events()
        assert len(events) == 2

    def test_clear(self) -> None:
        bus = EventBus()
        bus.subscribe("test.event", lambda e: None)
        bus.publish(Event(event_type="test.event"))
        bus.clear()
        assert bus.handler_count == 0
        assert len(bus.get_published_events()) == 0

    def test_handler_exception_does_not_propagate(self) -> None:
        bus = EventBus()

        def bad_handler(e: Event) -> None:
            raise RuntimeError("oops")

        bus.subscribe("test.event", bad_handler)
        bus.publish(Event(event_type="test.event"))

    def test_handler_count(self) -> None:
        bus = EventBus()
        bus.subscribe("e1", lambda e: None)
        bus.subscribe("e1", lambda e: None)
        bus.subscribe("e2", lambda e: None)
        assert bus.handler_count == 3
