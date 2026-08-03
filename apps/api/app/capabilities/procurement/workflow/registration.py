"""RFQ and purchase order workflow and approval registration for MB Nexus.

Provides deterministic lists of the RFQ and purchase order workflow
definitions and approval chains, plus helpers that register them into a
WorkflowRegistry and an ApprovalRegistry using the existing registry
patterns. Mirrors the RFQ policy and execution handler registrations.
"""

from __future__ import annotations

from app.capabilities.procurement.workflow.purchase_order_approval import (
    PO_ISSUE_APPROVAL_CHAIN,
)
from app.capabilities.procurement.workflow.purchase_order_workflow import (
    PURCHASE_ORDER_WORKFLOW,
)
from app.capabilities.procurement.workflow.purchase_order_workflow import (
    WORKFLOW_ID as PO_WORKFLOW_ID,
)
from app.capabilities.procurement.workflow.rfq_approval import RFQ_AWARD_APPROVAL_CHAIN
from app.capabilities.procurement.workflow.rfq_workflow import RFQ_WORKFLOW, WORKFLOW_ID
from app.core.approval.chain import ApprovalChain
from app.core.approval.registry import ApprovalRegistry
from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.registry import WorkflowRegistry


def get_rfq_workflow() -> WorkflowDefinition:
    """Return the RFQ workflow definition."""
    return RFQ_WORKFLOW


def register_rfq_workflow(registry: WorkflowRegistry) -> str:
    """Register the RFQ workflow definition into the given registry.

    Args:
        registry: The WorkflowRegistry to register into.

    Returns:
        The registered workflow ID.
    """
    registry.register(RFQ_WORKFLOW)
    return WORKFLOW_ID


def get_rfq_approval_chains() -> list[ApprovalChain]:
    """Return the RFQ approval chains in deterministic order.

    Only the RFQ award intent requires approval.
    """
    return [RFQ_AWARD_APPROVAL_CHAIN]


def register_rfq_approval(registry: ApprovalRegistry) -> list[str]:
    """Register the RFQ approval chains into the given registry.

    Args:
        registry: The ApprovalRegistry to register into.

    Returns:
        The registered intent types.
    """
    intent_types: list[str] = []
    for chain in get_rfq_approval_chains():
        registry.register(chain)
        intent_types.append(chain.intent_type)
    return intent_types


def get_po_workflow() -> WorkflowDefinition:
    """Return the purchase order workflow definition."""
    return PURCHASE_ORDER_WORKFLOW


def register_po_workflow(registry: WorkflowRegistry) -> str:
    """Register the purchase order workflow definition into the given registry.

    Args:
        registry: The WorkflowRegistry to register into.

    Returns:
        The registered workflow ID.
    """
    registry.register(PURCHASE_ORDER_WORKFLOW)
    return PO_WORKFLOW_ID


def get_po_approval_chains() -> list[ApprovalChain]:
    """Return the purchase order approval chains in deterministic order.

    Only the purchase order issue intent requires approval.
    """
    return [PO_ISSUE_APPROVAL_CHAIN]


def register_po_approval(registry: ApprovalRegistry) -> list[str]:
    """Register the purchase order approval chains into the given registry.

    Args:
        registry: The ApprovalRegistry to register into.

    Returns:
        The registered intent types.
    """
    intent_types: list[str] = []
    for chain in get_po_approval_chains():
        registry.register(chain)
        intent_types.append(chain.intent_type)
    return intent_types
