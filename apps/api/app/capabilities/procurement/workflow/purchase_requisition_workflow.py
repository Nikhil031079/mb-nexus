"""Purchase requisition workflow definition.

Defines the declarative workflow template used by the generic Workflow
engine: Create PR → Policy → Approval → Execution → Completed. The core
Workflow framework is reused as-is.
"""

from __future__ import annotations

from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.step import StepType, WorkflowStep

WORKFLOW_ID = "procurement.purchase_requisition"

PURCHASE_REQUISITION_WORKFLOW = WorkflowDefinition(
    id=WORKFLOW_ID,
    name="Purchase Requisition",
    version=1,
    description="Create PR → Policy → Approval → Execution → Completed",
    steps=(
        WorkflowStep(
            id="create_pr",
            type=StepType.EXECUTION,
            name="Create Purchase Requisition",
            next_step="policy",
        ),
        WorkflowStep(
            id="policy",
            type=StepType.CONDITION,
            name="Policy Evaluation",
            configuration={"condition": "policy_passed"},
            next_step="approval",
        ),
        WorkflowStep(
            id="approval",
            type=StepType.APPROVAL,
            name="Manager Approval",
            next_step="execute",
        ),
        WorkflowStep(
            id="execute",
            type=StepType.EXECUTION,
            name="Execute Requisition",
            next_step="completed",
        ),
        WorkflowStep(
            id="completed",
            type=StepType.EXECUTION,
            name="Completed",
        ),
    ),
)
