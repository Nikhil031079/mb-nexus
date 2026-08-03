"""RFQ workflow definition.

Defines the declarative workflow template used by the generic Workflow
engine: Approved Purchase Requisition → Create RFQ → Issue RFQ → Receive
Supplier Quotations → Close RFQ → Evaluate Quotations → Award Supplier →
Workflow Complete. The core Workflow framework is reused as-is.
"""

from __future__ import annotations

from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.step import StepType, WorkflowStep

WORKFLOW_ID = "procurement.rfq"

RFQ_WORKFLOW = WorkflowDefinition(
    id=WORKFLOW_ID,
    name="RFQ (Request for Quotation)",
    version=1,
    description=(
        "Approved Purchase Requisition → Create RFQ → Issue RFQ → "
        "Receive Supplier Quotations → Close RFQ → Evaluate Quotations → "
        "Award Supplier → Workflow Complete"
    ),
    steps=(
        WorkflowStep(
            id="approved_requisition",
            type=StepType.CONDITION,
            name="Approved Purchase Requisition",
            configuration={"condition": "requisition_approved"},
            next_step="create_rfq",
        ),
        WorkflowStep(
            id="create_rfq",
            type=StepType.EXECUTION,
            name="Create RFQ",
            next_step="issue_rfq",
        ),
        WorkflowStep(
            id="issue_rfq",
            type=StepType.EXECUTION,
            name="Issue RFQ",
            next_step="receive_quotations",
        ),
        WorkflowStep(
            id="receive_quotations",
            type=StepType.EXECUTION,
            name="Receive Supplier Quotations",
            next_step="close_rfq",
        ),
        WorkflowStep(
            id="close_rfq",
            type=StepType.EXECUTION,
            name="Close RFQ",
            next_step="evaluate_quotations",
        ),
        WorkflowStep(
            id="evaluate_quotations",
            type=StepType.EXECUTION,
            name="Evaluate Quotations",
            next_step="award_supplier",
        ),
        WorkflowStep(
            id="award_supplier",
            type=StepType.APPROVAL,
            name="Award Supplier",
            next_step="completed",
        ),
        WorkflowStep(
            id="completed",
            type=StepType.EXECUTION,
            name="Workflow Complete",
        ),
    ),
)
