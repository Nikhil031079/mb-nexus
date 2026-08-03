"""Purchase requisition, RFQ, purchase order, goods receipt, and vendor invoice workflow definitions.

Reuses the generic Lifecycle and Workflow frameworks from the core
platform — no custom state machine or workflow engine is created.
"""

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

__all__ = [
    "GOODS_RECEIPT_WORKFLOW",
    "GRN_RECEIVE_APPROVAL_CHAIN",
    "GRN_WORKFLOW_ID",
    "PO_ISSUE_APPROVAL_CHAIN",
    "PO_WORKFLOW_ID",
    "PURCHASE_ORDER_WORKFLOW",
    "RFQ_AWARD_APPROVAL_CHAIN",
    "RFQ_WORKFLOW",
    "VENDOR_INVOICE_PAY_APPROVAL_CHAIN",
    "VENDOR_INVOICE_WORKFLOW",
    "VENDOR_INVOICE_WORKFLOW_ID",
    "WORKFLOW_ID",
]
