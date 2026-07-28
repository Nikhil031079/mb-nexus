"""Intent state machine for MB Nexus.

Wraps the generic StateMachine to define the Intent lifecycle:
DRAFT -> PENDING -> APPROVED/REJECTED -> EXECUTING -> COMPLETED/FAILED/CANCELLED
"""

from __future__ import annotations

import logging
from typing import Any

from app.core.events.bus import EventBus
from app.core.intent.enums import IntentStatus
from app.core.intent.exceptions import IntentStateError
from app.core.intent.models import Intent
from app.core.intent.repository import IntentRepository
from app.core.lifecycle.state_machine import StateMachine
from app.core.lifecycle.types import Guard, TransitionContext

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Built-in guards
# ---------------------------------------------------------------------------

def require_payload_guard(ctx: TransitionContext) -> bool | str:
    """Allow transition only if payload contains intent_id."""
    if not ctx.payload.get("intent_id"):
        return "Payload must include 'intent_id'"
    return True


def require_reason_guard(ctx: TransitionContext) -> bool | str:
    """Allow reject/cancel only if payload contains a reason."""
    if not ctx.payload.get("reason"):
        return "Payload must include 'reason' for this transition"
    return True


# ---------------------------------------------------------------------------
# Intent-specific state machine
# ---------------------------------------------------------------------------

