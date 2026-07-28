"""Generic state machine for MB Nexus.

A reusable, framework-agnostic state machine that supports states,
transitions, guards, terminal states, and event publishing.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any

from app.core.events.bus import Event, EventBus
from app.core.lifecycle.types import (
    Guard,
    StateMetadata,
    Transition,
    TransitionContext,
    TransitionResult,
)

logger = logging.getLogger(__name__)


class StateMachine:
    """Generic finite state machine.

    States and transitions are defined declaratively. Guards can
    conditionally allow or deny transitions. Events are published
    through the EventBus on every transition.

    Example usage::

        sm = StateMachine(name="order")
        sm.add_state("pending", is_initial=True)
        sm.add_state("shipped")
        sm.add_state("delivered", is_terminal=True)
        sm.add_transition("pending", "shipped", event="ship")
        sm.add_transition("shipped", "delivered", event="deliver")
        sm.transition("ship")
    """

    def __init__(
        self,
        name: str = "default",
        event_bus: EventBus | None = None,
        initial_state: str | None = None,
    ) -> None:
        self._name = name
        self._event_bus = event_bus or EventBus()
        self._states: dict[str, StateMetadata] = {}
        self._transitions: list[Transition] = []
        self._current_state: str = initial_state or ""
        self._transitions_by_source: dict[str, list[Transition]] = defaultdict(list)
        self._transitions_by_event: dict[str, list[Transition]] = defaultdict(list)
        self._history: list[TransitionResult] = []

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def name(self) -> str:
        return self._name

    @property
    def current_state(self) -> str:
        return self._current_state

    @property
    def history(self) -> list[TransitionResult]:
        return list(self._history)

    @property
    def transitions(self) -> list[Transition]:
        return list(self._transitions)

    # ------------------------------------------------------------------
    # State management
    # ------------------------------------------------------------------

    def add_state(
        self,
        name: str,
        *,
        is_initial: bool = False,
        is_terminal: bool = False,
        display_name: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Register a state.

        Args:
            name: Unique state identifier.
            is_initial: Whether this is the starting state.
            is_terminal: Whether transitions out are forbidden.
            display_name: Human-readable label (defaults to name).
            metadata: Arbitrary metadata.

        Raises:
            ValueError: If the state name is already registered.
        """
        if name in self._states:
            raise ValueError(f"State '{name}' is already registered")
        self._states[name] = StateMetadata(
            name=name,
            is_initial=is_initial,
            is_terminal=is_terminal,
            display_name=display_name or name,
            metadata=metadata or {},
        )
        if is_initial and not self._current_state:
            self._current_state = name
        logger.debug("StateMachine[%s]: added state '%s'", self._name, name)

    def get_state(self, name: str) -> StateMetadata:
        """Get metadata for a state.

        Raises:
            KeyError: If the state is not registered.
        """
        if name not in self._states:
            raise KeyError(f"State '{name}' is not registered")
        return self._states[name]

    @property
    def states(self) -> list[StateMetadata]:
        """All registered states."""
        return list(self._states.values())

    @property
    def initial_state(self) -> str | None:
        """The initial state name, or None."""
        for meta in self._states.values():
            if meta.is_initial:
                return meta.name
        return None

    @property
    def terminal_states(self) -> list[str]:
        """Names of all terminal states."""
        return [m.name for m in self._states.values() if m.is_terminal]

    def is_terminal(self, state: str | None = None) -> bool:
        """Check if a state is terminal."""
        target = state or self._current_state
        meta = self._states.get(target)
        return meta is not None and meta.is_terminal

    # ------------------------------------------------------------------
    # Transition management
    # ------------------------------------------------------------------

    def add_transition(
        self,
        source: str,
        target: str,
        event: str,
        guards: tuple[Guard, ...] | list[Guard] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Register a valid transition.

        Args:
            source: Source state name.
            target: Target state name.
            event: Trigger event name.
            guards: Optional guard callables.
            metadata: Arbitrary metadata.

        Raises:
            ValueError: If source or target state is not registered.
        """
        if source not in self._states:
            raise ValueError(f"Source state '{source}' is not registered")
        if target not in self._states:
            raise ValueError(f"Target state '{target}' is not registered")
        if self._states[source].is_terminal:
            raise ValueError(f"Cannot add transitions from terminal state '{source}'")

        transition = Transition(
            source=source,
            target=target,
            event=event,
            guards=tuple(guards or []),
            metadata=metadata or {},
        )
        self._transitions.append(transition)
        self._transitions_by_source[source].append(transition)
        self._transitions_by_event[event].append(transition)
        logger.debug(
            "StateMachine[%s]: added transition %s --[%s]--> %s",
            self._name, source, event, target,
        )

    def get_transitions_from(self, state: str) -> list[Transition]:
        """Get all transitions originating from a state."""
        return list(self._transitions_by_source.get(state, []))

    def get_transitions_for_event(self, event: str) -> list[Transition]:
        """Get all transitions triggered by an event."""
        return list(self._transitions_by_event.get(event, []))

    def get_valid_events(self, state: str | None = None) -> list[str]:
        """Get event names valid from a state (default: current state)."""
        target = state or self._current_state
        return [t.event for t in self._transitions_by_source.get(target, [])]

    # ------------------------------------------------------------------
    # Transition execution
    # ------------------------------------------------------------------

    def can_transition(self, event: str) -> bool:
        """Check if a transition is possible from the current state."""
        ctx = TransitionContext(
            source=self._current_state,
            target="",
            event=event,
        )
        for t in self._transitions_by_event.get(event, []):
            if t.source == self._current_state:
                ctx = TransitionContext(
                    source=t.source,
                    target=t.target,
                    event=event,
                )
                if self._evaluate_guards(t, ctx):
                    return True
        return False

    def transition(
        self,
        event: str,
        payload: dict[str, Any] | None = None,
    ) -> TransitionResult:
        """Execute a transition by event name.

        Finds the matching transition from the current state, evaluates
        all guards, and applies the state change if allowed.

        Args:
            event: The trigger event name.
            payload: Optional data attached to the transition.

        Returns:
            TransitionResult with the outcome.

        Raises:
            ValueError: If the event has no registered transition from
                the current state.
        """
        candidates = [
            t for t in self._transitions_by_event.get(event, [])
            if t.source == self._current_state
        ]

        if not candidates:
            valid_events = self.get_valid_events()
            raise ValueError(
                f"No transition for event '{event}' from state "
                f"'{self._current_state}'. Valid events: {valid_events}"
            )

        transition = candidates[0]
        ctx = TransitionContext(
            source=transition.source,
            target=transition.target,
            event=event,
            payload=payload or {},
        )

        guard_failures = self._run_guards(transition, ctx)

        if guard_failures:
            result = TransitionResult(
                transition=transition,
                success=False,
                old_state=self._current_state,
                new_state=self._current_state,
                guard_failures=tuple(guard_failures),
                payload=payload or {},
            )
            self._history.append(result)
            self._publish_invalid_transition(transition, guard_failures, payload)
            logger.warning(
                "StateMachine[%s]: transition denied %s --[%s]--> %s (failures=%d)",
                self._name, transition.source, event, transition.target,
                len(guard_failures),
            )
            return result

        old_state = self._current_state
        self._current_state = transition.target
        result = TransitionResult(
            transition=transition,
            success=True,
            old_state=old_state,
            new_state=transition.target,
            payload=payload or {},
        )
        self._history.append(result)
        self._publish_state_changed(transition, old_state, payload)
        logger.info(
            "StateMachine[%s]: %s --[%s]--> %s",
            self._name, old_state, event, transition.target,
        )
        return result

    def force_transition(self, target: str, payload: dict[str, Any] | None = None) -> TransitionResult:
        """Force a state change without going through the event system.

        Useful for initialization and recovery. No guards are evaluated.

        Args:
            target: The state to force the machine into.
            payload: Optional data.

        Raises:
            ValueError: If the target state is not registered.
        """
        if target not in self._states:
            raise ValueError(f"State '{target}' is not registered")

        old_state = self._current_state
        self._current_state = target

        # Build a synthetic transition for the result
        synthetic = Transition(source=old_state, target=target, event="__force__")
        result = TransitionResult(
            transition=synthetic,
            success=True,
            old_state=old_state,
            new_state=target,
            payload=payload or {},
        )
        self._history.append(result)
        self._publish_state_changed(synthetic, old_state, payload)
        logger.info(
            "StateMachine[%s]: force %s --> %s",
            self._name, old_state, target,
        )
        return result

    # ------------------------------------------------------------------
    # Guard evaluation
    # ------------------------------------------------------------------

    def _evaluate_guards(self, transition: Transition, ctx: TransitionContext) -> bool:
        """Return True if all guards pass."""
        for guard in transition.guards:
            result = guard(ctx)
            if isinstance(result, str) or result is False:
                return False
        return True

    def _run_guards(self, transition: Transition, ctx: TransitionContext) -> list[str]:
        """Run all guards and collect failure reasons."""
        failures: list[str] = []
        for guard in transition.guards:
            result = guard(ctx)
            if result is False:
                failures.append(f"Guard '{guard.__name__}' denied transition")
            elif isinstance(result, str):
                failures.append(result)
        return failures

    # ------------------------------------------------------------------
    # Event publishing
    # ------------------------------------------------------------------

    def _publish_state_changed(
        self,
        transition: Transition,
        old_state: str,
        payload: dict[str, Any] | None,
    ) -> None:
        event_type = f"{self._name}.state.changed"
        self._event_bus.publish(
            Event(
                event_type=event_type,
                source=f"state_machine.{self._name}",
                data={
                    "machine": self._name,
                    "old_state": old_state,
                    "new_state": transition.target,
                    "event": transition.event,
                    "payload": payload or {},
                },
            )
        )

    def _publish_invalid_transition(
        self,
        transition: Transition,
        guard_failures: list[str],
        payload: dict[str, Any] | None,
    ) -> None:
        event_type = f"{self._name}.invalid.transition"
        self._event_bus.publish(
            Event(
                event_type=event_type,
                source=f"state_machine.{self._name}",
                data={
                    "machine": self._name,
                    "source": transition.source,
                    "target": transition.target,
                    "event": transition.event,
                    "guard_failures": guard_failures,
                    "payload": payload or {},
                },
            )
        )

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize the state machine definition to a dictionary."""
        return {
            "name": self._name,
            "current_state": self._current_state,
            "states": [
                {
                    "name": m.name,
                    "is_initial": m.is_initial,
                    "is_terminal": m.is_terminal,
                    "display_name": m.display_name,
                }
                for m in self._states.values()
            ],
            "transitions": [
                {
                    "source": t.source,
                    "target": t.target,
                    "event": t.event,
                    "guard_count": len(t.guards),
                }
                for t in self._transitions
            ],
            "history_length": len(self._history),
        }
