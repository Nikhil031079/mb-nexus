"""Intent domain events for MB Nexus."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass(frozen=True)
class IntentCreated:
    """Published when a new Intent is created."""

    event_type: str = field(default="intent.created", init=False)
    intent_id: str = ""
    intent_type: str = ""
    source: str = ""
    created_by: str = ""
    tenant_id: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class IntentUpdated:
    """Published when an Intent status changes."""

    event_type: str = field(default="intent.updated", init=False)
    intent_id: str = ""
    old_status: str = ""
    new_status: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
