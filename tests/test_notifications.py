"""Tests for Notification framework."""

from __future__ import annotations

import pytest

from app.core.exceptions import NotificationError
from app.core.notifications.provider import (
    ConsoleNotificationProvider,
    Notification,
    NotificationManager,
)


class TestConsoleNotificationProvider:
    def test_name(self) -> None:
        provider = ConsoleNotificationProvider()
        assert provider.name == "console"

    def test_supported_channels(self) -> None:
        provider = ConsoleNotificationProvider()
        assert "email" in provider.supported_channels
        assert "sms" in provider.supported_channels

    def test_send(self, capsys: object) -> None:
        provider = ConsoleNotificationProvider()
        notif = Notification(
            channel="email",
            recipient="test@example.com",
            subject="Hello",
            body="World",
        )
        result = provider.send(notif)
        assert result is True
        assert len(provider.get_sent()) == 1


class TestNotificationManager:
    def test_register_provider(self) -> None:
        mgr = NotificationManager()
        provider = ConsoleNotificationProvider()
        mgr.register_provider(provider)
        assert "console" in mgr.list_providers()

    def test_register_duplicate_raises(self) -> None:
        mgr = NotificationManager()
        mgr.register_provider(ConsoleNotificationProvider())
        with pytest.raises(NotificationError):
            mgr.register_provider(ConsoleNotificationProvider())

    def test_send_via_channel(self, capsys: object) -> None:
        mgr = NotificationManager()
        mgr.register_provider(ConsoleNotificationProvider())
        notif = Notification(
            channel="email",
            recipient="user@example.com",
            subject="Welcome",
            body="Hello!",
        )
        result = mgr.send(notif)
        assert result is True

    def test_send_no_provider_raises(self) -> None:
        mgr = NotificationManager()
        notif = Notification(
            channel="sms",
            recipient="+1234567890",
            subject="Code",
            body="123456",
        )
        with pytest.raises(NotificationError):
            mgr.send(notif)

    def test_send_specific_provider(self, capsys: object) -> None:
        mgr = NotificationManager()
        mgr.register_provider(ConsoleNotificationProvider())
        notif = Notification(
            channel="sms",
            recipient="+1234567890",
            subject="Code",
            body="123456",
        )
        result = mgr.send(notif, provider_name="console")
        assert result is True

    def test_send_unregistered_provider_raises(self) -> None:
        mgr = NotificationManager()
        notif = Notification(
            channel="email",
            recipient="test@example.com",
            subject="Hi",
            body="Hello",
        )
        with pytest.raises(NotificationError):
            mgr.send(notif, provider_name="nonexistent")

    def test_get_channels(self) -> None:
        mgr = NotificationManager()
        mgr.register_provider(ConsoleNotificationProvider())
        channels = mgr.get_channels()
        assert "email" in channels
        assert channels["email"] == "console"
