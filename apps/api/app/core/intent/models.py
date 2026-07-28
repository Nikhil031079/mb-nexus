"""Intent domain models for MB Nexus.

Immutable domain model representing a proposed business action.
No business logic — only data structure and identity.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus


@dataclass(frozen=True)
class Intent:
    """An immutable Intent representing a proposed business action.

    Intents are created by AI, users, or system processes and must pass
    through validation, policy evaluation, approval, and deterministic
    execution before any business action is taken.
    """

    intent_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    intent_type: str = ""
    description: str = ""
    source: IntentSource = IntentSource.USER
    status: IntentStatus = IntentStatus.DRAFT
    priority: IntentPriority = IntentPriority.NORMAL
    created_by: str = ""
    tenant_id: str = ""
    action_payload: dict[str, str] = field(default_factory=dict)
    metadata: dict[str, str] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_dict(self) -> dict[str, str]:
        """Serialize to dictionary for API responses."""
        return {
            "intent_id": self.intent_id,
            "intent_type": self.intent_type,
            "description": self.description,
            "source": self.source.value,
            "status": self.status.value,
            "priority": self.priority.value,
            "created_by": self.created_by,
            "tenant_id": self.tenant_id,
            "action_payload": self.action_payload,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Intent):
            return NotImplemented
        return self.intent_id == other.intent_id

    def __hash__(self) -> int:
        return hash(self.intent_id)
