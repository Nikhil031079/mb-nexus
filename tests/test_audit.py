"""Tests for Audit Logging."""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.audit.service import AuditAction, AuditEntry, AuditService


class TestAuditService:
    def test_record_entry(self) -> None:
        audit = AuditService()
        entry = audit.record(
            action=AuditAction.LOGIN,
            user_id="u1",
            resource_type="session",
        )
        assert entry.action == "auth.login"
        assert entry.user_id == "u1"
        assert entry.success is True

    def test_record_custom_action(self) -> None:
        audit = AuditService()
        entry = audit.record(action="custom.my_action", user_id="u1")
        assert entry.action == "custom.my_action"

    def test_record_failure(self) -> None:
        audit = AuditService()
        entry = audit.record(
            action=AuditAction.LOGIN_FAILED,
            user_id="u1",
            success=False,
            error_message="Invalid credentials",
        )
        assert not entry.success
        assert entry.error_message == "Invalid credentials"

    def test_entry_is_frozen(self) -> None:
        entry = AuditEntry(action="test")
        assert entry.action == "test"

    def test_query_all(self) -> None:
        audit = AuditService()
        audit.record(action="a", user_id="u1")
        audit.record(action="b", user_id="u2")
        results = audit.query()
        assert len(results) == 2

    def test_query_by_user(self) -> None:
        audit = AuditService()
        audit.record(action="a", user_id="u1")
        audit.record(action="b", user_id="u2")
        audit.record(action="c", user_id="u1")
        results = audit.query(user_id="u1")
        assert len(results) == 2

    def test_query_by_action(self) -> None:
        audit = AuditService()
        audit.record(action="auth.login", user_id="u1")
        audit.record(action="auth.logout", user_id="u1")
        audit.record(action="config.changed", user_id="u1")
        results = audit.query(action="auth")
        assert len(results) == 2

    def test_query_by_resource_type(self) -> None:
        audit = AuditService()
        audit.record(action="a", user_id="u1", resource_type="session")
        audit.record(action="b", user_id="u1", resource_type="user")
        results = audit.query(resource_type="session")
        assert len(results) == 1

    def test_query_by_time_range(self) -> None:
        audit = AuditService()
        audit.record(action="old", user_id="u1")
        now = datetime.now(UTC)
        audit.record(action="new", user_id="u1")
        results = audit.query(since=now)
        assert len(results) == 1
        assert results[0].action == "new"

    def test_query_success_only(self) -> None:
        audit = AuditService()
        audit.record(action="a", user_id="u1", success=True)
        audit.record(action="b", user_id="u1", success=False)
        assert len(audit.query(success_only=True)) == 1
        assert len(audit.query(success_only=False)) == 1

    def test_query_limit(self) -> None:
        audit = AuditService()
        for i in range(10):
            audit.record(action=f"action_{i}", user_id="u1")
        results = audit.query(limit=3)
        assert len(results) == 3

    def test_get_entry(self) -> None:
        audit = AuditService()
        entry = audit.record(action="test", user_id="u1")
        found = audit.get_entry(entry.entry_id)
        assert found is not None
        assert found.action == "test"

    def test_get_entry_nonexistent(self) -> None:
        audit = AuditService()
        assert audit.get_entry("nonexistent") is None

    def test_get_user_history(self) -> None:
        audit = AuditService()
        audit.record(action="a", user_id="u1")
        audit.record(action="b", user_id="u2")
        audit.record(action="c", user_id="u1")
        history = audit.get_user_history("u1")
        assert len(history) == 2

    def test_count(self) -> None:
        audit = AuditService()
        audit.record(action="a", user_id="u1")
        audit.record(action="b", user_id="u2")
        assert audit.count() == 2
        assert audit.count(user_id="u1") == 1

    def test_get_recent(self) -> None:
        audit = AuditService()
        for i in range(5):
            audit.record(action=f"action_{i}", user_id="u1")
        recent = audit.get_recent(limit=2)
        assert len(recent) == 2

    def test_eviction(self) -> None:
        audit = AuditService(max_entries=3)
        for i in range(5):
            audit.record(action=f"action_{i}", user_id="u1")
        assert audit.count() == 3

    def test_ip_and_user_agent(self) -> None:
        audit = AuditService()
        entry = audit.record(
            action="test",
            ip_address="127.0.0.1",
            user_agent="Mozilla/5.0",
        )
        assert entry.ip_address == "127.0.0.1"
        assert entry.user_agent == "Mozilla/5.0"

    def test_details(self) -> None:
        audit = AuditService()
        entry = audit.record(
            action="test",
            details={"key": "value"},
        )
        assert entry.details == {"key": "value"}
