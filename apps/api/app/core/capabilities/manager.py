"""Capability manager for MB Nexus.

Capabilities are independent, discoverable packages that extend the platform.
This module handles discovery, registration, and lifecycle of capabilities.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

from app.core.exceptions import CapabilityError

logger = logging.getLogger(__name__)


class CapabilityStatus(Enum):
    """Capability operational status."""

    DISCOVERED = "discovered"
    REGISTERED = "registered"
    ENABLED = "enabled"
    DISABLED = "disabled"
    ERROR = "error"


class Capability(ABC):
    """Base class for all capabilities.

    Every capability must implement this interface.

    Example usage::

        class MyCapability(Capability):
            @property
            def metadata(self) -> CapabilityMetadata:
                return CapabilityMetadata(
                    name="my_capability",
                    display_name="My Capability",
                    version="1.0.0",
                    description="Does something useful",
                )

            def initialize(self) -> None:
                pass

            def shutdown(self) -> None:
                pass
    """

    @property
    @abstractmethod
    def metadata(self) -> CapabilityMetadata:
        """Return capability metadata."""

    @abstractmethod
    def initialize(self) -> None:
        """Initialize the capability. Called during registration."""

    @abstractmethod
    def shutdown(self) -> None:
        """Shutdown the capability. Called during deregistration."""


@dataclass
class CapabilityMetadata:
    """Immutable metadata for a capability."""

    name: str
    display_name: str
    version: str
    description: str
    author: str = "MB Nexus Core Team"
    dependencies: list[str] = field(default_factory=list)


@dataclass
class CapabilityEntry:
    """Internal tracking for a registered capability."""

    capability: Capability
    metadata: CapabilityMetadata
    status: CapabilityStatus = CapabilityStatus.DISCOVERED


class CapabilityManager:
    """Manages discovery, registration, and lifecycle of capabilities.

    Capabilities are independent packages that extend the platform.
    The manager ensures they follow the required interface and
    handles dependency validation.

    Example usage::

        manager = CapabilityManager()
        manager.register(MyCapability())
        manager.enable("my_capability")
    """

    def __init__(self) -> None:
        self._capabilities: dict[str, CapabilityEntry] = {}

    def register(self, capability: Capability) -> None:
        """Register a capability.

        Args:
            capability: The capability instance to register.

        Raises:
            CapabilityError: If a capability with this name is already registered,
                or if dependencies are not met.
        """
        meta = capability.metadata
        if meta.name in self._capabilities:
            raise CapabilityError(f"Capability '{meta.name}' is already registered")

        self._validate_dependencies(meta)
        entry = CapabilityEntry(capability=capability, metadata=meta, status=CapabilityStatus.REGISTERED)
        self._capabilities[meta.name] = entry
        logger.info("Registered capability: %s v%s", meta.name, meta.version)

    def unregister(self, name: str) -> None:
        """Unregister and shutdown a capability.

        Args:
            name: The capability name to remove.

        Raises:
            CapabilityError: If the capability is not registered.
        """
        if name not in self._capabilities:
            raise CapabilityError(f"Capability '{name}' is not registered")
        entry = self._capabilities[name]
        if entry.status == CapabilityStatus.ENABLED:
            entry.capability.shutdown()
        del self._capabilities[name]
        logger.info("Unregistered capability: %s", name)

    def enable(self, name: str) -> None:
        """Enable a registered capability.

        Args:
            name: The capability name to enable.

        Raises:
            CapabilityError: If the capability is not registered or dependencies are not met.
        """
        if name not in self._capabilities:
            raise CapabilityError(f"Capability '{name}' is not registered")

        entry = self._capabilities[name]
        self._validate_dependencies(entry.metadata)

        try:
            entry.capability.initialize()
            entry.status = CapabilityStatus.ENABLED
            logger.info("Enabled capability: %s", name)
        except Exception as err:
            entry.status = CapabilityStatus.ERROR
            logger.exception("Failed to enable capability: %s", name)
            raise CapabilityError(f"Failed to enable capability '{name}'") from err

    def disable(self, name: str) -> None:
        """Disable a capability.

        Args:
            name: The capability name to disable.

        Raises:
            CapabilityError: If the capability is not registered.
        """
        if name not in self._capabilities:
            raise CapabilityError(f"Capability '{name}' is not registered")
        entry = self._capabilities[name]
        if entry.status == CapabilityStatus.ENABLED:
            entry.capability.shutdown()
        entry.status = CapabilityStatus.DISABLED
        logger.info("Disabled capability: %s", name)

    def get(self, name: str) -> Capability:
        """Get a capability by name.

        Raises:
            CapabilityError: If the capability is not registered.
        """
        if name not in self._capabilities:
            raise CapabilityError(f"Capability '{name}' is not registered")
        return self._capabilities[name].capability

    def get_status(self, name: str) -> CapabilityStatus:
        """Get the status of a capability."""
        if name not in self._capabilities:
            raise CapabilityError(f"Capability '{name}' is not registered")
        return self._capabilities[name].status

    def list_capabilities(self) -> list[CapabilityMetadata]:
        """List all registered capability metadata."""
        return [entry.metadata for entry in self._capabilities.values()]

    def _validate_dependencies(self, meta: CapabilityMetadata) -> None:
        """Validate that all dependencies are met."""
        for dep in meta.dependencies:
            if dep not in self._capabilities:
                raise CapabilityError(
                    f"Capability '{meta.name}' requires '{dep}' which is not registered"
                )
            dep_entry = self._capabilities[dep]
            if dep_entry.status not in (CapabilityStatus.ENABLED, CapabilityStatus.REGISTERED):
                raise CapabilityError(
                    f"Capability '{meta.name}' requires '{dep}' which is in state {dep_entry.status.value}"
                )
