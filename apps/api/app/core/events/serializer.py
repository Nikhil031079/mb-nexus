"""Event Serializer for MB Nexus.

Handles serialization and deserialization of DomainEvent instances
to/from plain dictionaries and JSON strings.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from app.core.events.domain import DomainEvent
from app.core.events.registry import EventRegistry

logger = logging.getLogger(__name__)


class EventSerializer:
    """Serializes and deserializes DomainEvent instances.

    Uses an EventRegistry to resolve event types during deserialization.

    Example usage::

        registry = EventRegistry()
        registry.register("order.created", OrderCreated)
        serializer = EventSerializer(registry)

        event = OrderCreated(order_id="o1")
        data = serializer.to_dict(event)
        restored = serializer.from_dict(data)
    """

    def __init__(self, registry: EventRegistry | None = None) -> None:
        self._registry = registry or EventRegistry()

    @property
    def registry(self) -> EventRegistry:
        """Access the underlying registry."""
        return self._registry

    def to_dict(self, event: DomainEvent) -> dict[str, Any]:
        """Serialize a DomainEvent to a plain dictionary.

        Includes all fields from the event class (including subclass-specific
        fields like ``order_id``, ``intent_id``, etc.).
        datetime fields are converted to ISO-8601 strings.

        Args:
            event: The DomainEvent instance.

        Returns:
            A JSON-serializable dictionary.
        """
        result: dict[str, Any] = {
            "event_type": event.event_type,
            "event_id": event.event_id,
            "event_version": event.event_version,
            "aggregate_type": event.aggregate_type,
            "aggregate_id": event.aggregate_id,
            "occurred_at": event.occurred_at.isoformat(),
            "correlation_id": event.correlation_id,
            "causation_id": event.causation_id,
            "metadata": event.metadata,
            "payload": event.payload,
        }

        # Include subclass-specific fields (not in base DomainEvent)
        subclass_field_names = {
            f.name for f in event.__dataclass_fields__.values()
            if f.name not in DomainEvent.__dataclass_fields__
        }
        for field_name in subclass_field_names:
            result[field_name] = getattr(event, field_name)

        return result

    def to_json(self, event: DomainEvent) -> str:
        """Serialize a DomainEvent to a JSON string.

        Args:
            event: The DomainEvent instance.

        Returns:
            A JSON string.
        """
        return json.dumps(self.to_dict(event), separators=(",", ":"))

    def from_dict(self, data: dict[str, Any]) -> DomainEvent:
        """Deserialize a dictionary into a DomainEvent.

        The ``event_type`` field is used to look up the correct subclass
        via the EventRegistry.  Unknown event types are deserialized as
        base DomainEvent instances.

        Args:
            data: A dictionary as produced by :meth:`to_dict`.

        Returns:
            A DomainEvent (or subclass) instance.

        Raises:
            KeyError: If the event_type is registered but required fields
                are missing.
        """
        event_type = data.get("event_type", "domain.event")
        occurred_at_raw = data.get("occurred_at")
        if isinstance(occurred_at_raw, str):
            occurred_at = datetime.fromisoformat(occurred_at_raw)
        elif isinstance(occurred_at_raw, datetime):
            occurred_at = occurred_at_raw
        else:
            occurred_at = datetime.now(UTC)

        base_kwargs: dict[str, Any] = {
            "event_id": data.get("event_id", ""),
            "event_version": data.get("event_version", 1),
            "aggregate_type": data.get("aggregate_type", ""),
            "aggregate_id": data.get("aggregate_id", ""),
            "occurred_at": occurred_at,
            "correlation_id": data.get("correlation_id", ""),
            "causation_id": data.get("causation_id", ""),
            "metadata": data.get("metadata", {}),
            "payload": data.get("payload", {}),
        }

        if self._registry.is_registered(event_type):
            event_class = self._registry.resolve(event_type)
            # Build only the fields that exist on the subclass beyond DomainEvent
            # to avoid duplicates.  DomainEvent fields are passed via base_kwargs.
            # event_type is init=False so it's set via the class default, not kwargs.
            subclass_fields = {
                f.name for f in event_class.__dataclass_fields__.values()
                if f.name not in DomainEvent.__dataclass_fields__
            }
            extra_kwargs = {k: v for k, v in data.items() if k in subclass_fields}
            return event_class(**extra_kwargs, **base_kwargs)

        # event_type is init=False; use object.__setattr__ after construction
        event = DomainEvent(**base_kwargs)
        object.__setattr__(event, "event_type", event_type)
        return event

    def from_json(self, json_str: str) -> DomainEvent:
        """Deserialize a JSON string into a DomainEvent.

        Args:
            json_str: A JSON string as produced by :meth:`to_json`.

        Returns:
            A DomainEvent (or subclass) instance.
        """
        data = json.loads(json_str)
        return self.from_dict(data)
