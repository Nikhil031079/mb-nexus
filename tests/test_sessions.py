"""Tests for Session Management."""

from __future__ import annotations

import pytest

from app.core.exceptions import NotFoundError
from app.core.sessions.manager import DeviceInfo, SessionManager, SessionStatus


class TestSessionManager:
    def test_create_session(self) -> None:
        sm = SessionManager()
        session = sm.create_session("user1")
        assert session.user_id == "user1"
        assert session.status == SessionStatus.ACTIVE

    def test_create_with_device(self) -> None:
        sm = SessionManager()
        device = DeviceInfo(user_agent="Mozilla/5.0", ip_address="127.0.0.1")
        session = sm.create_session("user1", device=device)
        assert session.device.user_agent == "Mozilla/5.0"
        assert session.device.ip_address == "127.0.0.1"

    def test_get_session(self) -> None:
        sm = SessionManager()
        session = sm.create_session("user1")
        fetched = sm.get_session(session.session_id)
        assert fetched.session_id == session.session_id

    def test_get_session_nonexistent(self) -> None:
        sm = SessionManager()
        with pytest.raises(NotFoundError):
            sm.get_session("nonexistent")

    def test_invalidate_session(self) -> None:
        sm = SessionManager()
        session = sm.create_session("user1")
        sm.invalidate_session(session.session_id)
        assert sm.get_session(session.session_id).status == SessionStatus.INVALIDATED

    def test_invalidate_nonexistent(self) -> None:
        sm = SessionManager()
        with pytest.raises(NotFoundError):
            sm.invalidate_session("nonexistent")

    def test_invalidate_all_user_sessions(self) -> None:
        sm = SessionManager()
        s1 = sm.create_session("user1")
        s2 = sm.create_session("user1")
        count = sm.invalidate_all_user_sessions("user1")
        assert count == 2
        assert sm.get_session(s1.session_id).status == SessionStatus.INVALIDATED
        assert sm.get_session(s2.session_id).status == SessionStatus.INVALIDATED

    def test_touch_session(self) -> None:
        sm = SessionManager()
        session = sm.create_session("user1")
        old_activity = session.last_activity
        sm.touch_session(session.session_id)
        assert session.last_activity >= old_activity

    def test_touch_nonexistent(self) -> None:
        sm = SessionManager()
        with pytest.raises(NotFoundError):
            sm.touch_session("nonexistent")

    def test_expire_sessions(self) -> None:
        sm = SessionManager()
        session = sm.create_session("user1", ttl_minutes=-1)
        count = sm.expire_sessions()
        assert count == 1
        assert sm.get_session(session.session_id).status == SessionStatus.EXPIRED

    def test_list_active_sessions(self) -> None:
        sm = SessionManager()
        sm.create_session("user1")
        sm.create_session("user1")
        sm.create_session("user2")
        all_active = sm.list_active_sessions()
        assert len(all_active) == 3
        user1_active = sm.list_active_sessions(user_id="user1")
        assert len(user1_active) == 2

    def test_get_session_health(self) -> None:
        sm = SessionManager()
        session = sm.create_session("user1")
        health = sm.get_session_health(session.session_id)
        assert health["status"] == "active"
        assert health["is_healthy"] is True

    def test_get_session_health_nonexistent(self) -> None:
        sm = SessionManager()
        with pytest.raises(NotFoundError):
            sm.get_session_health("nonexistent")

    def test_get_user_session_count(self) -> None:
        sm = SessionManager()
        sm.create_session("user1")
        sm.create_session("user1")
        sm.create_session("user2")
        assert sm.get_user_session_count("user1") == 2
        assert sm.get_user_session_count("user2") == 1

    def test_max_sessions_per_user_evicts_oldest(self) -> None:
        sm = SessionManager(max_sessions_per_user=2)
        s1 = sm.create_session("user1")
        s2 = sm.create_session("user1")
        sm.create_session("user1")
        # s1 (the oldest) should be evicted
        assert sm.get_session(s1.session_id).status == SessionStatus.INVALIDATED
        assert sm.get_session(s2.session_id).status == SessionStatus.ACTIVE

    def test_list_all_sessions(self) -> None:
        sm = SessionManager()
        s1 = sm.create_session("user1")
        sm.create_session("user2")
        sm.invalidate_session(s1.session_id)
        all_sessions = sm.list_all_sessions()
        assert len(all_sessions) == 2

    def test_session_has_expiry(self) -> None:
        sm = SessionManager()
        session = sm.create_session("user1")
        assert session.expires_at is not None
