"""Storage abstraction for MB Nexus.

Provides a provider-based storage interface with a built-in local filesystem
provider. Future providers (S3, Azure Blob, GCS) implement the same interface.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import StorageError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StorageFile:
    """Metadata about a stored file."""

    key: str
    size_bytes: int
    content_type: str = "application/octet-stream"


class StorageProvider(ABC):
    """Abstract storage provider interface.

    All storage backends implement this interface.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name identifier."""

    @abstractmethod
    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> StorageFile:
        """Store data at the given key."""

    @abstractmethod
    def get(self, key: str) -> bytes:
        """Retrieve data by key."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete data by key."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Check if a key exists."""

    @abstractmethod
    def list_keys(self, prefix: str = "") -> list[str]:
        """List all keys with an optional prefix."""


class LocalStorageProvider(StorageProvider):
    """Local filesystem storage provider.

    Stores files on the local filesystem under a base directory.

    Example usage::

        storage = LocalStorageProvider(base_path="/tmp/storage")
        storage.put("docs/report.pdf", pdf_bytes)
        data = storage.get("docs/report.pdf")
    """

    def __init__(self, base_path: str | Path) -> None:
        self._base_path = Path(base_path)
        self._base_path.mkdir(parents=True, exist_ok=True)

    @property
    def name(self) -> str:
        return "local"

    def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> StorageFile:
        """Store data to local filesystem."""
        file_path = self._resolve_path(key)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(data)
        logger.debug("Stored %d bytes at '%s'", len(data), key)
        return StorageFile(
            key=key,
            size_bytes=len(data),
            content_type=content_type,
        )

    def get(self, key: str) -> bytes:
        """Read data from local filesystem."""
        file_path = self._resolve_path(key)
        if not file_path.exists():
            raise StorageError(f"File not found: {key}")
        data = file_path.read_bytes()
        logger.debug("Read %d bytes from '%s'", len(data), key)
        return data

    def delete(self, key: str) -> None:
        """Delete a file from local filesystem."""
        file_path = self._resolve_path(key)
        if not file_path.exists():
            raise StorageError(f"File not found: {key}")
        file_path.unlink()
        logger.debug("Deleted '%s'", key)

    def exists(self, key: str) -> bool:
        """Check if a file exists."""
        return self._resolve_path(key).exists()

    def list_keys(self, prefix: str = "") -> list[str]:
        """List all keys with optional prefix."""
        keys: list[str] = []
        search_path = self._resolve_path(prefix) if prefix else self._base_path
        if search_path.is_dir():
            for file_path in search_path.rglob("*"):
                if file_path.is_file():
                    relative = file_path.relative_to(self._base_path)
                    keys.append(str(relative).replace("\\", "/"))
        return sorted(keys)

    def _resolve_path(self, key: str) -> Path:
        """Resolve a storage key to an absolute file path."""
        return self._base_path / key


class StorageManager:
    """Manages storage providers and routes operations.

    Example usage::

        manager = StorageManager()
        manager.register_provider(LocalStorageProvider("/tmp/storage"))
        file = manager.put("docs/report.pdf", pdf_bytes)
    """

    def __init__(self) -> None:
        self._providers: dict[str, StorageProvider] = {}
        self._default_provider: str | None = None

    def register_provider(self, provider: StorageProvider, default: bool = False) -> None:
        """Register a storage provider.

        Args:
            provider: The storage provider instance.
            default: Whether this is the default provider.

        Raises:
            StorageError: If a provider with this name is already registered.
        """
        if provider.name in self._providers:
            raise StorageError(
                f"Provider '{provider.name}' is already registered"
            )
        self._providers[provider.name] = provider
        if default or not self._default_provider:
            self._default_provider = provider.name
        logger.debug("Registered storage provider: %s", provider.name)

    def get_provider(self, name: str | None = None) -> StorageProvider:
        """Get a storage provider by name, or the default.

        Raises:
            StorageError: If the provider is not registered.
        """
        provider_name = name or self._default_provider
        if not provider_name or provider_name not in self._providers:
            raise StorageError(
                f"Storage provider '{provider_name}' is not registered"
            )
        return self._providers[provider_name]

    def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream",
        provider: str | None = None,
    ) -> StorageFile:
        """Store data using the specified or default provider."""
        return self.get_provider(provider).put(key, data, content_type)

    def get(self, key: str, provider: str | None = None) -> bytes:
        """Retrieve data using the specified or default provider."""
        return self.get_provider(provider).get(key)

    def delete(self, key: str, provider: str | None = None) -> None:
        """Delete data using the specified or default provider."""
        self.get_provider(provider).delete(key)

    def exists(self, key: str, provider: str | None = None) -> bool:
        """Check if a key exists using the specified or default provider."""
        return self.get_provider(provider).exists(key)

    def list_providers(self) -> list[str]:
        """List all registered provider names."""
        return list(self._providers.keys())
