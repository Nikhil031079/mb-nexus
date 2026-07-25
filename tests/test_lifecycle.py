from __future__ import annotations

import pytest

from app.core.exceptions import LifecycleError
from app.core.lifecycle.manager import LifecycleManager, LifecycleState


class TestLifecycleManager:
    def test_initial_state(self) -> None:
        lm = LifecycleManager()
        assert lm.state == LifecycleState.CREATED

    def test_transition_to_initializing(self) -> None:
        lm = LifecycleManager()
        lm.transition_to(LifecycleState.INITIALIZING)
        assert lm.state == LifecycleState.INITIALIZING

    def test_transition_to_running(self) -> None:
        lm = LifecycleManager()
        lm.transition_to(LifecycleState.INITIALIZING)
        lm.transition_to(LifecycleState.RUNNING)
        assert lm.state == LifecycleState.RUNNING

    def test_full_lifecycle(self) -> None:
        lm = LifecycleManager()
        lm.transition_to(LifecycleState.INITIALIZING)
        lm.transition_to(LifecycleState.RUNNING)
        lm.transition_to(LifecycleState.STOPPING)
        lm.transition_to(LifecycleState.STOPPED)
        assert lm.state == LifecycleState.STOPPED

    def test_invalid_transition_raises(self) -> None:
        lm = LifecycleManager()
        with pytest.raises(LifecycleError):
            lm.transition_to(LifecycleState.RUNNING)

    def test_on_start_hook(self) -> None:
        lm = LifecycleManager()
        called = False

        def hook() -> None:
            nonlocal called
            called = True

        lm.on_start(hook)
        lm.transition_to(LifecycleState.INITIALIZING)
        lm.transition_to(LifecycleState.RUNNING)
        assert called is True

    def test_on_stop_hook(self) -> None:
        lm = LifecycleManager()
        called = False

        def hook() -> None:
            nonlocal called
            called = True

        lm.on_stop(hook)
        lm.transition_to(LifecycleState.INITIALIZING)
        lm.transition_to(LifecycleState.RUNNING)
        lm.transition_to(LifecycleState.STOPPING)
        assert called is True

    def test_on_init_hook(self) -> None:
        lm = LifecycleManager()
        called = False

        def hook() -> None:
            nonlocal called
            called = True

        lm.on_init(hook)
        lm.transition_to(LifecycleState.INITIALIZING)
        assert called is True

    def test_on_destroy_hook(self) -> None:
        lm = LifecycleManager()
        called = False

        def hook() -> None:
            nonlocal called
            called = True

        lm.on_destroy(hook)
        lm.transition_to(LifecycleState.INITIALIZING)
        lm.transition_to(LifecycleState.RUNNING)
        lm.transition_to(LifecycleState.STOPPING)
        lm.transition_to(LifecycleState.STOPPED)
        assert called is True

    def test_register_hook(self) -> None:
        lm = LifecycleManager()
        called = False

        def hook() -> None:
            nonlocal called
            called = True

        lm.register_hook(LifecycleState.RUNNING, hook)
        lm.transition_to(LifecycleState.INITIALIZING)
        lm.transition_to(LifecycleState.RUNNING)
        assert called is True

    def test_hook_exception_does_not_propagate(self) -> None:
        lm = LifecycleManager()

        def bad_hook() -> None:
            raise RuntimeError("hook failed")

        lm.on_start(bad_hook)
        lm.transition_to(LifecycleState.INITIALIZING)
        lm.transition_to(LifecycleState.RUNNING)
        assert lm.state == LifecycleState.RUNNING
