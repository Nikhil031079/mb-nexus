"""Audit Logging for MB Nexus.

Immutable audit trail for security-relevant events.
No business events are tracked here — modules register their own.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum

logger = logging.getLogger(__name__)


class AuditAction(Enum):
    """Standard audit action categories."""

    LOGIN = "auth.login"
    LOGOUT = "auth.logout"
    LOGIN_FAILED = "auth.login_failed"
    PASSWORD_CHANGED = "auth.password_changed"
    PASSWORD_RESET_REQUESTED = "auth.password_reset_requested"
    ROLE_CREATED = "authorization.role_created"
    ROLE_DELETED = "authorization.role_deleted"
    ROLE_ASSIGNED = "authorization.role_assigned"
    ROLE_REVOKED = "authorization.role_revoked"
    PERMISSION_REGISTERED = "authorization.permission_registered"
    PERMISSION_ASSIGNED = "authorization.permission_assigned"
    PERMISSION_REVOKED = "authorization.permission_revoked"
    SESSION_CREATED = "sessions.session_created"
    SESSION_INVALIDATED = "sessions.session_invalidated"
    CONFIG_CHANGED = "config.changed"
    CAPABILITY_ENABLED = "capabilities.enabled"
    CAPABILITY_DISABLED = "capabilities.disabled"
    FEATURE_FLAG_CHANGED = "feature_flags.changed"
    WORKER_STARTED = "workers.started"
    WORKER_STOPPED = "workers.stopped"
    PREFERENCE_CHANGED = "preferences.changed"
    CUSTOM = "custom"


@dataclass(frozen=True)
class AuditEntry:
    """An immutable audit log entry.

    Audit entries are never modified after creation.
    """

    entry_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    action: str = ""
    user_id: str = ""
    resource_type: str = ""
    resource_id: str = ""
    details: dict[str, str] = field(default_factory=dict)
    ip_address: str = ""
    user_agent: str = ""
    success: bool = True
    error_message: str = ""


class AuditService:
    """Records and queries immutable audit entries.

    Audit entries are stored in memory only. Persistence is deferred
    to a future sprint with PostgreSQL.

    Example usage::

        audit = AuditService()
        entry = audit.record(
            action=AuditAction.LOGIN,
            user_id="user123",
            resource_type="session",
            details={"email": "user@example.com"},
        )
        assert entry.action == "auth.login"
    """

    def __init__(self, max_entries: int = 10_000) -> None:
        self._entries: list[AuditEntry] = []
        self._max_entries = max_entries

    def record(
        self,
        action: str | AuditAction,
        user_id: str = "",
        resource_type: str = "",
        resource_id: str = "",
        details: dict[str, str] | None = None,
        ip_address: str = "",
        user_agent: str = "",
        success: bool = True,
        error_message: str = "",
    ) -> AuditEntry:
        """Record an audit entry.

        Entries are immutable once created.

        Args:
            action: The action being audited (AuditAction enum or custom string).
            user_id: The user performing the action.
            resource_type: Type of resource affected.
            resource_id: ID of the resource affected.
            details: Additional context (must not contain secrets).
            ip_address: Client IP address.
            user_agent: Client user agent.
            success: Whether the action succeeded.
            error_message: Error message if the action failed.

        Returns:
            The created AuditEntry.
        """
        action_str = action.value if isinstance(action, AuditAction) else action
        entry = AuditEntry(
            action=action_str,
            user_id=user_id,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details or {},
            ip_address=ip_address,
            user_agent=user_agent,
            success=success,
            error_message=error_message,
        )
        self._entries.append(entry)

        # Evict oldest entries if at capacity
        if len(self._entries) > self._max_entries:
            self._entries = self._entries[-self._max_entries:]

        logger.debug("Audit entry recorded: %s (user=%s, success=%s)", action_str, user_id, success)
        return entry

    def query(
        self,
        user_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        success_only: bool | None = None,
        limit: int = 100,
    ) -> list[AuditEntry]:
        """Query audit entries with filters.

        Args:
            user_id: Filter by user.
            action: Filter by action string (prefix match).
            resource_type: Filter by resource type.
            since: Only entries after this time.
            until: Only entries before this time.
            success_only: If True, only successful; if False, only failures; if None, all.
            limit: Maximum number of entries to return.

        Returns:
            List of matching AuditEntry objects, most recent first.
        """
        results: list[AuditEntry] = []
        for entry in reversed(self._entries):
            if user_id and entry.user_id != user_id:
                continue
            if action and not entry.action.startswith(action):
                continue
            if resource_type and entry.resource_type != resource_type:
                continue
            if since and entry.timestamp < since:
                continue
            if until and entry.timestamp > until:
                continue
            if success_only is not None and entry.success != success_only:
                continue
            results.append(entry)
            if len(results) >= limit:
                break
        return results

    def get_entry(self, entry_id: str) -> AuditEntry | None:
        """Get an audit entry by ID."""
        for entry in self._entries:
            if entry.entry_id == entry_id:
                return entry
        return None

    def get_user_history(self, user_id: str, limit: int = 50) -> list[AuditEntry]:
        """Get audit history for a specific user."""
        return self.query(user_id=user_id, limit=limit)

    def count(self, user_id: str | None = None, action: str | None = None) -> int:
        """Count audit entries matching filters."""
        count = 0
        for entry in self._entries:
            if user_id and entry.user_id != user_id:
                continue
            if action and not entry.action.startswith(action):
                continue
            count += 1
        return count

    def get_recent(self, limit: int = 20) -> list[AuditEntry]:
        """Get the most recent audit entries."""
        return self._entries[-limit:]
