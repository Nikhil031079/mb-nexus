"""Goods receipt workflow definition.

Defines the declarative workflow template used by the generic Workflow
engine: Create Goods Receipt → Receive Goods Receipt (approval required)
→ Complete Goods Receipt → Workflow Complete. The core Workflow
framework is reused as-is.
"""

from __future__ import annotations

from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.step import StepType, WorkflowStep

WORKFLOW_ID = "procurement.goods_receipt"

GOODS_RECEIPT_WORKFLOW = WorkflowDefinition(
    id=WORKFLOW_ID,
    name="Goods Receipt",
    version=1,
    description=(
        "Create Goods Receipt → Receive Goods Receipt (requires approval) → "
        "Complete Goods Receipt → Workflow Complete"
    ),
    steps=(
        WorkflowStep(
            id="create_grn",
            type=StepType.EXECUTION,
            name="Create Goods Receipt",
            next_step="receive_grn",
        ),
        WorkflowStep(
            id="receive_grn",
            type=StepType.APPROVAL,
            name="Approve Goods Receipt Receive",
            configuration={"approval_intent": "procurement.goods_receipt.receive"},
            next_step="complete_grn",
        ),
        WorkflowStep(
            id="complete_grn",
            type=StepType.EXECUTION,
            name="Complete Goods Receipt",
            next_step="completed",
        ),
        WorkflowStep(
            id="completed",
            type=StepType.EXECUTION,
            name="Workflow Complete",
        ),
    ),
)