class IntentStateMachine:
    """Domain-aware state machine for Intent lifecycle.

    Uses the generic StateMachine under the hood with the IntentStatus
    enum states and validated transitions.

    Example usage::

        sm = IntentStateMachine(event_bus=bus, repository=repo)
        result = await sm.transition(intent, "submit")
    """

    MACHINE_NAME = "intent"

    def __init__(
        self,
        event_bus: EventBus | None = None,
        repository: IntentRepository | None = None,
        guards: dict[str, list[Guard]] | None = None,
    ) -> None:
        self._event_bus = event_bus or EventBus()
        self._repository = repository or IntentRepository()
        self._machines: dict[str, StateMachine] = {}
        self._extra_guards = guards or {}

    def _build_machine(self) -> StateMachine:
        """Build a fresh generic StateMachine for the Intent lifecycle."""
        sm = StateMachine(
            name=self.MACHINE_NAME,
            event_bus=self._event_bus,
            initial_state=IntentStatus.DRAFT.value,
        )

        sm.add_state(IntentStatus.DRAFT.value, is_initial=True, display_name="Draft")
        sm.add_state(IntentStatus.PENDING.value, display_name="Pending")
        sm.add_state(IntentStatus.APPROVED.value, display_name="Approved")
        sm.add_state(IntentStatus.REJECTED.value, display_name="Rejected")
        sm.add_state(IntentStatus.EXECUTING.value, display_name="Executing")
        sm.add_state(IntentStatus.COMPLETED.value, is_terminal=True, display_name="Completed")
        sm.add_state(IntentStatus.FAILED.value, is_terminal=True, display_name="Failed")
        sm.add_state(IntentStatus.CANCELLED.value, is_terminal=True, display_name="Cancelled")

        draft_guards = self._extra_guards.get("submit", [])
        pending_guards = self._extra_guards.get("approve", [])
        reject_guards = self._extra_guards.get("reject", [require_reason_guard])
        cancel_guards = self._extra_guards.get("cancel", [require_reason_guard])
        execute_guards = self._extra_guards.get("execute", [])
        complete_guards = self._extra_guards.get("complete", [])
        fail_guards = self._extra_guards.get("fail", [])

        sm.add_transition("draft", "pending", "submit", guards=draft_guards)
        sm.add_transition("pending", "approved", "approve", guards=pending_guards)
        sm.add_transition("pending", "rejected", "reject", guards=reject_guards)
        sm.add_transition("pending", "cancelled", "cancel", guards=cancel_guards)
        sm.add_transition("approved", "executing", "execute", guards=execute_guards)
        sm.add_transition("executing", "completed", "complete", guards=complete_guards)
        sm.add_transition("executing", "failed", "fail", guards=fail_guards)
        sm.add_transition("executing", "cancelled", "cancel", guards=cancel_guards)

        return sm

    def _get_or_create_machine(self, intent_id: str) -> StateMachine:
        """Get or create a machine instance for a specific intent."""
        if intent_id not in self._machines:
            self._machines[intent_id] = self._build_machine()
        return self._machines[intent_id]

    def get_machine(self, intent_id: str) -> StateMachine | None:
        """Get the generic StateMachine for an intent, if it exists."""
        return self._machines.get(intent_id)

    def get_state(self, intent_id: str) -> str | None:
        """Get the current state of an intent."""
        machine = self._machines.get(intent_id)
        return machine.current_state if machine else None

    def get_valid_events(self, intent_id: str) -> list[str]:
        """Get valid event names for an intent's current state."""
        machine = self._machines.get(intent_id)
        if machine is None:
            return []
        return machine.get_valid_events()

    def get_history(self, intent_id: str) -> list:
        """Get the transition history for an intent."""
        machine = self._machines.get(intent_id)
        if machine is None:
            return []
        return machine.history

    async def transition(
        self,
        intent: Intent,
        event: str,
        payload: dict[str, Any] | None = None,
    ) -> Any:
        """Execute a lifecycle transition for an Intent.

        Syncs the machine state with the Intent's persisted status,
        executes the transition, and persists the new status.

        Args:
            intent: The Intent to transition.
            event: The transition event name.
            payload: Optional extra data for guards.

        Returns:
            TransitionResult from the underlying StateMachine.

        Raises:
            IntentStateError: If the transition is not valid.
        """
        machine = self._get_or_create_machine(intent.intent_id)

        persisted = await self._repository.get_by_id(intent.intent_id)
        current_status = persisted.status.value if persisted else intent.status.value

        if machine.current_state != current_status:
            machine.force_transition(current_status)

        merged_payload = {"intent_id": intent.intent_id, **(payload or {})}

        try:
            result = machine.transition(event, payload=merged_payload)
        except ValueError as exc:
            raise IntentStateError(str(exc)) from exc

        if result.success:
            new_status = IntentStatus(result.new_state)
            await self._repository.update_status(intent.intent_id, new_status)
            logger.info(
                "Intent %s: %s --[%s]--> %s",
                intent.intent_id, result.old_state, event, result.new_state,
            )
        else:
            logger.warning(
                "Intent %s: transition '%s' denied (failures=%s)",
                intent.intent_id, event, result.guard_failures,
            )

        return result

    async def transition_by_id(
        self,
        intent_id: str,
        event: str,
        payload: dict[str, Any] | None = None,
    ) -> Any:
        """Execute a lifecycle transition by intent ID.

        Fetches the Intent from the repository, then delegates to
        ``transition``.

        Args:
            intent_id: The Intent identifier.
            event: The transition event name.
            payload: Optional extra data for guards.

        Returns:
            TransitionResult from the underlying StateMachine.

        Raises:
            IntentStateError: If the Intent is not found or the
                transition is invalid.
        """
        intent = await self._repository.get_by_id_required(intent_id)
        return await self.transition(intent, event, payload)

    def export_mermaid(self, intent_id: str) -> str:
        """Export the Mermaid diagram for an intent's state machine."""
        from app.core.lifecycle.export import to_mermaid

        machine = self._get_or_create_machine(intent_id)
        return to_mermaid(machine)

    def export_dot(self, intent_id: str) -> str:
        """Export the DOT graph for an intent's state machine."""
        from app.core.lifecycle.export import to_dot

        machine = self._get_or_create_machine(intent_id)
        return to_dot(machine)

    def export_text(self, intent_id: str) -> str:
        """Export the plain-text representation for an intent's state machine."""
        from app.core.lifecycle.export import to_text

        machine = self._get_or_create_machine(intent_id)
        return to_text(machine)
