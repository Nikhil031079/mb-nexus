"""Tests for the generic lifecycle framework."""

from __future__ import annotations

import pytest

from app.core.events.bus import Event, EventBus
from app.core.exceptions import LifecycleError
from app.core.lifecycle.export import to_dot, to_mermaid, to_text
from app.core.lifecycle.state_machine import StateMachine
from app.core.lifecycle.types import (
    StateMetadata,
    Transition,
    TransitionContext,
    TransitionResult,
)


# ---------------------------------------------------------------------------
# types.py tests
# ---------------------------------------------------------------------------


class TestStateMetadata:
    def test_defaults(self) -> None:
        m = StateMetadata(name="s1")
        assert m.name == "s1"
        assert m.is_initial is False
        assert m.is_terminal is False
        assert m.display_name == "s1"
        assert m.metadata == {}

    def test_frozen(self) -> None:
        m = StateMetadata(name="s1")
        with pytest.raises(AttributeError):
            m.name = "s2"  # type: ignore[misc]


class TestTransition:
    def test_defaults(self) -> None:
        t = Transition(source="a", target="b", event="go")
        assert t.source == "a"
        assert t.target == "b"
        assert t.event == "go"
        assert t.guards == ()
        assert t.metadata == {}

    def test_with_guards(self) -> None:
        def my_guard(ctx: TransitionContext) -> bool:
            return True

        t = Transition(source="a", target="b", event="go", guards=(my_guard,))
        assert len(t.guards) == 1


class TestTransitionContext:
    def test_defaults(self) -> None:
        ctx = TransitionContext(source="a", target="b", event="go")
        assert ctx.source == "a"
        assert ctx.payload == {}


class TestTransitionResult:
    def test_success(self) -> None:
        t = Transition(source="a", target="b", event="go")
        r = TransitionResult(
            transition=t, success=True, old_state="a", new_state="b"
        )
        assert r.success is True
        assert r.guard_failures == ()


# ---------------------------------------------------------------------------
# StateMachine tests
# ---------------------------------------------------------------------------


