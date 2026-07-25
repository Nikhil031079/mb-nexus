from __future__ import annotations

import pytest

from app.core.exceptions import ServiceContainerError
from app.core.services.container import ServiceContainer, ServiceLifetime


class DummyService:
    def __init__(self) -> None:
        self.value = 42


class AnotherService:
    pass


class TestServiceContainer:
    def test_register_and_resolve(self) -> None:
        container = ServiceContainer()
        container.register(DummyService)
        instance = container.resolve(DummyService)
        assert isinstance(instance, DummyService)

    def test_singleton_returns_same_instance(self) -> None:
        container = ServiceContainer()
        container.register(DummyService, lifetime=ServiceLifetime.SINGLETON)
        a = container.resolve(DummyService)
        b = container.resolve(DummyService)
        assert a is b

    def test_transient_returns_different_instances(self) -> None:
        container = ServiceContainer()
        container.register(DummyService, lifetime=ServiceLifetime.TRANSIENT)
        a = container.resolve(DummyService)
        b = container.resolve(DummyService)
        assert a is not b

    def test_register_instance(self) -> None:
        container = ServiceContainer()
        instance = DummyService()
        container.register_instance(DummyService, instance)
        assert container.resolve(DummyService) is instance

    def test_register_factory(self) -> None:
        container = ServiceContainer()
        container.register_factory(DummyService, lambda: DummyService())
        instance = container.resolve(DummyService)
        assert isinstance(instance, DummyService)

    def test_duplicate_registration_raises(self) -> None:
        container = ServiceContainer()
        container.register(DummyService)
        with pytest.raises(ServiceContainerError):
            container.register(DummyService)

    def test_resolve_unregistered_raises(self) -> None:
        container = ServiceContainer()
        with pytest.raises(ServiceContainerError):
            container.resolve(DummyService)

    def test_is_registered(self) -> None:
        container = ServiceContainer()
        assert container.is_registered(DummyService) is False
        container.register(DummyService)
        assert container.is_registered(DummyService) is True

    def test_clear_scoped(self) -> None:
        container = ServiceContainer()
        container.register(DummyService, lifetime=ServiceLifetime.SCOPED)
        a = container.resolve(DummyService)
        container.clear_scoped()
        b = container.resolve(DummyService)
        assert a is not b

    def test_get_registered_services(self) -> None:
        container = ServiceContainer()
        container.register(DummyService)
        container.register(AnotherService)
        names = container.get_registered_services()
        assert "DummyService" in names
        assert "AnotherService" in names
