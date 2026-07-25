from __future__ import annotations

import pytest

from app.core.exceptions import SchedulerError
from app.core.scheduler.manager import SchedulerManager


class TestSchedulerManager:
    def test_register_job(self) -> None:
        mgr = SchedulerManager()
        mgr.register_job("test", lambda: None)
        jobs = mgr.get_jobs()
        assert len(jobs) == 1
        assert jobs[0].name == "test"

    def test_register_duplicate_raises(self) -> None:
        mgr = SchedulerManager()
        mgr.register_job("test", lambda: None)
        with pytest.raises(SchedulerError):
            mgr.register_job("test", lambda: None)

    def test_unregister_job(self) -> None:
        mgr = SchedulerManager()
        mgr.register_job("test", lambda: None)
        mgr.unregister_job("test")
        assert len(mgr.get_jobs()) == 0

    def test_unregister_nonexistent_raises(self) -> None:
        mgr = SchedulerManager()
        with pytest.raises(SchedulerError):
            mgr.unregister_job("nonexistent")

    def test_enable_disable_job(self) -> None:
        mgr = SchedulerManager()
        mgr.register_job("test", lambda: None)
        mgr.disable_job("test")
        assert mgr.get_jobs()[0].enabled is False
        mgr.enable_job("test")
        assert mgr.get_jobs()[0].enabled is True

    def test_disable_nonexistent_raises(self) -> None:
        mgr = SchedulerManager()
        with pytest.raises(SchedulerError):
            mgr.disable_job("nonexistent")

    @pytest.mark.asyncio
    async def test_is_running(self) -> None:
        mgr = SchedulerManager()
        assert mgr.is_running is False
        mgr.start()
        assert mgr.is_running is True
        await mgr.stop()
        assert mgr.is_running is False
