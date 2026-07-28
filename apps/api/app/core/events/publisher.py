"""Domain Event Publisher for MB Nexus.

Bridges DomainEvent instances to the underlying EventBus, handling
serialization and the conversion between DomainEvent and Event for
transport through the pub/sub system.
"""

from __future__ import annotations

import logging

from app.core.events.bus import Event, EventBus
from app.core.events.domain import DomainEvent
from app.core.events.serializer import EventSerializer

logger = logging.getLogger(__name__)


class DomainEventPublisher:
    """Publishes DomainEvents through the EventBus.

    Converts each DomainEvent into a transport-level Event whose
    ``event_type`` matches the DomainEvent's ``event_type`` and whose
    ``data`` dict contains the serialized domain event payload.

    Example usage::

        publisher = DomainEventPublisher(event_bus=bus, serializer=serializer)
        await publisher.publish(OrderCreated(order_id="o1"))
    """

    def __init__(
        self,
        event_bus: EventBus | None = None,
        serializer: EventSerializer | None = None,
    ) -> None:
        self._event_bus = event_bus or EventBus()
        self._serializer = serializer or EventSerializer()

    @property
    def event_bus(self) -> EventBus:
        """Access the underlying EventBus."""
        return self._event_bus

    @property
    def serializer(self) -> EventSerializer:
        """Access the underlying EventSerializer."""
        return self._serializer

    def publish(self, domain_event: DomainEvent) -> None:
        """Publish a DomainEvent synchronously.

        The domain event is serialized and wrapped in a transport-level
        Event before being published to the EventBus.

        Args:
            domain_event: The DomainEvent to publish.
        """
        transport_event = self._to_transport_event(domain_event)
        self._event_bus.publish(transport_event)
        logger.debug(
            "Published domain event '%s' (id=%s)",
            domain_event.event_type,
            domain_event.event_id,
        )

    async def publish_async(self, domain_event: DomainEvent) -> None:
        """Publish a DomainEvent asynchronously.

        Args:
            domain_event: The DomainEvent to publish.
        """
        transport_event = self._to_transport_event(domain_event)
        await self._event_bus.publish_async(transport_event)
        logger.debug(
            "Published domain event '%s' (id=%s) async",
            domain_event.event_type,
            domain_event.event_id,
        )

    def _to_transport_event(self, domain_event: DomainEvent) -> Event:
        """Convert a DomainEvent to a transport-level Event."""
        data = self._serializer.to_dict(domain_event)
        return Event(
            event_type=domain_event.event_type,
            source=f"domain.{domain_event.aggregate_type}" if domain_event.aggregate_type else "domain",
            data=data,
            timestamp=domain_event.occurred_at,
        )
