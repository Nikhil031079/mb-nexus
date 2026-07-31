"""Purchase requisition lifecycle.

Builds a generic StateMachine (from ``app.core.lifecycle.state_machine``)
that models the purchase requisition status transitions. The core Lifecycle
framework is reused as-is — no custom state machine is defined.
"""

from __future__ import annotations

from app.core.events.bus import EventBus
from app.core.lifecycle.state_machine import StateMachine

STATE_DRAFT = "draft"
STATE_SUBMITTED = "submitted"
STATE_UNDER_REVIEW = "under_review"
STATE_APPROVED = "approved"
STATE_REJECTED = "rejected"
STATE_CANCELLED = "cancelled"
STATE_CONVERTED_TO_RFQ = "converted_to_rfq"

TERMINAL_STATES = (STATE_REJECTED, STATE_CANCELLED, STATE_CONVERTED_TO_RFQ)

EVENT_SUBMIT = "submit"
EVENT_BEGIN_REVIEW = "begin_review"
EVENT_APPROVE = "approve"
EVENT_REJECT = "reject"
EVENT_CANCEL = "cancel"
EVENT_CONVERT = "convert"


def build_purchase_requisition_lifecycle(
    name: str = "purchase_requisition",
    event_bus: EventBus | None = None,
) -> StateMachine:
    """Build a StateMachine modelling the purchase requisition lifecycle.

    States: draft → submitted → under_review → approved (→ converted_to_rfq)
    or rejected / cancelled from any active state.
    """
    sm = StateMachine(name=name, event_bus=event_bus)

    sm.add_state(STATE_DRAFT, is_initial=True)
    sm.add_state(STATE_SUBMITTED)
    sm.add_state(STATE_UNDER_REVIEW)
    sm.add_state(STATE_APPROVED)
    sm.add_state(STATE_REJECTED, is_terminal=True)
    sm.add_state(STATE_CANCELLED, is_terminal=True)
    sm.add_state(STATE_CONVERTED_TO_RFQ, is_terminal=True)

    sm.add_transition(STATE_DRAFT, STATE_SUBMITTED, event=EVENT_SUBMIT)
    sm.add_transition(STATE_SUBMITTED, STATE_UNDER_REVIEW, event=EVENT_BEGIN_REVIEW)
    sm.add_transition(STATE_UNDER_REVIEW, STATE_APPROVED, event=EVENT_APPROVE)
    sm.add_transition(STATE_SUBMITTED, STATE_REJECTED, event=EVENT_REJECT)
    sm.add_transition(STATE_UNDER_REVIEW, STATE_REJECTED, event=EVENT_REJECT)
    sm.add_transition(STATE_DRAFT, STATE_CANCELLED, event=EVENT_CANCEL)
    sm.add_transition(STATE_SUBMITTED, STATE_CANCELLED, event=EVENT_CANCEL)
    sm.add_transition(STATE_UNDER_REVIEW, STATE_CANCELLED, event=EVENT_CANCEL)
    sm.add_transition(STATE_APPROVED, STATE_CONVERTED_TO_RFQ, event=EVENT_CONVERT)

    return sm
