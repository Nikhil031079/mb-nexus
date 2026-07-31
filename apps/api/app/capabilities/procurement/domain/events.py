"""Procurement domain events.

Events published when procurement state changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class ProcurementEvent:
    """Base class for all procurement events."""

    event_type: str
    entity_type: str = ""
    entity_id: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SupplierCreated(ProcurementEvent):
    """Raised when a new supplier is created."""

    event_type: str = "procurement.supplier_created"


@dataclass(frozen=True)
class SupplierUpdated(ProcurementEvent):
    """Raised when a supplier is updated."""

    event_type: str = "procurement.supplier_updated"


@dataclass(frozen=True)
class SupplierDeleted(ProcurementEvent):
    """Raised when a supplier is deleted."""

    event_type: str = "procurement.supplier_deleted"


@dataclass(frozen=True)
class SupplierActivated(ProcurementEvent):
    """Raised when a supplier is activated."""

    event_type: str = "procurement.supplier_activated"


@dataclass(frozen=True)
class SupplierDeactivated(ProcurementEvent):
    """Raised when a supplier is deactivated."""

    event_type: str = "procurement.supplier_deactivated"


@dataclass(frozen=True)
class SupplierBlacklisted(ProcurementEvent):
    """Raised when a supplier is blacklisted."""

    event_type: str = "procurement.supplier_blacklisted"
