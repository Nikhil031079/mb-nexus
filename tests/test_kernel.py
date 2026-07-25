from __future__ import annotations

import pytest

from app.core.kernel.kernel import Kernel
from app.core.lifecycle.manager import LifecycleState


class TestKernel:
    @pytest.mark.asyncio
    async def test_boot(self) -> None:
        kernel = Kernel()
        await kernel.boot()
        assert kernel.lifecycle.state == LifecycleState.RUNNING

    @pytest.mark.asyncio
    async def test_shutdown(self) -> None:
        kernel = Kernel()
        await kernel.boot()
        await kernel.shutdown()
        assert kernel.lifecycle.state == LifecycleState.STOPPED

    @pytest.mark.asyncio
    async def test_boot_publishes_event(self) -> None:
        kernel = Kernel()
        await kernel.boot()
        events = kernel.event_bus.get_published_events()
        event_types = [e.event_type for e in events]
        assert "kernel.started" in event_types

    @pytest.mark.asyncio
    async def test_shutdown_publishes_events(self) -> None:
        kernel = Kernel()
        await kernel.boot()
        await kernel.shutdown()
        events = kernel.event_bus.get_published_events()
        event_types = [e.event_type for e in events]
        assert "kernel.stopping" in event_types
        assert "kernel.stopped" in event_types

    @pytest.mark.asyncio
    async def test_services_registered(self) -> None:
        kernel = Kernel()
        from app.core.capabilities.manager import CapabilityManager
        from app.core.config.manager import ConfigManager
        from app.core.events.bus import EventBus
        from app.core.health.manager import HealthManager
        from app.core.lifecycle.manager import LifecycleManager
        from app.core.scheduler.manager import SchedulerManager
        from app.core.services.container import ServiceContainer
        from app.core.version.service import VersionService
        assert kernel.services.is_registered(ConfigManager)
        assert kernel.services.is_registered(EventBus)
        assert kernel.services.is_registered(LifecycleManager)
        assert kernel.services.is_registered(VersionService)
        assert kernel.services.is_registered(HealthManager)
        assert kernel.services.is_registered(CapabilityManager)
        assert kernel.services.is_registered(SchedulerManager)
        assert kernel.services.is_registered(ServiceContainer)

    def test_get_kernel_info(self) -> None:
        kernel = Kernel()
        info = kernel.get_kernel_info()
        assert info["name"] == "MB Nexus Kernel"
        assert "version" in info
        assert "lifecycle_state" in info
        assert "registered_services" in info
