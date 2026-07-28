"""Generic lifecycle types for MB Nexus.

Provides reusable data structures for state machines: states, transitions,
guards, and results. No logic — only data.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# Guard
# ---------------------------------------------------------------------------

Guard = Callable[["TransitionContext"], bool | str]
"""A guard function that validates a transition.

Return True to allow the transition, or a string reason to deny it.
"""


# ---------------------------------------------------------------------------
# Transition
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Transition:
    """Defines a valid state transition.

    Attributes:
        source: The state the machine must be in for this transition.
        target: The state to transition to.
        event: The event/trigger name that initiates this transition.
        guards: Ordered list of guard callables that must all pass.
        metadata: Arbitrary metadata attached to the transition.
    """

    source: str
    target: str
    event: str
    guards: tuple[Guard, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# State metadata
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StateMetadata:
    """Metadata about a state in a state machine.

    Attributes:
        name: The state identifier.
        is_initial: Whether this is the starting state.
        is_terminal: Whether transitions out of this state are forbidden.
        display_name: Human-readable label.
        metadata: Arbitrary key/value metadata.
    """

    name: str
    is_initial: bool = False
    is_terminal: bool = False
    display_name: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.display_name:
            object.__setattr__(self, "display_name", self.name)


# ---------------------------------------------------------------------------
# Transition context (passed to guards)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TransitionContext:
    """Context provided to guard functions during a transition.

    Attributes:
        source: Current state before the transition.
        target: Intended target state.
        event: The trigger event.
        payload: Arbitrary data attached to the trigger.
    """

    source: str
    target: str
    event: str
    payload: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Transition result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TransitionResult:
    """Result of attempting a state transition.

    Attributes:
        transition: The Transition that was attempted.
        success: Whether the transition completed.
        old_state: The state before the transition.
        new_state: The state after the transition (same as old if failed).
        guard_failures: List of reasons a guard denied the transition.
        payload: Data carried through the transition.
    """

    transition: Transition
    success: bool
    old_state: str
    new_state: str
    guard_failures: tuple[str, ...] = ()
    payload: dict[str, Any] = field(default_factory=dict)
