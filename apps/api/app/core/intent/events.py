"""Intent domain events for MB Nexus."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class IntentCreated(DomainEvent):
    """Published when a new Intent is created."""

    event_type: str = field(default="intent.created", init=False)
    intent_id: str = ""
    intent_type: str = ""
    source: str = ""
    created_by: str = ""
    tenant_id: str = ""


@dataclass(frozen=True)
class IntentUpdated(DomainEvent):
    """Published when an Intent status changes."""

    event_type: str = field(default="intent.updated", init=False)
    intent_id: str = ""
    old_status: str = ""
    new_status: str = ""


@dataclass(frozen=True)
class IntentProcessingStarted(DomainEvent):
    """Published when Intent processing begins."""

    event_type: str = field(default="intent.processing.started", init=False)
    intent_id: str = ""
    intent_type: str = ""
    source: str = ""


@dataclass(frozen=True)
class IntentProcessingCompleted(DomainEvent):
    """Published when Intent processing finishes successfully."""

    event_type: str = field(default="intent.processing.completed", init=False)
    intent_id: str = ""
    intent_type: str = ""
    validator_count: int = 0


@dataclass(frozen=True)
class IntentValidationFailed(DomainEvent):
    """Published when Intent validation fails."""

    event_type: str = field(default="intent.validation.failed", init=False)
    intent_id: str = ""
    intent_type: str = ""
    issue_count: int = 0
