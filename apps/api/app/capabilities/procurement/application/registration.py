"""Procurement execution handler registration for MB Nexus.

Provides deterministic lists of the RFQ and purchase order execution
handlers and helpers that register them into an ExecutionRegistry using
the standard registry pattern, mirroring the policy rule registration.
"""

from __future__ import annotations

from app.capabilities.procurement.application.goods_receipt_handler import (
    GoodsReceiptCancelHandler,
    GoodsReceiptCompleteHandler,
    GoodsReceiptCreateHandler,
    GoodsReceiptReceiveHandler,
)
from app.capabilities.procurement.application.purchase_order_handler import (
    PurchaseOrderCancelHandler,
    PurchaseOrderCloseHandler,
    PurchaseOrderCreateHandler,
    PurchaseOrderIssueHandler,
)
from app.capabilities.procurement.application.rfq_handler import (
    RFQAwardHandler,
    RFQCloseHandler,
    RFQCreateHandler,
    RFQIssueHandler,
    RFQUpdateHandler,
    SupplierQuotationSubmitHandler,
)
from app.capabilities.procurement.application.vendor_invoice_handler import (
    VendorInvoiceApproveHandler,
    VendorInvoiceCancelHandler,
    VendorInvoiceCreateHandler,
    VendorInvoicePayHandler,
)
from app.capabilities.procurement.services.goods_receipt_service import (
    GoodsReceiptService,
)
from app.capabilities.procurement.services.purchase_order_service import (
    PurchaseOrderService,
)
from app.capabilities.procurement.services.rfq_service import RFQService
from app.capabilities.procurement.services.vendor_invoice_service import (
    VendorInvoiceService,
)
from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.execution.handler import ExecutionHandler
from app.core.execution.registry import ExecutionRegistry


def get_rfq_handlers(
    *,
    rfq_service: RFQService | None = None,
    publisher: DomainEventPublisher | None = None,
    audit_service: AuditService | None = None,
) -> list[ExecutionHandler]:
    """Return all RFQ execution handlers in deterministic order."""
    handlers: list[ExecutionHandler] = [
        RFQCreateHandler(
            rfq_service=rfq_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        RFQUpdateHandler(
            rfq_service=rfq_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        RFQIssueHandler(
            rfq_service=rfq_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        SupplierQuotationSubmitHandler(
            rfq_service=rfq_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        RFQCloseHandler(
            rfq_service=rfq_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        RFQAwardHandler(
            rfq_service=rfq_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
    ]
    return sorted(handlers, key=lambda h: h.priority)


def register_rfq_handlers(
    registry: ExecutionRegistry,
    *,
    rfq_service: RFQService | None = None,
    publisher: DomainEventPublisher | None = None,
    audit_service: AuditService | None = None,
) -> list[str]:
    """Register all RFQ execution handlers into the given registry.

    Args:
        registry: The ExecutionRegistry to register into.

    Returns:
        The registered intent types in priority order.
    """
    intent_types: list[str] = []
    for handler in get_rfq_handlers(
        rfq_service=rfq_service,
        publisher=publisher,
        audit_service=audit_service,
    ):
        registry.register(handler)
        intent_types.append(handler.intent_type)
    return intent_types


def get_po_handlers(
    *,
    po_service: PurchaseOrderService | None = None,
    publisher: DomainEventPublisher | None = None,
    audit_service: AuditService | None = None,
) -> list[ExecutionHandler]:
    """Return all purchase order execution handlers in deterministic order."""
    handlers: list[ExecutionHandler] = [
        PurchaseOrderCreateHandler(
            po_service=po_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        PurchaseOrderIssueHandler(
            po_service=po_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        PurchaseOrderCancelHandler(
            po_service=po_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        PurchaseOrderCloseHandler(
            po_service=po_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
    ]
    return sorted(handlers, key=lambda h: h.priority)


def register_po_handlers(
    registry: ExecutionRegistry,
    *,
    po_service: PurchaseOrderService | None = None,
    publisher: DomainEventPublisher | None = None,
    audit_service: AuditService | None = None,
) -> list[str]:
    """Register all purchase order execution handlers into the given registry.

    Args:
        registry: The ExecutionRegistry to register into.

    Returns:
        The registered intent types in priority order.
    """
    intent_types: list[str] = []
    for handler in get_po_handlers(
        po_service=po_service,
        publisher=publisher,
        audit_service=audit_service,
    ):
        registry.register(handler)
        intent_types.append(handler.intent_type)
    return intent_types


def get_grn_handlers(
    *,
    grn_service: GoodsReceiptService | None = None,
    publisher: DomainEventPublisher | None = None,
    audit_service: AuditService | None = None,
) -> list[ExecutionHandler]:
    """Return all goods receipt execution handlers in deterministic order."""
    handlers: list[ExecutionHandler] = [
        GoodsReceiptCreateHandler(
            grn_service=grn_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        GoodsReceiptReceiveHandler(
            grn_service=grn_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        GoodsReceiptCompleteHandler(
            grn_service=grn_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        GoodsReceiptCancelHandler(
            grn_service=grn_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
    ]
    return sorted(handlers, key=lambda h: h.priority)


def register_grn_handlers(
    registry: ExecutionRegistry,
    *,
    grn_service: GoodsReceiptService | None = None,
    publisher: DomainEventPublisher | None = None,
    audit_service: AuditService | None = None,
) -> list[str]:
    """Register all goods receipt execution handlers into the given registry.

    Args:
        registry: The ExecutionRegistry to register into.

    Returns:
        The registered intent types in priority order.
    """
    intent_types: list[str] = []
    for handler in get_grn_handlers(
        grn_service=grn_service,
        publisher=publisher,
        audit_service=audit_service,
    ):
        registry.register(handler)
        intent_types.append(handler.intent_type)
    return intent_types


def get_vendor_invoice_handlers(
    *,
    invoice_service: VendorInvoiceService | None = None,
    publisher: DomainEventPublisher | None = None,
    audit_service: AuditService | None = None,
) -> list[ExecutionHandler]:
    """Return all vendor invoice execution handlers in deterministic order."""
    handlers: list[ExecutionHandler] = [
        VendorInvoiceCreateHandler(
            invoice_service=invoice_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        VendorInvoiceApproveHandler(
            invoice_service=invoice_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        VendorInvoicePayHandler(
            invoice_service=invoice_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        VendorInvoiceCancelHandler(
            invoice_service=invoice_service,
            publisher=publisher,
            audit_service=audit_service,
        ),
    ]
    return sorted(handlers, key=lambda h: h.priority)


def register_vendor_invoice_handlers(
    registry: ExecutionRegistry,
    *,
    invoice_service: VendorInvoiceService | None = None,
    publisher: DomainEventPublisher | None = None,
    audit_service: AuditService | None = None,
) -> list[str]:
    """Register all vendor invoice execution handlers into the given registry.

    Args:
        registry: The ExecutionRegistry to register into.

    Returns:
        The registered intent types in priority order.
    """
    intent_types: list[str] = []
    for handler in get_vendor_invoice_handlers(
        invoice_service=invoice_service,
        publisher=publisher,
        audit_service=audit_service,
    ):
        registry.register(handler)
        intent_types.append(handler.intent_type)
    return intent_types
