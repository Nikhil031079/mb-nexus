"""Application lifecycle manager for MB Nexus.

Manages application states and provides hooks for state transitions.
"""

from __future__ import annotations

import inspect
import logging
from collections import defaultdict
from collections.abc import Callable, Coroutine
from enum import Enum
from typing import Any

from app.core.exceptions import LifecycleError

logger = logging.getLogger(__name__)

LifecycleHook = Callable[[], Any]
AsyncLifecycleHook = Callable[[], Coroutine[Any, Any, None]]


class LifecycleState(Enum):
    """Application lifecycle states."""

    CREATED = "created"
    INITIALIZING = "initializing"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"


# Valid state transitions
_VALID_TRANSITIONS: dict[LifecycleState, set[LifecycleState]] = {
    LifecycleState.CREATED: {LifecycleState.INITIALIZING},
    LifecycleState.INITIALIZING: {LifecycleState.RUNNING, LifecycleState.STOPPED},
    LifecycleState.RUNNING: {LifecycleState.STOPPING},
    LifecycleState.STOPPING: {LifecycleState.STOPPED},
    LifecycleState.STOPPED: set(),
}


class LifecycleManager:
    """Manages application lifecycle states and hooks.

    Tracks the current state of the application and allows registration
    of hooks that fire on state transitions.

    Example usage::

        lifecycle = LifecycleManager()
        lifecycle.on_start(my_startup_hook)
        lifecycle.transition_to(LifecycleState.INITIALIZING)
    """

    def __init__(self) -> None:
        self._state = LifecycleState.CREATED
        self._hooks: dict[LifecycleState, list[LifecycleHook | AsyncLifecycleHook]] = defaultdict(list)

    @property
    def state(self) -> LifecycleState:
        """Current lifecycle state."""
        return self._state

    def transition_to(self, target: LifecycleState) -> None:
        """Transition to a new lifecycle state.

        Args:
            target: The target state to transition to.

        Raises:
            LifecycleError: If the transition is not valid from the current state.
        """
        valid = _VALID_TRANSITIONS.get(self._state, set())
        if target not in valid:
            raise LifecycleError(
                f"Cannot transition from {self._state.value} to {target.value}. "
                f"Valid transitions: {[s.value for s in valid]}"
            )
        old_state = self._state
        self._state = target
        logger.info("Lifecycle: %s -> %s", old_state.value, target.value)
        self._fire_hooks(target)

    def on_start(self, hook: LifecycleHook | AsyncLifecycleHook) -> None:
        """Register a hook to run when the application enters RUNNING state."""
        self._hooks[LifecycleState.RUNNING].append(hook)

    def on_stop(self, hook: LifecycleHook | AsyncLifecycleHook) -> None:
        """Register a hook to run when the application enters STOPPING state."""
        self._hooks[LifecycleState.STOPPING].append(hook)

    def on_init(self, hook: LifecycleHook | AsyncLifecycleHook) -> None:
        """Register a hook to run when the application enters INITIALIZING state."""
        self._hooks[LifecycleState.INITIALIZING].append(hook)

    def on_destroy(self, hook: LifecycleHook | AsyncLifecycleHook) -> None:
        """Register a hook to run when the application enters STOPPED state."""
        self._hooks[LifecycleState.STOPPED].append(hook)

    def register_hook(
        self, state: LifecycleState, hook: LifecycleHook | AsyncLifecycleHook
    ) -> None:
        """Register a hook for a specific state.

        Args:
            state: The state that triggers the hook.
            hook: The hook function to call.
        """
        self._hooks[state].append(hook)

    def _fire_hooks(self, state: LifecycleState) -> None:
        """Fire all hooks registered for a state."""
        import asyncio

        hooks = self._hooks.get(state, [])
        for hook in hooks:
            try:
                if inspect.iscoroutinefunction(hook):
                    loop = asyncio.get_event_loop()
                    if loop.is_running():
                        logger.warning(
                            "Skipping async hook %s in running event loop", hook.__qualname__
                        )
                    else:
                        loop.run_until_complete(hook())
                else:
                    hook()
            except Exception:
                logger.exception("Lifecycle hook %s failed for state %s", hook.__qualname__, state.value)
