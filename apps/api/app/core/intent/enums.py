"""Intent domain enumerations for MB Nexus."""

from __future__ import annotations

from enum import Enum


class IntentStatus(Enum):
    """Lifecycle status of an Intent."""

    DRAFT = "draft"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class IntentPriority(Enum):
    """Priority level of an Intent."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class IntentSource(Enum):
    """Origin of an Intent."""

    AI = "ai"
    USER = "user"
    SYSTEM = "system"
    SCHEDULED = "scheduled"
