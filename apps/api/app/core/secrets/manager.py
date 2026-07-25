"""Secrets Manager for MB Nexus.

Provides secure secret abstraction with environment variable support
and future Vault integration point.
"""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.core.exceptions import SecretsError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SecretEntry:
    """Metadata about a registered secret (never contains the value)."""

    key: str
    description: str = ""
    required: bool = True
    has_value: bool = False


class SecretsProvider(ABC):
    """Abstract secrets provider interface.

    All secrets backends implement this interface.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name identifier."""

    @abstractmethod
    def get_secret(self, key: str) -> str | None:
        """Retrieve a secret by key."""

    @abstractmethod
    def set_secret(self, key: str, value: str) -> None:
        """Store a secret."""

    @abstractmethod
    def has_secret(self, key: str) -> bool:
        """Check if a secret exists."""


class EnvironmentSecretsProvider(SecretsProvider):
    """Secrets provider backed by environment variables.

    Example usage::

        provider = EnvironmentSecretsProvider()
        api_key = provider.get_secret("API_KEY")
    """

    @property
    def name(self) -> str:
        return "environment"

    def get_secret(self, key: str) -> str | None:
        """Retrieve a secret from environment variables."""
        return os.environ.get(key)

    def set_secret(self, key: str, value: str) -> None:
        """Set a secret in environment variables."""
        os.environ[key] = value
        logger.debug("Set secret '%s' in environment", key)

    def has_secret(self, key: str) -> bool:
        """Check if a secret exists in environment variables."""
        return key in os.environ


class SecretsManager:
    """Manages secrets across providers.

    Provides validation, lookup, and registration of required secrets.
    Never stores or logs secret values.

    Example usage::

        secrets = SecretsManager()
        secrets.register_provider(EnvironmentSecretsProvider())
        secrets.register_secret(SecretEntry(key="API_KEY", required=True))
        value = secrets.get("API_KEY")
    """

    def __init__(self) -> None:
        self._providers: dict[str, SecretsProvider] = {}
        self._default_provider: str | None = None
        self._registered_secrets: dict[str, SecretEntry] = {}

    def register_provider(self, provider: SecretsProvider, default: bool = False) -> None:
        """Register a secrets provider.

        Args:
            provider: The secrets provider instance.
            default: Whether this is the default provider.

        Raises:
            SecretsError: If a provider with this name is already registered.
        """
        if provider.name in self._providers:
            raise SecretsError(
                f"Provider '{provider.name}' is already registered"
            )
        self._providers[provider.name] = provider
        if default or not self._default_provider:
            self._default_provider = provider.name
        logger.debug("Registered secrets provider: %s", provider.name)

    def register_secret(self, entry: SecretEntry) -> None:
        """Register a required secret.

        Args:
            entry: The secret metadata entry (no value).

        Raises:
            SecretsError: If a secret with this key is already registered.
        """
        if entry.key in self._registered_secrets:
            raise SecretsError(f"Secret '{entry.key}' is already registered")
        self._registered_secrets[entry.key] = entry
        logger.debug("Registered secret: %s (required=%s)", entry.key, entry.required)

    def get(self, key: str) -> str | None:
        """Retrieve a secret by key.

        Checks providers in registration order.
        """
        for provider in self._providers.values():
            value = provider.get_secret(key)
            if value is not None:
                return value
        return None

    def has(self, key: str) -> bool:
        """Check if a secret is available from any provider."""
        return any(p.has_secret(key) for p in self._providers.values())

    def validate_required(self) -> list[str]:
        """Validate that all required secrets are available.

        Returns:
            List of missing required secret keys. Empty if all present.
        """
        missing: list[str] = []
        for key, entry in self._registered_secrets.items():
            if entry.required and not self.has(key):
                missing.append(key)
        return missing

    def get_registered_secrets(self) -> list[SecretEntry]:
        """Get all registered secret entries (metadata only)."""
        return list(self._registered_secrets.values())

    def list_providers(self) -> list[str]:
        """List all registered provider names."""
        return list(self._providers.keys())