class TestStateMachineAddState:
    def test_add_state(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle")
        assert len(sm.states) == 1
        assert sm.states[0].name == "idle"

    def test_add_state_duplicate_raises(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle")
        with pytest.raises(ValueError, match="already registered"):
            sm.add_state("idle")

    def test_add_initial_state(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        assert sm.initial_state == "idle"
        assert sm.current_state == "idle"

    def test_add_terminal_state(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("done", is_terminal=True)
        assert sm.is_terminal("done")

    def test_add_state_with_display_name(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", display_name="Idle State")
        assert sm.get_state("idle").display_name == "Idle State"

    def test_add_state_with_metadata(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", metadata={"color": "blue"})
        assert sm.get_state("idle").metadata == {"color": "blue"}

    def test_get_state_not_found(self) -> None:
        sm = StateMachine(name="test")
        with pytest.raises(KeyError, match="not registered"):
            sm.get_state("nonexistent")

    def test_terminal_states(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("running")
        sm.add_state("done", is_terminal=True)
        sm.add_state("failed", is_terminal=True)
        assert sm.terminal_states == ["done", "failed"]


class TestStateMachineAddTransition:
    def test_add_transition(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start")
        assert len(sm.get_transitions_for_event("start")) > 0

    def test_add_transition_invalid_source(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        with pytest.raises(ValueError, match="Source state.*not registered"):
            sm.add_transition("nonexistent", "idle", event="go")

    def test_add_transition_invalid_target(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        with pytest.raises(ValueError, match="Target state.*not registered"):
            sm.add_transition("idle", "nonexistent", event="go")

    def test_add_transition_from_terminal_raises(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("done", is_terminal=True)
        with pytest.raises(ValueError, match="terminal state"):
            sm.add_transition("done", "idle", event="reset")

    def test_get_transitions_from(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start")
        transitions = sm.get_transitions_from("idle")
        assert len(transitions) == 1
        assert transitions[0].event == "start"

    def test_get_valid_events(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start")
        assert sm.get_valid_events() == ["start"]


class TestStateMachineTransition:
    def _make_sm(self) -> StateMachine:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_state("done", is_terminal=True)
        sm.add_transition("idle", "running", event="start")
        sm.add_transition("running", "done", event="finish")
        return sm

    def test_transition_success(self) -> None:
        sm = self._make_sm()
        result = sm.transition("start")
        assert result.success is True
        assert result.old_state == "idle"
        assert result.new_state == "running"
        assert sm.current_state == "running"

    def test_transition_chain(self) -> None:
        sm = self._make_sm()
        sm.transition("start")
        result = sm.transition("finish")
        assert result.success is True
        assert sm.current_state == "done"

    def test_transition_invalid_event_raises(self) -> None:
        sm = self._make_sm()
        with pytest.raises(ValueError, match="No transition"):
            sm.transition("finish")

    def test_transition_to_terminal_blocks_further(self) -> None:
        sm = self._make_sm()
        sm.transition("start")
        sm.transition("finish")
        with pytest.raises(ValueError, match="No transition"):
            sm.transition("start")

    def test_transition_publishes_event(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("test.state.changed", lambda e: received.append(e))
        sm = StateMachine(name="test", event_bus=bus)
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start")
        sm.transition("start")
        assert len(received) == 1
        assert received[0].data["old_state"] == "idle"
        assert received[0].data["new_state"] == "running"
        assert received[0].data["event"] == "start"

    def test_transition_history(self) -> None:
        sm = self._make_sm()
        sm.transition("start")
        sm.transition("finish")
        assert len(sm.history) == 2
        assert sm.history[0].success is True
        assert sm.history[1].success is True

    def test_transition_with_payload(self) -> None:
        sm = self._make_sm()
        result = sm.transition("start", payload={"key": "value"})
        assert result.payload == {"key": "value"}


class TestStateMachineGuards:
    def _guard_pass(self, ctx: TransitionContext) -> bool:
        return True

    def _guard_fail(self, ctx: TransitionContext) -> bool:
        return False

    def _guard_fail_reason(self, ctx: TransitionContext) -> str:
        return "not allowed"

    def test_guard_passes(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start", guards=[self._guard_pass])
        result = sm.transition("start")
        assert result.success is True

    def test_guard_blocks(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start", guards=[self._guard_fail])
        result = sm.transition("start")
        assert result.success is False
        assert sm.current_state == "idle"

    def test_guard_publishes_invalid_event(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("test.invalid.transition", lambda e: received.append(e))
        sm = StateMachine(name="test", event_bus=bus)
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start", guards=[self._guard_fail])
        sm.transition("start")
        assert len(received) == 1
        assert received[0].data["guard_failures"]

    def test_guard_records_failure_reason_string(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition(
            "idle", "running", event="start", guards=[self._guard_fail_reason]
        )
        result = sm.transition("start")
        assert result.success is False
        assert "not allowed" in result.guard_failures

    def test_can_transition(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start")
        assert sm.can_transition("start") is True
        assert sm.can_transition("finish") is False

    def test_can_transition_with_failing_guard(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start", guards=[self._guard_fail])
        assert sm.can_transition("start") is False


class TestStateMachineForceTransition:
    def test_force_transition(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start")
        result = sm.force_transition("running")
        assert result.success is True
        assert sm.current_state == "running"

    def test_force_transition_to_invalid_state(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        with pytest.raises(ValueError, match="not registered"):
            sm.force_transition("nonexistent")

    def test_force_transition_skips_guards(self) -> None:
        def deny_all(ctx: TransitionContext) -> bool:
            return False

        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start", guards=[deny_all])
        result = sm.force_transition("running")
        assert result.success is True
        assert sm.current_state == "running"

    def test_force_transition_publishes_event(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("test.state.changed", lambda e: received.append(e))
        sm = StateMachine(name="test", event_bus=bus)
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_transition("idle", "running", event="start")
        sm.force_transition("running")
        assert len(received) == 1
        assert received[0].data["new_state"] == "running"


class TestStateMachineToDict:
    def test_to_dict(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("running")
        sm.add_state("done", is_terminal=True)
        sm.add_transition("idle", "running", event="start")
        sm.add_transition("running", "done", event="finish")
        d = sm.to_dict()
        assert d["name"] == "test"
        assert d["current_state"] == "idle"
        assert len(d["states"]) == 3
        assert len(d["transitions"]) == 2


# ---------------------------------------------------------------------------
# Export tests
# ---------------------------------------------------------------------------


class TestExportMermaid:
    def test_basic(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("done", is_terminal=True)
        sm.add_transition("idle", "done", event="go")
        result = to_mermaid(sm)
        assert "stateDiagram-v2" in result
        assert "[*] --> idle" in result
        assert "done --> [*]" in result
        assert "idle --> done : go" in result

    def test_with_display_name(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True, display_name="Idle State")
        sm.add_state("done", is_terminal=True)
        sm.add_transition("idle", "done", event="go")
        result = to_mermaid(sm)
        assert "idle : Idle State" in result

    def test_with_guards(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("done", is_terminal=True)
        sm.add_transition("idle", "done", event="go", guards=[lambda ctx: True])
        result = to_mermaid(sm)
        assert "[1 guard(s)]" in result


class TestExportDot:
    def test_basic(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("done", is_terminal=True)
        sm.add_transition("idle", "done", event="go")
        result = to_dot(sm)
        assert 'digraph "test"' in result
        assert "rankdir=LR" in result
        assert "idle -> done" in result


class TestExportText:
    def test_basic(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("done", is_terminal=True)
        sm.add_transition("idle", "done", event="go")
        result = to_text(sm)
        assert "State Machine: test" in result
        assert "Current state: idle" in result
        assert "States:" in result
        assert "Transitions:" in result
        assert "idle (initial)" in result
        assert "done (terminal)" in result

    def test_with_history(self) -> None:
        sm = StateMachine(name="test")
        sm.add_state("idle", is_initial=True)
        sm.add_state("done", is_terminal=True)
        sm.add_transition("idle", "done", event="go")
        sm.transition("go")
        result = to_text(sm)
        assert "History (1 transitions):" in result
        assert "[OK]" in result
