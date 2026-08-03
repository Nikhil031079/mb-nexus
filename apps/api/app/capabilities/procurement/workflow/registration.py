"""RFQ, purchase order, goods receipt, and vendor invoice workflow and approval registration for MB Nexus.

Provides deterministic lists of the RFQ, purchase order, goods receipt,
and vendor invoice workflow definitions and approval chains, plus helpers
that register them into a WorkflowRegistry and an ApprovalRegistry using
the existing registry patterns. Mirrors the RFQ policy and execution
handler registrations.
"""

from __future__ import annotations

from app.capabilities.procurement.workflow.goods_receipt_approval import (
    GRN_RECEIVE_APPROVAL_CHAIN,
)
from app.capabilities.procurement.workflow.goods_receipt_workflow import (
    GOODS_RECEIPT_WORKFLOW,
)
from app.capabilities.procurement.workflow.goods_receipt_workflow import (
    WORKFLOW_ID as GRN_WORKFLOW_ID,
)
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
from app.capabilities.procurement.workflow.vendor_invoice_approval import (
    VENDOR_INVOICE_PAY_APPROVAL_CHAIN,
)
from app.capabilities.procurement.workflow.vendor_invoice_workflow import (
    VENDOR_INVOICE_WORKFLOW,
)
from app.capabilities.procurement.workflow.vendor_invoice_workflow import (
    WORKFLOW_ID as VENDOR_INVOICE_WORKFLOW_ID,
)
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


def get_grn_workflow() -> WorkflowDefinition:
    """Return the goods receipt workflow definition."""
    return GOODS_RECEIPT_WORKFLOW


def register_grn_workflow(registry: WorkflowRegistry) -> str:
    """Register the goods receipt workflow definition into the given registry.

    Args:
        registry: The WorkflowRegistry to register into.

    Returns:
        The registered workflow ID.
    """
    registry.register(GOODS_RECEIPT_WORKFLOW)
    return GRN_WORKFLOW_ID


def get_grn_approval_chains() -> list[ApprovalChain]:
    """Return the goods receipt approval chains in deterministic order.

    Only the goods receipt receive intent requires approval.
    """
    return [GRN_RECEIVE_APPROVAL_CHAIN]


def register_grn_approval(registry: ApprovalRegistry) -> list[str]:
    """Register the goods receipt approval chains into the given registry.

    Args:
        registry: The ApprovalRegistry to register into.

    Returns:
        The registered intent types.
    """
    intent_types: list[str] = []
    for chain in get_grn_approval_chains():
        registry.register(chain)
        intent_types.append(chain.intent_type)
    return intent_types


def get_vendor_invoice_workflow() -> WorkflowDefinition:
    """Return the vendor invoice workflow definition."""
    return VENDOR_INVOICE_WORKFLOW


def register_vendor_invoice_workflow(registry: WorkflowRegistry) -> str:
    """Register the vendor invoice workflow definition into the given registry.

    Args:
        registry: The WorkflowRegistry to register into.

    Returns:
        The registered workflow ID.
    """
    registry.register(VENDOR_INVOICE_WORKFLOW)
    return VENDOR_INVOICE_WORKFLOW_ID


def get_vendor_invoice_approval_chains() -> list[ApprovalChain]:
    """Return the vendor invoice approval chains in deterministic order.

    Only the vendor invoice pay intent requires approval.
    """
    return [VENDOR_INVOICE_PAY_APPROVAL_CHAIN]


def register_vendor_invoice_approval(registry: ApprovalRegistry) -> list[str]:
    """Register the vendor invoice approval chains into the given registry.

    Args:
        registry: The ApprovalRegistry to register into.

    Returns:
        The registered intent types.
    """
    intent_types: list[str] = []
    for chain in get_vendor_invoice_approval_chains():
        registry.register(chain)
        intent_types.append(chain.intent_type)
    return intent_types
