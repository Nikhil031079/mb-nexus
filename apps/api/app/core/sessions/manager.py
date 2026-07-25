"""Session Management for MB Nexus.

In-memory session management with device tracking, expiry, and health monitoring.
Database persistence is NOT implemented in this sprint.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum

from app.core.exceptions import NotFoundError

logger = logging.getLogger(__name__)


class SessionStatus(Enum):
    """Session lifecycle status."""

    ACTIVE = "active"
    EXPIRED = "expired"
    INVALIDATED = "invalidated"


@dataclass(frozen=True)
class DeviceInfo:
    """Device information for a session."""

    user_agent: str = ""
    ip_address: str = ""
    device_type: str = ""  # desktop, mobile, tablet, unknown
    browser: str = ""
    os: str = ""


@dataclass
class Session:
    """An active user session."""

    session_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    user_id: str = ""
    status: SessionStatus = SessionStatus.ACTIVE
    device: DeviceInfo = field(default_factory=DeviceInfo)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_activity: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None
    metadata: dict[str, str] = field(default_factory=dict)


class SessionManager:
    """Manages user sessions: create, invalidate, expire, and inspect.

    Sessions are stored in memory only. Database persistence is deferred
    to a future sprint.

    Example usage::

        sm = SessionManager()
        session = sm.create_session("user123", DeviceInfo(user_agent="Mozilla/5.0"))
        assert sm.get_session(session.session_id).status == SessionStatus.ACTIVE
        sm.invalidate_session(session.session_id)
        assert sm.get_session(session.session_id).status == SessionStatus.INVALIDATED
    """

    def __init__(
        self,
        default_ttl_minutes: int = 60 * 24,
        max_sessions_per_user: int = 10,
    ) -> None:
        self._sessions: dict[str, Session] = {}
        self._user_sessions: dict[str, set[str]] = {}  # user_id -> {session_ids}
        self._default_ttl = timedelta(minutes=default_ttl_minutes)
        self._max_per_user = max_sessions_per_user

    def create_session(
        self,
        user_id: str,
        device: DeviceInfo | None = None,
        ttl_minutes: int | None = None,
        metadata: dict[str, str] | None = None,
    ) -> Session:
        """Create a new session for a user.

        Args:
            user_id: The user to create a session for.
            device: Device information.
            ttl_minutes: Session TTL override.
            metadata: Additional session metadata.

        Returns:
            The newly created Session.

        Raises:
            ValidationError: If the user has reached the maximum session limit.
        """
        if user_id not in self._user_sessions:
            self._user_sessions[user_id] = set()

        # Enforce max sessions per user — evict oldest
        if len(self._user_sessions[user_id]) >= self._max_per_user:
            oldest_id = min(
                self._user_sessions[user_id],
                key=lambda sid: self._sessions[sid].created_at,
            )
            self.invalidate_session(oldest_id)
            logger.info("Evicted oldest session for user %s (max reached)", user_id)

        ttl = timedelta(minutes=ttl_minutes) if ttl_minutes is not None else self._default_ttl
        session = Session(
            user_id=user_id,
            device=device or DeviceInfo(),
            expires_at=datetime.now(UTC) + ttl,
            metadata=metadata or {},
        )
        self._sessions[session.session_id] = session
        self._user_sessions[user_id].add(session.session_id)
        logger.debug("Created session %s for user %s", session.session_id, user_id)
        return session

    def get_session(self, session_id: str) -> Session:
        """Get a session by ID.

        Raises:
            NotFoundError: If the session does not exist.
        """
        if session_id not in self._sessions:
            raise NotFoundError(f"Session '{session_id}' not found")
        return self._sessions[session_id]

    def invalidate_session(self, session_id: str) -> None:
        """Invalidate (revoke) a session.

        Raises:
            NotFoundError: If the session does not exist.
        """
        if session_id not in self._sessions:
            raise NotFoundError(f"Session '{session_id}' not found")
        session = self._sessions[session_id]
        session.status = SessionStatus.INVALIDATED
        logger.info("Session %s invalidated", session_id)

    def invalidate_all_user_sessions(self, user_id: str) -> int:
        """Invalidate all sessions for a user.

        Returns:
            Number of sessions invalidated.
        """
        session_ids = self._user_sessions.get(user_id, set()).copy()
        count = 0
        for sid in session_ids:
            if sid in self._sessions and self._sessions[sid].status == SessionStatus.ACTIVE:
                self.invalidate_session(sid)
                count += 1
        return count

    def touch_session(self, session_id: str) -> None:
        """Update the last activity timestamp for a session.

        Raises:
            NotFoundError: If the session does not exist.
        """
        if session_id not in self._sessions:
            raise NotFoundError(f"Session '{session_id}' not found")
        session = self._sessions[session_id]
        if session.status != SessionStatus.ACTIVE:
            return
        session.last_activity = datetime.now(UTC)

    def expire_sessions(self) -> int:
        """Expire all sessions past their TTL.

        Returns:
            Number of sessions expired.
        """
        now = datetime.now(UTC)
        count = 0
        for session in self._sessions.values():
            if session.status == SessionStatus.ACTIVE and session.expires_at and now > session.expires_at:
                session.status = SessionStatus.EXPIRED
                count += 1
        if count > 0:
            logger.info("Expired %d sessions", count)
        return count

    def list_active_sessions(self, user_id: str | None = None) -> list[Session]:
        """List active sessions, optionally filtered by user."""
        sessions = [
            s for s in self._sessions.values()
            if s.status == SessionStatus.ACTIVE
        ]
        if user_id is not None:
            sessions = [s for s in sessions if s.user_id == user_id]
        return sessions

    def get_session_health(self, session_id: str) -> dict[str, object]:
        """Get health information for a session.

        Raises:
            NotFoundError: If the session does not exist.
        """
        if session_id not in self._sessions:
            raise NotFoundError(f"Session '{session_id}' not found")
        session = self._sessions[session_id]
        now = datetime.now(UTC)
        age_seconds = (now - session.created_at).total_seconds()
        idle_seconds = (now - session.last_activity).total_seconds()
        remaining_seconds = 0.0
        if session.expires_at and session.status == SessionStatus.ACTIVE:
            remaining_seconds = max(0.0, (session.expires_at - now).total_seconds())
        return {
            "session_id": session_id,
            "status": session.status.value,
            "age_seconds": age_seconds,
            "idle_seconds": idle_seconds,
            "remaining_seconds": remaining_seconds,
            "is_healthy": session.status == SessionStatus.ACTIVE and remaining_seconds > 0,
        }

    def get_user_session_count(self, user_id: str) -> int:
        """Get the number of active sessions for a user."""
        return len([
            sid for sid in self._user_sessions.get(user_id, set())
            if sid in self._sessions
            and self._sessions[sid].status == SessionStatus.ACTIVE
        ])

    def list_all_sessions(self) -> list[Session]:
        """List all sessions regardless of status."""
        return list(self._sessions.values())
