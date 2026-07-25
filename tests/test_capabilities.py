from __future__ import annotations

import pytest

from app.core.capabilities.manager import (
    Capability,
    CapabilityManager,
    CapabilityMetadata,
    CapabilityStatus,
)
from app.core.exceptions import CapabilityError


class DummyCapability(Capability):
    def __init__(self, name: str = "test_cap", version: str = "1.0.0", deps: list[str] | None = None) -> None:
        self._metadata = CapabilityMetadata(
            name=name,
            display_name=f"Test {name}",
            version=version,
            description=f"Test capability {name}",
            dependencies=deps or [],
        )
        self.initialized = False
        self.shutdown_called = False

    @property
    def metadata(self) -> CapabilityMetadata:
        return self._metadata

    def initialize(self) -> None:
        self.initialized = True

    def shutdown(self) -> None:
        self.shutdown_called = True


class TestCapabilityManager:
    def test_register(self) -> None:
        mgr = CapabilityManager()
        cap = DummyCapability()
        mgr.register(cap)
        assert cap.metadata.name in [m.name for m in mgr.list_capabilities()]

    def test_register_duplicate_raises(self) -> None:
        mgr = CapabilityManager()
        mgr.register(DummyCapability())
        with pytest.raises(CapabilityError):
            mgr.register(DummyCapability())

    def test_enable(self) -> None:
        mgr = CapabilityManager()
        cap = DummyCapability()
        mgr.register(cap)
        mgr.enable("test_cap")
        assert cap.initialized is True
        assert mgr.get_status("test_cap") == CapabilityStatus.ENABLED

    def test_enable_unregistered_raises(self) -> None:
        mgr = CapabilityManager()
        with pytest.raises(CapabilityError):
            mgr.enable("nonexistent")

    def test_disable(self) -> None:
        mgr = CapabilityManager()
        cap = DummyCapability()
        mgr.register(cap)
        mgr.enable("test_cap")
        mgr.disable("test_cap")
        assert cap.shutdown_called is True
        assert mgr.get_status("test_cap") == CapabilityStatus.DISABLED

    def test_unregister(self) -> None:
        mgr = CapabilityManager()
        cap = DummyCapability()
        mgr.register(cap)
        mgr.enable("test_cap")
        mgr.unregister("test_cap")
        assert mgr.list_capabilities() == []

    def test_unregister_unregistered_raises(self) -> None:
        mgr = CapabilityManager()
        with pytest.raises(CapabilityError):
            mgr.unregister("nonexistent")

    def test_get(self) -> None:
        mgr = CapabilityManager()
        cap = DummyCapability()
        mgr.register(cap)
        assert mgr.get("test_cap") is cap

    def test_get_unregistered_raises(self) -> None:
        mgr = CapabilityManager()
        with pytest.raises(CapabilityError):
            mgr.get("nonexistent")

    def test_dependency_validation(self) -> None:
        mgr = CapabilityManager()
        dep = DummyCapability(name="dep")
        main = DummyCapability(name="main", deps=["dep"])
        mgr.register(dep)
        mgr.register(main)
        mgr.enable("main")
        assert mgr.get_status("main") == CapabilityStatus.ENABLED

    def test_missing_dependency_raises(self) -> None:
        mgr = CapabilityManager()
        cap = DummyCapability(name="main", deps=["missing"])
        with pytest.raises(CapabilityError):
            mgr.register(cap)

    def test_list_capabilities(self) -> None:
        mgr = CapabilityManager()
        mgr.register(DummyCapability(name="a"))
        mgr.register(DummyCapability(name="b"))
        caps = mgr.list_capabilities()
        assert len(caps) == 2
