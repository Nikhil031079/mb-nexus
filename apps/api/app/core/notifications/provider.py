"""Notification framework for MB Nexus.

Provides a provider-based notification abstraction with a built-in
console provider. Future providers (email, SMS, WhatsApp, push, webhook)
implement the same interface.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.core.exceptions import NotificationError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Notification:
    """A notification to be delivered."""

    channel: str
    recipient: str
    subject: str
    body: str
    metadata: dict[str, str] = field(default_factory=dict)


class NotificationProvider(ABC):
    """Abstract notification provider interface.

    All notification backends implement this interface.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name identifier."""

    @property
    @abstractmethod
    def supported_channels(self) -> tuple[str, ...]:
        """Channels this provider can deliver to."""

    @abstractmethod
    def send(self, notification: Notification) -> bool:
        """Send a notification.

        Returns:
            True if sent successfully, False otherwise.
        """


class ConsoleNotificationProvider(NotificationProvider):
    """Console notification provider.

    Prints notifications to stdout. Useful for development and testing.

    Example usage::

        provider = ConsoleNotificationProvider()
        provider.send(Notification(channel="email", recipient="test@example.com", subject="Hello", body="World"))
    """

    def __init__(self) -> None:
        self._sent: list[Notification] = []

    @property
    def name(self) -> str:
        return "console"

    @property
    def supported_channels(self) -> tuple[str, ...]:
        return ("email", "sms", "push", "webhook", "console")

    def send(self, notification: Notification) -> bool:
        """Print notification to console."""
        print(
            f"[NOTIFICATION] channel={notification.channel} "
            f"to={notification.recipient} "
            f"subject={notification.subject} "
            f"body={notification.body}"
        )
        self._sent.append(notification)
        logger.info(
            "Notification sent via console: %s -> %s",
            notification.subject,
            notification.recipient,
        )
        return True

    def get_sent(self) -> list[Notification]:
        """Get all notifications sent through this provider."""
        return list(self._sent)


class NotificationManager:
    """Manages notification providers and routes delivery.

    Example usage::

        manager = NotificationManager()
        manager.register_provider(ConsoleNotificationProvider())
        manager.send(Notification(channel="email", recipient="user@example.com", subject="Welcome", body="Hello!"))
    """

    def __init__(self) -> None:
        self._providers: dict[str, NotificationProvider] = {}
        self._channel_map: dict[str, str] = {}

    def register_provider(self, provider: NotificationProvider) -> None:
        """Register a notification provider.

        Maps the provider's supported channels to this provider.

        Args:
            provider: The notification provider instance.

        Raises:
            NotificationError: If a provider with this name is already registered.
        """
        if provider.name in self._providers:
            raise NotificationError(
                f"Provider '{provider.name}' is already registered"
            )
        self._providers[provider.name] = provider
        for channel in provider.supported_channels:
            if channel not in self._channel_map:
                self._channel_map[channel] = provider.name
        logger.debug(
            "Registered notification provider: %s (channels=%s)",
            provider.name,
            ", ".join(provider.supported_channels),
        )

    def send(self, notification: Notification, provider_name: str | None = None) -> bool:
        """Send a notification.

        Routes to the appropriate provider based on channel,
        or to a specific provider if named.

        Args:
            notification: The notification to send.
            provider_name: Optional specific provider to use.

        Raises:
            NotificationError: If no provider is available for the channel.
        """
        if provider_name:
            if provider_name not in self._providers:
                raise NotificationError(
                    f"Provider '{provider_name}' is not registered"
                )
            provider = self._providers[provider_name]
        else:
            channel_provider = self._channel_map.get(notification.channel)
            if not channel_provider or channel_provider not in self._providers:
                raise NotificationError(
                    f"No provider registered for channel '{notification.channel}'"
                )
            provider = self._providers[channel_provider]

        return provider.send(notification)

    def list_providers(self) -> list[str]:
        """List all registered provider names."""
        return list(self._providers.keys())

    def get_channels(self) -> dict[str, str]:
        """Get channel-to-provider mapping."""
        return dict(self._channel_map)
