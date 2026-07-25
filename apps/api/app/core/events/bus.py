"""Lightweight event bus for MB Nexus.

Provides publish/subscribe messaging between core services and capabilities.
Events are synchronous by default with async support for handlers.
"""

from __future__ import annotations

import inspect
import logging
from collections import defaultdict
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

EventHandler = Callable[["Event"], None]
AsyncEventHandler = Callable[["Event"], Coroutine[Any, Any, None]]


@dataclass(frozen=True)
class Event:
    """Base event class.

    All events must inherit from this class and define an event_type.
    """

    event_type: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    source: str = "core"
    data: dict[str, Any] = field(default_factory=dict)


class EventBus:
    """Lightweight publish/subscribe event bus.

    Supports both synchronous and asynchronous event handlers.
    Handlers are called in the order they were registered.

    Example usage::

        bus = EventBus()
        bus.subscribe("app.started", my_handler)
        bus.publish(Event(event_type="app.started"))
    """

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler | AsyncEventHandler]] = defaultdict(list)
        self._published_events: list[Event] = []

    def subscribe(self, event_type: str, handler: EventHandler | AsyncEventHandler) -> None:
        """Subscribe a handler to an event type.

        Args:
            event_type: The event type to subscribe to.
            handler: The handler function to call when the event is published.
        """
        self._handlers[event_type].append(handler)
        logger.debug("Subscribed %s to '%s'", handler.__qualname__, event_type)

    def unsubscribe(self, event_type: str, handler: EventHandler | AsyncEventHandler) -> None:
        """Unsubscribe a handler from an event type.

        Args:
            event_type: The event type to unsubscribe from.
            handler: The handler to remove.

        Raises:
            ValueError: If the handler is not subscribed to the event type.
        """
        if event_type in self._handlers:
            try:
                self._handlers[event_type].remove(handler)
                logger.debug("Unsubscribed %s from '%s'", handler.__qualname__, event_type)
            except ValueError as err:
                raise ValueError(
                    f"Handler {handler.__qualname__} is not subscribed to '{event_type}'"
                ) from err
        else:
            raise ValueError(f"No handlers subscribed to '{event_type}'")

    def publish(self, event: Event) -> None:
        """Publish an event synchronously.

        All registered handlers for the event type are called in order.

        Args:
            event: The event to publish.
        """
        self._published_events.append(event)
        handlers = self._handlers.get(event.event_type, [])
        logger.debug(
            "Publishing event '%s' to %d handlers",
            event.event_type,
            len(handlers),
        )
        for handler in handlers:
            try:
                handler(event)
            except Exception:
                logger.exception(
                    "Handler %s failed for event '%s'",
                    handler.__qualname__,
                    event.event_type,
                )

    async def publish_async(self, event: Event) -> None:
        """Publish an event asynchronously.

        Async handlers are awaited. Sync handlers are called normally.

        Args:
            event: The event to publish.
        """
        self._published_events.append(event)
        handlers = self._handlers.get(event.event_type, [])
        logger.debug(
            "Publishing event '%s' to %d handlers (async)",
            event.event_type,
            len(handlers),
        )
        for handler in handlers:
            try:
                if inspect.iscoroutinefunction(handler):
                    await handler(event)
                else:
                    handler(event)
            except Exception:
                logger.exception(
                    "Handler %s failed for event '%s'",
                    handler.__qualname__,
                    event.event_type,
                )

    def get_subscribers(self, event_type: str) -> list[str]:
        """Get the names of handlers subscribed to an event type.

        Args:
            event_type: The event type to query.

        Returns:
            List of handler qualified names.
        """
        return [h.__qualname__ for h in self._handlers.get(event_type, [])]

    def get_published_events(self) -> list[Event]:
        """Get all events that have been published.

        Returns:
            List of published events.
        """
        return list(self._published_events)

    def clear(self) -> None:
        """Remove all subscriptions and published event history."""
        self._handlers.clear()
        self._published_events.clear()

    @property
    def handler_count(self) -> int:
        """Total number of registered handlers across all event types."""
        return sum(len(handlers) for handlers in self._handlers.values())
