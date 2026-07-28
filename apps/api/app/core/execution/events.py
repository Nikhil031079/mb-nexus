"""Execution domain events for MB Nexus."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class ExecutionStarted(DomainEvent):
    """Published when execution begins."""

    event_type: str = field(default="execution.started", init=False)
    intent_id: str = ""
    intent_type: str = ""
    handler_name: str = ""


@dataclass(frozen=True)
class ExecutionCompleted(DomainEvent):
    """Published when execution succeeds."""

    event_type: str = field(default="execution.completed", init=False)
    intent_id: str = ""
    intent_type: str = ""
    handler_name: str = ""
    execution_time_ms: float = 0.0


@dataclass(frozen=True)
class ExecutionFailed(DomainEvent):
    """Published when execution fails."""

    event_type: str = field(default="execution.failed", init=False)
    intent_id: str = ""
    intent_type: str = ""
    handler_name: str = ""
    error: str = ""


@dataclass(frozen=True)
class ExecutionHandlerResolved(DomainEvent):
    """Published when a handler is resolved for an intent type."""

    event_type: str = field(default="execution.handler.resolved", init=False)
    intent_id: str = ""
    intent_type: str = ""
    handler_name: str = ""
