"""RFQ, purchase order, and goods receipt intents for MB Nexus.

Typed intent definitions for the RFQ (Request for Quotation), purchase
order, and goods receipt domains, built on the existing Intent Platform.
Each intent is an immutable subclass of the platform ``Intent`` model with
its ``intent_type`` pre-set, so the shared validation, policy, and
execution pipeline can be reused unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.intent.models import Intent

INTENT_TYPE_RFQ_CREATE = "procurement.rfq.create"
INTENT_TYPE_RFQ_UPDATE = "procurement.rfq.update"
INTENT_TYPE_RFQ_ISSUE = "procurement.rfq.issue"
INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT = "procurement.supplier_quotation.submit"
INTENT_TYPE_RFQ_CLOSE = "procurement.rfq.close"
INTENT_TYPE_RFQ_AWARD = "procurement.rfq.award"

RFQ_INTENT_TYPES = (
    INTENT_TYPE_RFQ_CREATE,
    INTENT_TYPE_RFQ_UPDATE,
    INTENT_TYPE_RFQ_ISSUE,
    INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT,
    INTENT_TYPE_RFQ_CLOSE,
    INTENT_TYPE_RFQ_AWARD,
)

INTENT_TYPE_PURCHASE_ORDER_CREATE = "procurement.purchase_order.create"
INTENT_TYPE_PURCHASE_ORDER_ISSUE = "procurement.purchase_order.issue"
INTENT_TYPE_PURCHASE_ORDER_CANCEL = "procurement.purchase_order.cancel"
INTENT_TYPE_PURCHASE_ORDER_CLOSE = "procurement.purchase_order.close"

PURCHASE_ORDER_INTENT_TYPES = (
    INTENT_TYPE_PURCHASE_ORDER_CREATE,
    INTENT_TYPE_PURCHASE_ORDER_ISSUE,
    INTENT_TYPE_PURCHASE_ORDER_CANCEL,
    INTENT_TYPE_PURCHASE_ORDER_CLOSE,
)

INTENT_TYPE_GOODS_RECEIPT_CREATE = "procurement.goods_receipt.create"
INTENT_TYPE_GOODS_RECEIPT_RECEIVE = "procurement.goods_receipt.receive"
INTENT_TYPE_GOODS_RECEIPT_COMPLETE = "procurement.goods_receipt.complete"
INTENT_TYPE_GOODS_RECEIPT_CANCEL = "procurement.goods_receipt.cancel"

GOODS_RECEIPT_INTENT_TYPES = (
    INTENT_TYPE_GOODS_RECEIPT_CREATE,
    INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
    INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
    INTENT_TYPE_GOODS_RECEIPT_CANCEL,
)


@dataclass(frozen=True, eq=False)
class RFQCreateIntent(Intent):
    """Intent to create a new Request for Quotation.

    The ``action_payload`` carries ``purchase_requisition_id``,
    ``title``, ``description``, ``issue_date``, ``closing_date``,
    ``currency``, ``remarks``, and ``items`` (JSON string of line items).
    """

    intent_type: str = INTENT_TYPE_RFQ_CREATE
    description: str = "Create a new Request for Quotation"


@dataclass(frozen=True, eq=False)
class RFQIssueIntent(Intent):
    """Intent to issue an RFQ to one or more suppliers.

    The ``action_payload`` carries ``rfq_id``, ``rfq_number``,
    ``issue_date``, ``closing_date``, and ``supplier_ids`` (a list or
    JSON string of supplier identifiers).
    """

    intent_type: str = INTENT_TYPE_RFQ_ISSUE
    description: str = "Issue an RFQ to suppliers"


@dataclass(frozen=True, eq=False)
class SupplierQuotationSubmitIntent(Intent):
    """Intent to submit a supplier quotation for an RFQ.

    The ``action_payload`` carries ``rfq_id``, ``supplier_id``,
    ``quotation_number``, ``submission_date``, ``currency``,
    ``delivery_days``, ``payment_terms``, ``total_amount``, and
    ``items`` (JSON string of quoted line items).
    """

    intent_type: str = INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT
    description: str = "Submit a supplier quotation for an RFQ"


@dataclass(frozen=True, eq=False)
class RFQUpdateIntent(Intent):
    """Intent to update an existing Request for Quotation.

    The ``action_payload`` carries ``rfq_id``, ``rfq_number``, ``title``,
    ``description``, ``issue_date``, ``closing_date``, ``currency``,
    ``remarks``, and ``items`` (JSON string of line items).
    """

    intent_type: str = INTENT_TYPE_RFQ_UPDATE
    description: str = "Update an existing Request for Quotation"


@dataclass(frozen=True, eq=False)
class RFQCloseIntent(Intent):
    """Intent to close an RFQ to further quotations.

    The ``action_payload`` carries ``rfq_id`` and ``rfq_number``.
    """

    intent_type: str = INTENT_TYPE_RFQ_CLOSE
    description: str = "Close an RFQ to further quotations"


@dataclass(frozen=True, eq=False)
class RFQAwardIntent(Intent):
    """Intent to award an RFQ to a winning supplier.

    The ``action_payload`` carries ``rfq_id``, ``rfq_number``,
    ``quotation_id``, ``supplier_id``, ``total_amount``, and ``remarks``.
    """

    intent_type: str = INTENT_TYPE_RFQ_AWARD
    description: str = "Award an RFQ to a supplier"


@dataclass(frozen=True, eq=False)
class PurchaseOrderCreateIntent(Intent):
    """Intent to create a new purchase order.

    The ``action_payload`` carries ``supplier_id``,
    ``purchase_requisition_id``, ``rfq_id``, ``quotation_id``,
    ``order_date``, ``expected_delivery``, ``currency``, ``remarks``, and
    ``items`` (JSON string of line items).
    """

    intent_type: str = INTENT_TYPE_PURCHASE_ORDER_CREATE
    description: str = "Create a new purchase order"


@dataclass(frozen=True, eq=False)
class PurchaseOrderIssueIntent(Intent):
    """Intent to issue a purchase order to a supplier.

    The ``action_payload`` carries ``po_id``, ``po_number``,
    ``order_date``, and ``expected_delivery``.
    """

    intent_type: str = INTENT_TYPE_PURCHASE_ORDER_ISSUE
    description: str = "Issue a purchase order to a supplier"


@dataclass(frozen=True, eq=False)
class PurchaseOrderCancelIntent(Intent):
    """Intent to cancel a purchase order.

    The ``action_payload`` carries ``po_id``, ``po_number``, and
    ``reason``.
    """

    intent_type: str = INTENT_TYPE_PURCHASE_ORDER_CANCEL
    description: str = "Cancel a purchase order"


@dataclass(frozen=True, eq=False)
class PurchaseOrderCloseIntent(Intent):
    """Intent to close a purchase order as fulfilled.

    The ``action_payload`` carries ``po_id`` and ``po_number``.
    """

    intent_type: str = INTENT_TYPE_PURCHASE_ORDER_CLOSE
    description: str = "Close a purchase order"


@dataclass(frozen=True, eq=False)
class GoodsReceiptCreateIntent(Intent):
    """Intent to create a new goods receipt.

    The ``action_payload`` carries ``po_id``, ``supplier_id``,
    ``warehouse_id``, ``received_date``, ``remarks``, and ``items`` (JSON
    string of received line items).
    """

    intent_type: str = INTENT_TYPE_GOODS_RECEIPT_CREATE
    description: str = "Create a new goods receipt"


@dataclass(frozen=True, eq=False)
class GoodsReceiptReceiveIntent(Intent):
    """Intent to receive a draft goods receipt into stock.

    The ``action_payload`` carries ``grn_id`` and ``grn_number``.
    """

    intent_type: str = INTENT_TYPE_GOODS_RECEIPT_RECEIVE
    description: str = "Receive a draft goods receipt into stock"


@dataclass(frozen=True, eq=False)
class GoodsReceiptCompleteIntent(Intent):
    """Intent to complete a received goods receipt.

    The ``action_payload`` carries ``grn_id`` and ``grn_number``.
    """

    intent_type: str = INTENT_TYPE_GOODS_RECEIPT_COMPLETE
    description: str = "Complete a received goods receipt"


@dataclass(frozen=True, eq=False)
class GoodsReceiptCancelIntent(Intent):
    """Intent to cancel a draft or received goods receipt.

    The ``action_payload`` carries ``grn_id``, ``grn_number``, and
    ``reason``.
    """

    intent_type: str = INTENT_TYPE_GOODS_RECEIPT_CANCEL
    description: str = "Cancel a goods receipt"


__all__ = [
    "GOODS_RECEIPT_INTENT_TYPES",
    "GoodsReceiptCancelIntent",
    "GoodsReceiptCompleteIntent",
    "GoodsReceiptCreateIntent",
    "GoodsReceiptReceiveIntent",
    "INTENT_TYPE_GOODS_RECEIPT_CANCEL",
    "INTENT_TYPE_GOODS_RECEIPT_COMPLETE",
    "INTENT_TYPE_GOODS_RECEIPT_CREATE",
    "INTENT_TYPE_GOODS_RECEIPT_RECEIVE",
    "INTENT_TYPE_PURCHASE_ORDER_CANCEL",
    "INTENT_TYPE_PURCHASE_ORDER_CLOSE",
    "INTENT_TYPE_PURCHASE_ORDER_CREATE",
    "INTENT_TYPE_PURCHASE_ORDER_ISSUE",
    "INTENT_TYPE_RFQ_AWARD",
    "INTENT_TYPE_RFQ_CLOSE",
    "INTENT_TYPE_RFQ_CREATE",
    "INTENT_TYPE_RFQ_ISSUE",
    "INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT",
    "INTENT_TYPE_RFQ_UPDATE",
    "PURCHASE_ORDER_INTENT_TYPES",
    "PurchaseOrderCancelIntent",
    "PurchaseOrderCloseIntent",
    "PurchaseOrderCreateIntent",
    "PurchaseOrderIssueIntent",
    "RFQAwardIntent",
    "RFQCloseIntent",
    "RFQCreateIntent",
    "RFQ_INTENT_TYPES",
    "RFQIssueIntent",
    "RFQUpdateIntent",
    "SupplierQuotationSubmitIntent",
]
