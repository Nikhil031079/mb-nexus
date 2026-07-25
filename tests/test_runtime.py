"""Tests for Runtime Manager."""

from __future__ import annotations

import pytest

from app.core.events.bus import EventBus
from app.core.exceptions import RuntimeOperationError
from app.core.runtime.manager import RuntimeManager, RuntimeStatus


class TestRuntimeManager:
    def test_initial_status(self) -> None:
        mgr = RuntimeManager()
        assert mgr.status == RuntimeStatus.CREATED

    @pytest.mark.asyncio
    async def test_start(self) -> None:
        mgr = RuntimeManager()
        await mgr.start()
        assert mgr.status == RuntimeStatus.RUNNING

    @pytest.mark.asyncio
    async def test_start_publishes_event(self) -> None:
        bus = EventBus()
        mgr = RuntimeManager(event_bus=bus)
        await mgr.start()
        events = bus.get_published_events()
        assert any(e.event_type == "runtime.started" for e in events)

    @pytest.mark.asyncio
    async def test_start_twice_raises(self) -> None:
        mgr = RuntimeManager()
        await mgr.start()
        with pytest.raises(RuntimeOperationError):
            await mgr.start()

    @pytest.mark.asyncio
    async def test_stop(self) -> None:
        mgr = RuntimeManager()
        await mgr.start()
        await mgr.stop()
        assert mgr.status == RuntimeStatus.STOPPED

    @pytest.mark.asyncio
    async def test_stop_publishes_event(self) -> None:
        bus = EventBus()
        mgr = RuntimeManager(event_bus=bus)
        await mgr.start()
        await mgr.stop()
        events = bus.get_published_events()
        assert any(e.event_type == "runtime.stopped" for e in events)

    @pytest.mark.asyncio
    async def test_stop_when_not_running_raises(self) -> None:
        mgr = RuntimeManager()
        with pytest.raises(RuntimeOperationError):
            await mgr.stop()

    @pytest.mark.asyncio
    async def test_uptime_increases(self) -> None:
        mgr = RuntimeManager()
        await mgr.start()
        uptime = mgr.uptime_seconds
        assert uptime >= 0.0

    @pytest.mark.asyncio
    async def test_start_time_set(self) -> None:
        mgr = RuntimeManager()
        assert mgr.start_time is None
        await mgr.start()
        assert mgr.start_time is not None

    def test_set_error(self) -> None:
        mgr = RuntimeManager()
        mgr.set_error("something broke")
        assert mgr.status == RuntimeStatus.ERROR
        diag = mgr.get_diagnostics()
        assert diag["error"] == "something broke"

    def test_diagnostics_created(self) -> None:
        mgr = RuntimeManager()
        diag = mgr.get_diagnostics()
        assert diag["status"] == "created"
        assert diag["uptime_seconds"] == 0.0
