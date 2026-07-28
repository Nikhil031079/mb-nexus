"""Domain Event base class for MB Nexus.

Provides the foundational event type for all domain events across the platform.
Domain events carry rich metadata (correlation, causation, versioning) and are
serializable for storage or inter-service communication.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4


@dataclass(frozen=True)
class DomainEvent:
    """Base class for all domain events.

    Every domain event carries:
    - A unique event_id for idempotency and tracing.
    - event_type string for routing through the EventBus.
    - event_version for schema evolution.
    - Aggregate identity (aggregate_type + aggregate_id).
    - Correlation and causation IDs for distributed tracing.
    - Arbitrary payload dict for event-specific data.

    Subclasses should override ``event_type`` as a class-level default
    and add domain-specific fields.  The ``event_type`` field is declared
    with ``init=False`` so subclasses set it via a class default rather
    than the constructor.

    Example::

        @dataclass(frozen=True)
        class OrderCreated(DomainEvent):
            event_type: str = field(default="order.created", init=False)
            order_id: str = ""
            customer_id: str = ""
    """

    event_type: str = field(default="domain.event", init=False)
    event_id: str = field(default_factory=lambda: uuid4().hex)
    event_version: int = 1
    aggregate_type: str = ""
    aggregate_id: str = ""
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    correlation_id: str = ""
    causation_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    payload: dict[str, Any] = field(default_factory=dict)
