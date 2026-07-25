"""Dependency injection container for MB Nexus.

Provides service registration and resolution with support for
singleton, scoped, and transient lifetimes.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from enum import Enum
from typing import Any, TypeVar

from app.core.exceptions import ServiceContainerError

logger = logging.getLogger(__name__)

T = TypeVar("T")


class ServiceLifetime(Enum):
    """Service lifetime options."""

    SINGLETON = "singleton"
    SCOPED = "scoped"
    TRANSIENT = "transient"


class ServiceDescriptor:
    """Describes a registered service."""

    def __init__(
        self,
        service_type: type,
        implementation: type | Callable[..., Any],
        lifetime: ServiceLifetime,
    ) -> None:
        self.service_type = service_type
        self.implementation = implementation
        self.lifetime = lifetime
        self._instance: Any = None

    def __repr__(self) -> str:
        return (
            f"ServiceDescriptor({self.service_type.__name__} -> "
            f"{getattr(self.implementation, '__name__', str(self.implementation))}, "
            f"{self.lifetime.value})"
        )


class ServiceContainer:
    """Dependency injection container.

    Manages service registration and resolution with support for
    singleton, scoped, and transient lifetimes.

    Example usage::

        container = ServiceContainer()
        container.register(ConfigManager, ConfigManager, ServiceLifetime.SINGLETON)
        config = container.resolve(ConfigManager)
    """

    def __init__(self) -> None:
        self._services: dict[type, ServiceDescriptor] = {}
        self._singletons: dict[type, Any] = {}
        self._scoped: dict[type, Any] = {}

    def register(
        self,
        service_type: type[T],
        implementation: type | Callable[..., Any] | None = None,
        lifetime: ServiceLifetime = ServiceLifetime.SINGLETON,
    ) -> None:
        """Register a service.

        Args:
            service_type: The type to register (interface/class).
            implementation: The concrete implementation. Defaults to service_type.
            lifetime: Service lifetime (singleton, scoped, transient).

        Raises:
            ServiceContainerError: If the service is already registered.
        """
        if service_type in self._services:
            raise ServiceContainerError(
                f"Service {service_type.__name__} is already registered"
            )
        impl = implementation or service_type
        self._services[service_type] = ServiceDescriptor(service_type, impl, lifetime)
        logger.debug("Registered %s (%s)", service_type.__name__, lifetime.value)

    def register_instance(self, service_type: type[T], instance: T) -> None:
        """Register an existing instance as a singleton.

        Args:
            service_type: The type to register.
            instance: The instance to register.

        Raises:
            ServiceContainerError: If the service is already registered.
        """
        if service_type in self._services:
            raise ServiceContainerError(
                f"Service {service_type.__name__} is already registered"
            )
        descriptor = ServiceDescriptor(service_type, type(instance), ServiceLifetime.SINGLETON)
        self._services[service_type] = descriptor
        self._singletons[service_type] = instance
        logger.debug("Registered instance %s", service_type.__name__)

    def register_factory(
        self,
        service_type: type[T],
        factory: Callable[..., T],
        lifetime: ServiceLifetime = ServiceLifetime.SINGLETON,
    ) -> None:
        """Register a factory function for creating services.

        Args:
            service_type: The type to register.
            factory: Factory function that creates the service.
            lifetime: Service lifetime.

        Raises:
            ServiceContainerError: If the service is already registered.
        """
        if service_type in self._services:
            raise ServiceContainerError(
                f"Service {service_type.__name__} is already registered"
            )
        self._services[service_type] = ServiceDescriptor(service_type, factory, lifetime)
        logger.debug("Registered factory %s (%s)", service_type.__name__, lifetime.value)

    def resolve(self, service_type: type[T]) -> T:
        """Resolve a registered service.

        Args:
            service_type: The type to resolve.

        Returns:
            An instance of the requested type.

        Raises:
            ServiceContainerError: If the service is not registered.
        """
        if service_type not in self._services:
            raise ServiceContainerError(
                f"Service {service_type.__name__} is not registered"
            )
        descriptor = self._services[service_type]

        if descriptor.lifetime == ServiceLifetime.SINGLETON:
            if service_type not in self._singletons:
                self._singletons[service_type] = descriptor.implementation()
            return self._singletons[service_type]

        if descriptor.lifetime == ServiceLifetime.SCOPED:
            if service_type not in self._scoped:
                self._scoped[service_type] = descriptor.implementation()
            return self._scoped[service_type]

        # TRANSIENT
        return descriptor.implementation()

    def is_registered(self, service_type: type) -> bool:
        """Check if a service type is registered."""
        return service_type in self._services

    def clear_scoped(self) -> None:
        """Clear all scoped service instances."""
        self._scoped.clear()

    def get_registered_services(self) -> list[str]:
        """Get names of all registered services."""
        return [desc.service_type.__name__ for desc in self._services.values()]
