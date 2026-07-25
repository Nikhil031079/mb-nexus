"""Tests for Worker Framework."""

from __future__ import annotations

import pytest

from app.core.exceptions import WorkerError
from app.core.workers.manager import Worker, WorkerManager, WorkerStatus


class SimpleWorker(Worker):
    """A simple test worker."""

    def __init__(self, name: str = "simple_worker") -> None:
        super().__init__()
        self._name = name
        self.run_called = False
        self.stop_called = False

    @property
    def name(self) -> str:
        return self._name

    async def run(self) -> None:
        self.run_called = True
        self._running = True
        while self._running:
            await pytest.asyncio.sleep(0.01)

    async def stop(self) -> None:
        self.stop_called = True
        self._running = False


class FailingWorker(Worker):
    """A worker that raises on run."""

    @property
    def name(self) -> str:
        return "failing_worker"

    async def run(self) -> None:
        raise ValueError("worker failed")

    async def stop(self) -> None:
        self._running = False


class TestWorkerManager:
    def test_register(self) -> None:
        mgr = WorkerManager()
        mgr.register(SimpleWorker())
        assert len(mgr.list_workers()) == 1

    def test_register_duplicate_raises(self) -> None:
        mgr = WorkerManager()
        mgr.register(SimpleWorker())
        with pytest.raises(WorkerError):
            mgr.register(SimpleWorker())

    def test_unregister(self) -> None:
        mgr = WorkerManager()
        mgr.register(SimpleWorker())
        mgr.unregister("simple_worker")
        assert len(mgr.list_workers()) == 0

    def test_unregister_nonexistent_raises(self) -> None:
        mgr = WorkerManager()
        with pytest.raises(WorkerError):
            mgr.unregister("nonexistent")

    @pytest.mark.asyncio
    async def test_start_and_stop(self) -> None:
        mgr = WorkerManager()
        worker = SimpleWorker()
        mgr.register(worker)
        await mgr.start("simple_worker")
        assert mgr.get_status("simple_worker") == WorkerStatus.RUNNING
        await mgr.stop("simple_worker")
        assert mgr.get_status("simple_worker") == WorkerStatus.STOPPED
        assert worker.stop_called

    @pytest.mark.asyncio
    async def test_start_publishes_event(self) -> None:
        from app.core.events.bus import EventBus

        bus = EventBus()
        mgr = WorkerManager(event_bus=bus)
        mgr.register(SimpleWorker())
        await mgr.start("simple_worker")
        await mgr.stop("simple_worker")
        events = bus.get_published_events()
        assert any(e.event_type == "worker.started" for e in events)
        assert any(e.event_type == "worker.stopped" for e in events)

    @pytest.mark.asyncio
    async def test_start_nonexistent_raises(self) -> None:
        mgr = WorkerManager()
        with pytest.raises(WorkerError):
            await mgr.start("nonexistent")

    @pytest.mark.asyncio
    async def test_start_twice_raises(self) -> None:
        mgr = WorkerManager()
        mgr.register(SimpleWorker())
        await mgr.start("simple_worker")
        with pytest.raises(WorkerError):
            await mgr.start("simple_worker")
        await mgr.stop("simple_worker")

    @pytest.mark.asyncio
    async def test_stop_nonexistent_raises(self) -> None:
        mgr = WorkerManager()
        with pytest.raises(WorkerError):
            await mgr.stop("nonexistent")

    def test_get_status_nonexistent_raises(self) -> None:
        mgr = WorkerManager()
        with pytest.raises(WorkerError):
            mgr.get_status("nonexistent")

    def test_list_workers(self) -> None:
        mgr = WorkerManager()
        mgr.register(SimpleWorker("w1"))
        mgr.register(SimpleWorker("w2"))
        workers = mgr.list_workers()
        assert len(workers) == 2
        names = [w["name"] for w in workers]
        assert "w1" in names
        assert "w2" in names

    @pytest.mark.asyncio
    async def test_stop_all(self) -> None:
        mgr = WorkerManager()
        mgr.register(SimpleWorker("w1"))
        mgr.register(SimpleWorker("w2"))
        await mgr.start("w1")
        await mgr.start("w2")
        await mgr.stop_all()
        assert mgr.get_status("w1") == WorkerStatus.STOPPED
        assert mgr.get_status("w2") == WorkerStatus.STOPPED

    def test_initial_status(self) -> None:
        mgr = WorkerManager()
        mgr.register(SimpleWorker())
        assert mgr.get_status("simple_worker") == WorkerStatus.CREATED
