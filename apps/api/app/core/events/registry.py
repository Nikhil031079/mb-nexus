"""Event Registry for MB Nexus.

Maintains a mapping of event type strings to their DomainEvent classes.
Used by the serializer and publisher to look up types for construction
and routing.
"""

from __future__ import annotations

import logging
from typing import Any, Type

from app.core.events.domain import DomainEvent

logger = logging.getLogger(__name__)


class EventRegistry:
    """Registry mapping event type strings to DomainEvent subclasses.

    Example usage::

        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        cls = registry.resolve("order.created")  # OrderCreated
    """

    def __init__(self) -> None:
        self._registry: dict[str, Type[DomainEvent]] = {}

    def register(self, event_type: str, event_class: Type[DomainEvent]) -> None:
        """Register an event type string with its DomainEvent class.

        Args:
            event_type: The event type string (e.g. ``"order.created"``).
            event_class: The DomainEvent subclass.

        Raises:
            TypeError: If event_class is not a DomainEvent subclass.
            ValueError: If event_type is already registered to a different class.
        """
        if not (isinstance(event_class, type) and issubclass(event_class, DomainEvent)):
            raise TypeError(
                f"{event_class!r} is not a subclass of DomainEvent"
            )
        existing = self._registry.get(event_type)
        if existing is not None and existing is not event_class:
            raise ValueError(
                f"Event type '{event_type}' is already registered to "
                f"{existing.__name__}, cannot re-register to {event_class.__name__}"
            )
        self._registry[event_type] = event_class
        logger.debug("Registered event type '%s' -> %s", event_type, event_class.__name__)

    def resolve(self, event_type: str) -> Type[DomainEvent]:
        """Resolve an event type string to its DomainEvent class.

        Args:
            event_type: The event type string.

        Returns:
            The DomainEvent subclass.

        Raises:
            KeyError: If the event type is not registered.
        """
        try:
            return self._registry[event_type]
        except KeyError:
            raise KeyError(f"Event type '{event_type}' is not registered") from None

    def is_registered(self, event_type: str) -> bool:
        """Check if an event type is registered."""
        return event_type in self._registry

    def list_registered(self) -> dict[str, str]:
        """Return a mapping of event type strings to class names."""
        return {et: cls.__name__ for et, cls in self._registry.items()}

    def unregister(self, event_type: str) -> bool:
        """Remove an event type from the registry.

        Returns:
            True if the event type was found and removed.
        """
        if event_type in self._registry:
            del self._registry[event_type]
            return True
        return False

    def clear(self) -> None:
        """Remove all registrations."""
        self._registry.clear()
