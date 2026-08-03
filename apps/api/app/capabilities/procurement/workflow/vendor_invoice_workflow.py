"""Vendor invoice workflow definition.

Defines the declarative workflow template used by the generic Workflow
engine: Create Vendor Invoice → Approve Vendor Invoice → Pay Vendor
Invoice (approval required) → Workflow Complete. The core Workflow
framework is reused as-is.
"""

from __future__ import annotations

from app.capabilities.procurement.intents import INTENT_TYPE_VENDOR_INVOICE_PAY
from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.step import StepType, WorkflowStep

WORKFLOW_ID = "procurement.vendor_invoice"

VENDOR_INVOICE_WORKFLOW = WorkflowDefinition(
    id=WORKFLOW_ID,
    name="Vendor Invoice",
    version=1,
    description=(
        "Create Vendor Invoice → Approve Vendor Invoice → Pay Vendor Invoice "
        "(requires approval) → Workflow Complete"
    ),
    steps=(
        WorkflowStep(
            id="create_invoice",
            type=StepType.EXECUTION,
            name="Create Vendor Invoice",
            next_step="approve_invoice",
        ),
        WorkflowStep(
            id="approve_invoice",
            type=StepType.EXECUTION,
            name="Approve Vendor Invoice",
            next_step="pay_invoice",
        ),
        WorkflowStep(
            id="pay_invoice",
            type=StepType.APPROVAL,
            name="Approve Vendor Invoice Payment",
            configuration={"approval_intent": INTENT_TYPE_VENDOR_INVOICE_PAY},
            next_step="completed",
        ),
        WorkflowStep(
            id="completed",
            type=StepType.EXECUTION,
            name="Workflow Complete",
        ),
    ),
)
