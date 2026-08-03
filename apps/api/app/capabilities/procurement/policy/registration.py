"""Procurement policy rule registration for MB Nexus.

Provides a deterministic list of the RFQ and purchase order policy rules
and helpers that register them into a PolicyRegistry using the standard
registry pattern.
"""

from __future__ import annotations

from app.capabilities.procurement.policy.active_supplier_rule import ActiveSupplierRule
from app.capabilities.procurement.policy.approved_purchase_requisition_rule import (
    ApprovedPurchaseRequisitionRule,
)
from app.capabilities.procurement.policy.approved_quotation_rule import (
    ApprovedQuotationRule,
)
from app.capabilities.procurement.policy.goods_receipt_editable_rule import (
    GoodsReceiptEditableRule,
)
from app.capabilities.procurement.policy.goods_receipt_items_rule import (
    GoodsReceiptItemsRule,
)
from app.capabilities.procurement.policy.purchase_order_closable_rule import (
    PurchaseOrderClosableRule,
)
from app.capabilities.procurement.policy.purchase_order_editable_rule import (
    PurchaseOrderEditableRule,
)
from app.capabilities.procurement.policy.rfq_has_items_rule import RFQHasItemsRule
from app.capabilities.procurement.policy.unique_supplier_quotation_rule import (
    UniqueSupplierQuotationRule,
)
from app.capabilities.procurement.policy.valid_closing_date_rule import ValidClosingDateRule
from app.capabilities.procurement.policy.valid_invoice_grn_rule import (
    ValidInvoiceGrnRule,
)
from app.capabilities.procurement.policy.valid_invoice_po_rule import (
    ValidInvoicePurchaseOrderRule,
)
from app.capabilities.procurement.policy.valid_invoice_supplier_rule import (
    ValidInvoiceSupplierRule,
)
from app.capabilities.procurement.policy.valid_receipt_po_rule import (
    ValidReceiptPurchaseOrderRule,
)
from app.capabilities.procurement.policy.valid_receipt_supplier_rule import (
    ValidReceiptSupplierRule,
)
from app.capabilities.procurement.policy.valid_supplier_rule import ValidSupplierRule
from app.capabilities.procurement.policy.vendor_invoice_editable_rule import (
    VendorInvoiceEditableRule,
)
from app.capabilities.procurement.policy.vendor_invoice_items_rule import (
    VendorInvoiceItemsRule,
)
from app.core.policy.registry import PolicyRegistry
from app.core.policy.rules import PolicyRule


def get_rfq_rules() -> list[PolicyRule]:
    """Return all RFQ policy rules in deterministic priority order."""
    rules: list[PolicyRule] = [
        ApprovedPurchaseRequisitionRule(),
        ActiveSupplierRule(),
        RFQHasItemsRule(),
        ValidClosingDateRule(),
        UniqueSupplierQuotationRule(),
    ]
    return sorted(rules, key=lambda r: r.priority)


def register_rfq_rules(registry: PolicyRegistry) -> list[str]:
    """Register all RFQ policy rules into the given registry.

    Args:
        registry: The PolicyRegistry to register into.

    Returns:
        The registered rule names in priority order.
    """
    names: list[str] = []
    for rule in get_rfq_rules():
        registry.register(rule)
        names.append(rule.name)
    return names


def get_po_rules() -> list[PolicyRule]:
    """Return all purchase order policy rules in deterministic priority order."""
    rules: list[PolicyRule] = [
        ValidSupplierRule(),
        ApprovedQuotationRule(),
        PurchaseOrderEditableRule(),
        PurchaseOrderClosableRule(),
    ]
    return sorted(rules, key=lambda r: r.priority)


def register_po_rules(registry: PolicyRegistry) -> list[str]:
    """Register all purchase order policy rules into the given registry.

    Args:
        registry: The PolicyRegistry to register into.

    Returns:
        The registered rule names in priority order.
    """
    names: list[str] = []
    for rule in get_po_rules():
        registry.register(rule)
        names.append(rule.name)
    return names


def get_grn_rules() -> list[PolicyRule]:
    """Return all goods receipt policy rules in deterministic priority order."""
    rules: list[PolicyRule] = [
        ValidReceiptPurchaseOrderRule(),
        ValidReceiptSupplierRule(),
        GoodsReceiptEditableRule(),
        GoodsReceiptItemsRule(),
    ]
    return sorted(rules, key=lambda r: r.priority)


def register_grn_rules(registry: PolicyRegistry) -> list[str]:
    """Register all goods receipt policy rules into the given registry.

    Args:
        registry: The PolicyRegistry to register into.

    Returns:
        The registered rule names in priority order.
    """
    names: list[str] = []
    for rule in get_grn_rules():
        registry.register(rule)
        names.append(rule.name)
    return names


def get_vendor_invoice_rules() -> list[PolicyRule]:
    """Return all vendor invoice policy rules in deterministic priority order."""
    rules: list[PolicyRule] = [
        ValidInvoicePurchaseOrderRule(),
        ValidInvoiceSupplierRule(),
        ValidInvoiceGrnRule(),
        VendorInvoiceEditableRule(),
        VendorInvoiceItemsRule(),
    ]
    return sorted(rules, key=lambda r: r.priority)


def register_vendor_invoice_rules(registry: PolicyRegistry) -> list[str]:
    """Register all vendor invoice policy rules into the given registry.

    Args:
        registry: The PolicyRegistry to register into.

    Returns:
        The registered rule names in priority order.
    """
    names: list[str] = []
    for rule in get_vendor_invoice_rules():
        registry.register(rule)
        names.append(rule.name)
    return names
