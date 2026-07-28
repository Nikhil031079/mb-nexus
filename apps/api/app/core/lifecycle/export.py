"""Lifecycle visualization and export for MB Nexus.

Converts state machine definitions to Mermaid, Graphviz DOT,
and plain-text formats for documentation and debugging.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.lifecycle.state_machine import StateMachine


def to_mermaid(sm: StateMachine) -> str:
    """Export a state machine as a Mermaid state diagram.

    Args:
        sm: The StateMachine to visualize.

    Returns:
        Mermaid stateDiagram-v2 source.
    """
    lines: list[str] = ["stateDiagram-v2"]

    for meta in sm.states:
        if meta.is_initial:
            lines.append(f"    [*] --> {meta.name}")
        if meta.is_terminal:
            lines.append(f"    {meta.name} --> [*]")
        if meta.display_name and meta.display_name != meta.name:
            lines.append(f"    {meta.name} : {meta.display_name}")

    seen: set[tuple[str, str, str]] = set()
    for t in sm.history:
        key = (t.old_state, t.new_state, t.transition.event)
        if key not in seen:
            seen.add(key)

    for t in sm.transitions:
        label = t.event
        if t.guards:
            label += f" [{len(t.guards)} guard(s)]"
        lines.append(f"    {t.source} --> {t.target} : {label}")

    return "\n".join(lines)


def to_dot(sm: StateMachine) -> str:
    """Export a state machine as a Graphviz DOT digraph.

    Args:
        sm: The StateMachine to visualize.

    Returns:
        DOT source string.
    """
    lines: list[str] = [
        f'digraph "{sm.name}" {{',
        "    rankdir=LR",
        '    node [shape=circle]',
        "",
    ]

    for meta in sm.states:
        if meta.is_initial:
            lines.append(f'    __start [shape=point, label=""]')
            lines.append(f'    __start -> {meta.name}')
        if meta.is_terminal:
            lines.append(f'    {meta.name} [shape=doublecircle]')
        if meta.display_name and meta.display_name != meta.name:
            lines.append(f'    {meta.name} [label="{meta.display_name}"]')

    lines.append("")
    for t in sm.transitions:
        label = t.event
        if t.guards:
            label += f" ({len(t.guards)} guard(s))"
        lines.append(f'    {t.source} -> {t.target} [label="{label}"]')

    lines.append("}")
    return "\n".join(lines)


def to_text(sm: StateMachine) -> str:
    """Export a state machine as a plain-text representation.

    Args:
        sm: The StateMachine to visualize.

    Returns:
        Human-readable text description.
    """
    parts: list[str] = [f"State Machine: {sm.name}", f"Current state: {sm.current_state}", ""]

    parts.append("States:")
    for meta in sm.states:
        flags: list[str] = []
        if meta.is_initial:
            flags.append("initial")
        if meta.is_terminal:
            flags.append("terminal")
        flag_str = f" ({', '.join(flags)})" if flags else ""
        parts.append(f"  - {meta.name}{flag_str}")

    parts.append("")
    parts.append("Transitions:")
    for t in sm.transitions:
        guard_str = f" [{len(t.guards)} guard(s)]" if t.guards else ""
        parts.append(f"  {t.source} --[{t.event}]--> {t.target}{guard_str}")

    if sm.history:
        parts.append("")
        parts.append(f"History ({len(sm.history)} transitions):")
        for entry in sm.history:
            status = "OK" if entry.success else "DENIED"
            parts.append(
                f"  {entry.old_state} --[{entry.transition.event}]--> "
                f"{entry.new_state} [{status}]"
            )

    return "\n".join(parts)
