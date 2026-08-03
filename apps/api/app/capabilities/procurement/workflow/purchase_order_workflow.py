"""Purchase order workflow definition.

Defines the declarative workflow template used by the generic Workflow
engine: Create Purchase Order → Issue Purchase Order (approval required)
→ Close Purchase Order → Workflow Complete. The core Workflow framework
is reused as-is.
"""

from __future__ import annotations

from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.step import StepType, WorkflowStep

WORKFLOW_ID = "procurement.purchase_order"

PURCHASE_ORDER_WORKFLOW = WorkflowDefinition(
    id=WORKFLOW_ID,
    name="Purchase Order",
    version=1,
    description=(
        "Create Purchase Order → Issue Purchase Order (requires approval) → "
        "Close Purchase Order → Workflow Complete"
    ),
    steps=(
        WorkflowStep(
            id="create_po",
            type=StepType.EXECUTION,
            name="Create Purchase Order",
            next_step="issue_po",
        ),
        WorkflowStep(
            id="issue_po",
            type=StepType.APPROVAL,
            name="Approve Purchase Order Issue",
            configuration={"approval_intent": "procurement.purchase_order.issue"},
            next_step="close_po",
        ),
        WorkflowStep(
            id="close_po",
            type=StepType.EXECUTION,
            name="Close Purchase Order",
            next_step="completed",
        ),
        WorkflowStep(
            id="completed",
            type=StepType.EXECUTION,
            name="Workflow Complete",
        ),
    ),
)
