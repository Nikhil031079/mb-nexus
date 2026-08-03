"""Tests for Vendor Invoice Platform Integration — Intents and Policy (Sprint 4.1 M6 Phase 2).

Covers:
- Vendor invoice intent definitions (VendorInvoiceCreateIntent,
  VendorInvoiceApproveIntent, VendorInvoicePayIntent, VendorInvoiceCancelIntent)
- Intent validation through the existing Intent Platform
- The five vendor invoice policy rules
- Policy registration via the PolicyRegistry pattern
"""

from __future__ import annotations

import json

import pytest

from app.capabilities.procurement.domain.entities import Supplier, SupplierStatus
from app.capabilities.procurement.domain.goods_receipt import (
    GoodsReceipt,
    GoodsReceiptStatus,
)
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.domain.vendor_invoice import (
    VendorInvoice,
    VendorInvoiceStatus,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_VENDOR_INVOICE_APPROVE,
    INTENT_TYPE_VENDOR_INVOICE_CANCEL,
    INTENT_TYPE_VENDOR_INVOICE_CREATE,
    INTENT_TYPE_VENDOR_INVOICE_PAY,
    VENDOR_INVOICE_INTENT_TYPES,
    VendorInvoiceApproveIntent,
    VendorInvoiceCancelIntent,
    VendorInvoiceCreateIntent,
    VendorInvoicePayIntent,
)
from app.capabilities.procurement.policy.valid_invoice_grn_rule import ValidInvoiceGrnRule
from app.capabilities.procurement.policy.valid_invoice_po_rule import (
    ValidInvoicePurchaseOrderRule,
)
from app.capabilities.procurement.policy.valid_invoice_supplier_rule import (
    ValidInvoiceSupplierRule,
)
from app.capabilities.procurement.policy.vendor_invoice_editable_rule import (
    VendorInvoiceEditableRule,
)
from app.capabilities.procurement.policy.vendor_invoice_items_rule import (
    VendorInvoiceItemsRule,
)
from app.capabilities.procurement.repositories.goods_receipt_repo import (
    GoodsReceiptRepository,
)
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.repositories.vendor_invoice_repo import (
    VendorInvoiceRepository,
)
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.models import Intent
from app.core.intent.processor import IntentProcessor
from app.core.intent.validation import ValidationResult
from app.core.intent.validators import get_default_validators
from app.core.policy.context import PolicyContext
from app.core.policy.exceptions import PolicyRuleConflictError
from app.core.policy.registry import PolicyRegistry
from app.core.policy.result import RuleStatus

TODAY = "2026-01-15"


def _inv_item(
    po_item_id: str = "po-item-1",
    product_id: str = "prod-1",
    quantity: float = 10.0,
    unit_price: float = 5.0,
    tax_rate: float = 10.0,
) -> dict:
    """A serialized vendor invoice line item payload."""
    return {
        "po_item_id": po_item_id,
        "product_id": product_id,
        "description": "Widget",
        "quantity": quantity,
        "unit_price": unit_price,
        "tax_rate": tax_rate,
        "remarks": "",
    }


def _active_supplier(repo: SupplierRepository, company: str = "Acme Corp") -> Supplier:
    sup = Supplier(company_name=company, status=SupplierStatus.ACTIVE)
    repo._repo._entities[sup.id] = sup  # type: ignore[attr-defined]
    return sup


def _issued_po(
    repo: PurchaseOrderRepository,
    supplier_id: str = "sup-1",
) -> PurchaseOrder:
    po = PurchaseOrder(
        po_number="PO-20260101-0001",
        supplier_id=supplier_id,
        status=PurchaseOrderStatus.ISSUED,
    )
    repo._repo._entities[po.id] = po  # type: ignore[attr-defined]
    return po


def _grn_in(
    repo: GoodsReceiptRepository,
    status: GoodsReceiptStatus = GoodsReceiptStatus.RECEIVED,
    po_id: str = "po-1",
) -> GoodsReceipt:
    grn = GoodsReceipt(
        grn_number="GRN-20260115-0001",
        po_id=po_id,
        supplier_id="sup-1",
        status=status,
    )
    repo._repo._entities[grn.id] = grn  # type: ignore[attr-defined]
    return grn


def _invoice_in(
    repo: VendorInvoiceRepository,
    status: VendorInvoiceStatus = VendorInvoiceStatus.DRAFT,
) -> VendorInvoice:
    invoice = VendorInvoice(
        invoice_number="INV-20260115-0001",
        po_id="po-1",
        supplier_id="sup-1",
        grn_id="grn-1",
        status=status,
    )
    repo._repo._entities[invoice.id] = invoice  # type: ignore[attr-defined]
    return invoice


# ---------------------------------------------------------------------------
# Intent builders
# ---------------------------------------------------------------------------


def _create_intent(**overrides: object) -> VendorInvoiceCreateIntent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "supplier_id": "sup-1",
        "grn_id": "grn-1",
        "invoice_date": TODAY,
        "due_date": "2026-02-15",
        "currency": "USD",
        "discounts": "0",
        "remarks": "",
        "items": json.dumps([_inv_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return VendorInvoiceCreateIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _approve_intent(**overrides: object) -> VendorInvoiceApproveIntent:
    payload: dict[str, str] = {
        "invoice_id": "inv-1",
        "invoice_number": "INV-20260115-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return VendorInvoiceApproveIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _pay_intent(**overrides: object) -> VendorInvoicePayIntent:
    payload: dict[str, str] = {
        "invoice_id": "inv-1",
        "invoice_number": "INV-20260115-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return VendorInvoicePayIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _cancel_intent(**overrides: object) -> VendorInvoiceCancelIntent:
    payload: dict[str, str] = {
        "invoice_id": "inv-1",
        "invoice_number": "INV-20260115-0001",
        "reason": "duplicate invoice",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return VendorInvoiceCancelIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


# ===========================================================================
# 1. Vendor invoice intent definitions
# ===========================================================================


class TestVendorInvoiceIntentTypes:
    def test_type_constants(self) -> None:
        assert INTENT_TYPE_VENDOR_INVOICE_CREATE == "procurement.vendor_invoice.create"
        assert INTENT_TYPE_VENDOR_INVOICE_APPROVE == "procurement.vendor_invoice.approve"
        assert INTENT_TYPE_VENDOR_INVOICE_PAY == "procurement.vendor_invoice.pay"
        assert INTENT_TYPE_VENDOR_INVOICE_CANCEL == "procurement.vendor_invoice.cancel"

    def test_vendor_invoice_intent_types_tuple(self) -> None:
        assert set(VENDOR_INVOICE_INTENT_TYPES) == {
            INTENT_TYPE_VENDOR_INVOICE_CREATE,
            INTENT_TYPE_VENDOR_INVOICE_APPROVE,
            INTENT_TYPE_VENDOR_INVOICE_PAY,
            INTENT_TYPE_VENDOR_INVOICE_CANCEL,
        }


class TestVendorInvoiceCreateIntent:
    def test_intent_type(self) -> None:
        assert VendorInvoiceCreateIntent().intent_type == "procurement.vendor_invoice.create"

    def test_defaults(self) -> None:
        intent = VendorInvoiceCreateIntent()
        assert intent.status == IntentStatus.DRAFT
        assert intent.source == IntentSource.USER
        assert intent.priority == IntentPriority.NORMAL
        assert intent.description == "Create a new vendor invoice"
        assert intent.intent_id

    def test_is_platform_intent(self) -> None:
        assert isinstance(VendorInvoiceCreateIntent(), Intent)

    def test_payload(self) -> None:
        intent = _create_intent()
        assert intent.action_payload["po_id"] == "po-1"
        assert intent.action_payload["supplier_id"] == "sup-1"
        assert intent.action_payload["grn_id"] == "grn-1"
        assert intent.action_payload["items"]

    def test_frozen(self) -> None:
        intent = VendorInvoiceCreateIntent()
        with pytest.raises(AttributeError):
            intent.intent_type = "other"  # type: ignore[misc]

    def test_equality_by_id(self) -> None:
        a = VendorInvoiceCreateIntent(intent_id="i-1")
        b = VendorInvoiceCreateIntent(intent_id="i-1", description="different")
        assert a == b
        assert hash(a) == hash(b)

    def test_to_dict(self) -> None:
        d = _create_intent().to_dict()
        assert d["intent_type"] == "procurement.vendor_invoice.create"
        assert d["status"] == "draft"
        assert d["action_payload"]["items"]


class TestVendorInvoiceApproveIntent:
    def test_intent_type(self) -> None:
        assert VendorInvoiceApproveIntent().intent_type == "procurement.vendor_invoice.approve"

    def test_payload(self) -> None:
        intent = _approve_intent()
        assert intent.action_payload["invoice_id"] == "inv-1"

    def test_is_platform_intent(self) -> None:
        assert isinstance(VendorInvoiceApproveIntent(), Intent)

    def test_frozen(self) -> None:
        intent = VendorInvoiceApproveIntent()
        with pytest.raises(AttributeError):
            intent.intent_type = "other"  # type: ignore[misc]


class TestVendorInvoicePayIntent:
    def test_intent_type(self) -> None:
        assert VendorInvoicePayIntent().intent_type == "procurement.vendor_invoice.pay"

    def test_payload(self) -> None:
        intent = _pay_intent()
        assert intent.action_payload["invoice_id"] == "inv-1"

    def test_is_platform_intent(self) -> None:
        assert isinstance(VendorInvoicePayIntent(), Intent)


class TestVendorInvoiceCancelIntent:
    def test_intent_type(self) -> None:
        assert VendorInvoiceCancelIntent().intent_type == "procurement.vendor_invoice.cancel"

    def test_payload(self) -> None:
        intent = _cancel_intent()
        assert intent.action_payload["invoice_id"] == "inv-1"
        assert intent.action_payload["reason"] == "duplicate invoice"

    def test_is_platform_intent(self) -> None:
        assert isinstance(VendorInvoiceCancelIntent(), Intent)


# ===========================================================================
# 2. Intent validation
# ===========================================================================


class TestVendorInvoiceIntentValidation:
    @pytest.fixture
    def processor(self) -> IntentProcessor:
        return IntentProcessor(validators=get_default_validators())

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "intent",
        [
            _create_intent(),
            _approve_intent(),
            _pay_intent(),
            _cancel_intent(),
        ],
    )
    async def test_valid_vendor_invoice_intents(
        self, processor: IntentProcessor, intent: Intent
    ) -> None:
        result = await processor.process(intent)
        assert isinstance(result, ValidationResult)
        assert result.is_valid
        assert result.error_count == 0

    @pytest.mark.asyncio
    async def test_missing_intent_type_fails(self, processor: IntentProcessor) -> None:
        intent = Intent(intent_type="", description="", created_by="")
        result = await processor.process(intent)
        assert not result.is_valid
        assert result.has_errors

    @pytest.mark.asyncio
    async def test_invalid_lifecycle_state_fails(self, processor: IntentProcessor) -> None:
        intent = VendorInvoiceCreateIntent(status=IntentStatus.APPROVED)
        result = await processor.process(intent)
        assert not result.is_valid
        assert result.has_errors

    @pytest.mark.asyncio
    async def test_metadata_too_many_keys_fails(self, processor: IntentProcessor) -> None:
        intent = VendorInvoiceCreateIntent(metadata={f"k{i}": "v" for i in range(51)})
        result = await processor.process(intent)
        assert not result.is_valid


# ===========================================================================
# 3. Policy rules
# ===========================================================================


class TestValidInvoicePurchaseOrderRule:
    def test_name_and_priority(self) -> None:
        rule = ValidInvoicePurchaseOrderRule()
        assert rule.name == "valid_invoice_po"
        assert rule.priority == 73

    def test_no_intent_warns(self) -> None:
        result = ValidInvoicePurchaseOrderRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_vendor_invoice_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ValidInvoicePurchaseOrderRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_po_id_fails(self) -> None:
        intent = _create_intent(po_id="")
        result = ValidInvoicePurchaseOrderRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "po_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _create_intent()
        result = ValidInvoicePurchaseOrderRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "po_repo" in result.message

    def test_po_not_found_fails(self) -> None:
        repo = PurchaseOrderRepository()
        intent = _create_intent(po_id="missing")
        result = ValidInvoicePurchaseOrderRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_draft_po_fails(self) -> None:
        repo = PurchaseOrderRepository()
        po = PurchaseOrder(
            po_number="PO-20260101-0001",
            supplier_id="sup-1",
            status=PurchaseOrderStatus.DRAFT,
        )
        repo._repo._entities[po.id] = po  # type: ignore[attr-defined]
        intent = _create_intent(po_id=po.id)
        result = ValidInvoicePurchaseOrderRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be invoiced" in result.message

    def test_issued_po_passes(self) -> None:
        repo = PurchaseOrderRepository()
        po = _issued_po(repo)
        intent = _create_intent(po_id=po.id)
        result = ValidInvoicePurchaseOrderRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_acknowledged_po_passes(self) -> None:
        repo = PurchaseOrderRepository()
        po = PurchaseOrder(
            po_number="PO-20260101-0001",
            supplier_id="sup-1",
            status=PurchaseOrderStatus.ACKNOWLEDGED,
        )
        repo._repo._entities[po.id] = po  # type: ignore[attr-defined]
        intent = _create_intent(po_id=po.id)
        result = ValidInvoicePurchaseOrderRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestValidInvoiceSupplierRule:
    def test_name_and_priority(self) -> None:
        rule = ValidInvoiceSupplierRule()
        assert rule.name == "valid_invoice_supplier"
        assert rule.priority == 74

    def test_no_intent_warns(self) -> None:
        result = ValidInvoiceSupplierRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_vendor_invoice_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ValidInvoiceSupplierRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_supplier_id_fails(self) -> None:
        intent = _create_intent(supplier_id="")
        result = ValidInvoiceSupplierRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "supplier_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _create_intent()
        result = ValidInvoiceSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "supplier_repo" in result.message

    def test_supplier_not_found_fails(self) -> None:
        repo = SupplierRepository()
        intent = _create_intent(supplier_id="missing")
        result = ValidInvoiceSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_inactive_supplier_fails(self) -> None:
        repo = SupplierRepository()
        sup = Supplier(company_name="Inactive Co", status=SupplierStatus.INACTIVE)
        repo._repo._entities[sup.id] = sup  # type: ignore[attr-defined]
        intent = _create_intent(supplier_id=sup.id)
        result = ValidInvoiceSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "not active" in result.message

    def test_active_supplier_passes(self) -> None:
        repo = SupplierRepository()
        sup = _active_supplier(repo)
        intent = _create_intent(supplier_id=sup.id)
        result = ValidInvoiceSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestValidInvoiceGrnRule:
    def test_name_and_priority(self) -> None:
        rule = ValidInvoiceGrnRule()
        assert rule.name == "valid_invoice_grn"
        assert rule.priority == 75

    def test_no_intent_warns(self) -> None:
        result = ValidInvoiceGrnRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_vendor_invoice_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ValidInvoiceGrnRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_grn_id_fails(self) -> None:
        intent = _create_intent(grn_id="")
        result = ValidInvoiceGrnRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "grn_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _create_intent()
        result = ValidInvoiceGrnRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "grn_repo" in result.message

    def test_grn_not_found_fails(self) -> None:
        repo = GoodsReceiptRepository()
        intent = _create_intent(grn_id="missing")
        result = ValidInvoiceGrnRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_draft_grn_fails(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.DRAFT)
        intent = _create_intent(grn_id=grn.id)
        result = ValidInvoiceGrnRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "received or completed" in result.message

    def test_received_grn_passes(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.RECEIVED)
        intent = _create_intent(grn_id=grn.id)
        result = ValidInvoiceGrnRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_completed_grn_passes(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.COMPLETED)
        intent = _create_intent(grn_id=grn.id)
        result = ValidInvoiceGrnRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_grn_on_other_po_fails(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.RECEIVED, po_id="po-other")
        intent = _create_intent(grn_id=grn.id, po_id="po-1")
        result = ValidInvoiceGrnRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not reference" in result.message


class TestVendorInvoiceEditableRule:
    def test_name_and_priority(self) -> None:
        rule = VendorInvoiceEditableRule()
        assert rule.name == "vendor_invoice_editable"
        assert rule.priority == 76

    def test_no_intent_warns(self) -> None:
        result = VendorInvoiceEditableRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_vendor_invoice_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = VendorInvoiceEditableRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_invoice_id_fails(self) -> None:
        intent = _approve_intent(invoice_id="")
        result = VendorInvoiceEditableRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "invoice_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _approve_intent()
        result = VendorInvoiceEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "invoice_repo" in result.message

    def test_invoice_not_found_fails(self) -> None:
        repo = VendorInvoiceRepository()
        intent = _approve_intent(invoice_id="missing")
        result = VendorInvoiceEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"invoice_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_approve_draft_passes(self) -> None:
        repo = VendorInvoiceRepository()
        invoice = _invoice_in(repo, VendorInvoiceStatus.DRAFT)
        intent = _approve_intent(invoice_id=invoice.id)
        result = VendorInvoiceEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"invoice_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_approve_approved_fails(self) -> None:
        repo = VendorInvoiceRepository()
        invoice = _invoice_in(repo, VendorInvoiceStatus.APPROVED)
        intent = _approve_intent(invoice_id=invoice.id)
        result = VendorInvoiceEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"invoice_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be modified" in result.message

    def test_pay_approved_passes(self) -> None:
        repo = VendorInvoiceRepository()
        invoice = _invoice_in(repo, VendorInvoiceStatus.APPROVED)
        intent = _pay_intent(invoice_id=invoice.id)
        result = VendorInvoiceEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"invoice_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_pay_draft_fails(self) -> None:
        repo = VendorInvoiceRepository()
        invoice = _invoice_in(repo, VendorInvoiceStatus.DRAFT)
        intent = _pay_intent(invoice_id=invoice.id)
        result = VendorInvoiceEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"invoice_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be modified" in result.message

    def test_cancel_draft_passes(self) -> None:
        repo = VendorInvoiceRepository()
        invoice = _invoice_in(repo, VendorInvoiceStatus.DRAFT)
        intent = _cancel_intent(invoice_id=invoice.id)
        result = VendorInvoiceEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"invoice_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_cancel_approved_passes(self) -> None:
        repo = VendorInvoiceRepository()
        invoice = _invoice_in(repo, VendorInvoiceStatus.APPROVED)
        intent = _cancel_intent(invoice_id=invoice.id)
        result = VendorInvoiceEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"invoice_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_cancel_paid_fails(self) -> None:
        repo = VendorInvoiceRepository()
        invoice = _invoice_in(repo, VendorInvoiceStatus.PAID)
        intent = _cancel_intent(invoice_id=invoice.id)
        result = VendorInvoiceEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"invoice_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be modified" in result.message


class TestVendorInvoiceItemsRule:
    def test_name_and_priority(self) -> None:
        rule = VendorInvoiceItemsRule()
        assert rule.name == "vendor_invoice_items"
        assert rule.priority == 77

    def test_no_intent_warns(self) -> None:
        result = VendorInvoiceItemsRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_vendor_invoice_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = VendorInvoiceItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_items_fails(self) -> None:
        intent = _create_intent(items="")
        result = VendorInvoiceItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "items" in result.message

    def test_missing_po_item_id_fails(self) -> None:
        item = _inv_item(po_item_id="")
        intent = _create_intent(items=json.dumps([item]))
        result = VendorInvoiceItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "po_item_id" in result.message

    def test_missing_product_id_fails(self) -> None:
        item = _inv_item(product_id="")
        intent = _create_intent(items=json.dumps([item]))
        result = VendorInvoiceItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "product_id" in result.message

    def test_non_positive_quantity_fails(self) -> None:
        item = _inv_item(quantity=0)
        intent = _create_intent(items=json.dumps([item]))
        result = VendorInvoiceItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "quantity" in result.message

    def test_negative_unit_price_fails(self) -> None:
        item = _inv_item(unit_price=-1.0)
        intent = _create_intent(items=json.dumps([item]))
        result = VendorInvoiceItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "unit_price" in result.message

    def test_negative_tax_rate_fails(self) -> None:
        item = _inv_item(tax_rate=-1.0)
        intent = _create_intent(items=json.dumps([item]))
        result = VendorInvoiceItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "tax_rate" in result.message

    def test_valid_items_pass(self) -> None:
        intent = _create_intent()
        result = VendorInvoiceItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.PASS


# ===========================================================================
# 4. Policy registration
# ===========================================================================


class TestVendorInvoicePolicyRegistration:
    def test_get_vendor_invoice_rules_returns_five_sorted(self) -> None:
        from app.capabilities.procurement.policy.registration import (
            get_vendor_invoice_rules,
        )

        rules = get_vendor_invoice_rules()
        assert len(rules) == 5
        assert [r.name for r in rules] == [
            "valid_invoice_po",
            "valid_invoice_supplier",
            "valid_invoice_grn",
            "vendor_invoice_editable",
            "vendor_invoice_items",
        ]
        assert [r.priority for r in rules] == sorted(r.priority for r in rules)

    def test_register_vendor_invoice_rules(self) -> None:
        from app.capabilities.procurement.policy.registration import (
            register_vendor_invoice_rules,
        )

        registry = PolicyRegistry()
        names = register_vendor_invoice_rules(registry)
        assert len(names) == 5
        assert registry.count() == 10  # 5 platform builtins + 5 vendor invoice rules
        assert set(names) == {
            "valid_invoice_po",
            "valid_invoice_supplier",
            "valid_invoice_grn",
            "vendor_invoice_editable",
            "vendor_invoice_items",
        }
        for name in names:
            assert registry.has(name)

    def test_registered_rules_resolve_in_priority_order(self) -> None:
        from app.capabilities.procurement.policy.registration import (
            register_vendor_invoice_rules,
        )

        registry = PolicyRegistry()
        register_vendor_invoice_rules(registry)
        resolved_names = [r.name for r in registry.resolve()]
        invoice_names = [
            n
            for n in resolved_names
            if n
            in {
                "valid_invoice_po",
                "valid_invoice_supplier",
                "valid_invoice_grn",
                "vendor_invoice_editable",
                "vendor_invoice_items",
            }
        ]
        assert invoice_names == [
            "valid_invoice_po",
            "valid_invoice_supplier",
            "valid_invoice_grn",
            "vendor_invoice_editable",
            "vendor_invoice_items",
        ]

    def test_duplicate_registration_raises(self) -> None:
        from app.capabilities.procurement.policy.registration import (
            get_vendor_invoice_rules,
        )

        registry = PolicyRegistry()
        for rule in get_vendor_invoice_rules():
            registry.register(rule)
        with pytest.raises(PolicyRuleConflictError):
            registry.register(ValidInvoicePurchaseOrderRule())

    def test_all_rules_exported_from_package(self) -> None:
        from app.capabilities.procurement import policy as policy_pkg

        for cls in (
            ValidInvoicePurchaseOrderRule,
            ValidInvoiceSupplierRule,
            ValidInvoiceGrnRule,
            VendorInvoiceEditableRule,
            VendorInvoiceItemsRule,
        ):
            assert getattr(policy_pkg, cls.__name__) is cls


# ===========================================================================
# 5. Pipeline integration (registered rules via PolicyEngine)
# ===========================================================================


@pytest.mark.asyncio
class TestVendorInvoicePolicyEngineIntegration:
    @pytest.fixture
    def registry(self) -> PolicyRegistry:
        from app.capabilities.procurement.policy.registration import (
            register_vendor_invoice_rules,
        )

        registry = PolicyRegistry()
        register_vendor_invoice_rules(registry)
        return registry

    async def test_vendor_invoice_create_allows_with_issued_po(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        supplier_repo = SupplierRepository()
        supplier = _active_supplier(supplier_repo)
        po_repo = PurchaseOrderRepository()
        po = _issued_po(po_repo, supplier.id)
        grn_repo = GoodsReceiptRepository()
        grn = _grn_in(grn_repo, GoodsReceiptStatus.RECEIVED, po_id=po.id)

        intent = _create_intent(po_id=po.id, supplier_id=supplier.id, grn_id=grn.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "po_repo": po_repo,
                "supplier_repo": supplier_repo,
                "grn_repo": grn_repo,
            },
        )
        assert decision.is_allowed

    async def test_vendor_invoice_create_denied_with_draft_po(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        supplier_repo = SupplierRepository()
        supplier = _active_supplier(supplier_repo)
        po_repo = PurchaseOrderRepository()
        po = PurchaseOrder(
            po_number="PO-20260101-0001",
            supplier_id=supplier.id,
            status=PurchaseOrderStatus.DRAFT,
        )
        po_repo._repo._entities[po.id] = po  # type: ignore[attr-defined]

        intent = _create_intent(po_id=po.id, supplier_id=supplier.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "po_repo": po_repo,
                "supplier_repo": supplier_repo,
            },
        )
        assert decision.is_denied
        assert "valid_invoice_po" in decision.explanation

    async def test_vendor_invoice_create_denied_with_inactive_supplier(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        supplier_repo = SupplierRepository()
        supplier = Supplier(company_name="Inactive Co", status=SupplierStatus.INACTIVE)
        supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
        po_repo = PurchaseOrderRepository()
        po = _issued_po(po_repo, supplier.id)

        intent = _create_intent(po_id=po.id, supplier_id=supplier.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "po_repo": po_repo,
                "supplier_repo": supplier_repo,
            },
        )
        assert decision.is_denied
        assert "valid_invoice_supplier" in decision.explanation

    async def test_vendor_invoice_create_denied_with_draft_grn(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        supplier_repo = SupplierRepository()
        supplier = _active_supplier(supplier_repo)
        po_repo = PurchaseOrderRepository()
        po = _issued_po(po_repo, supplier.id)
        grn_repo = GoodsReceiptRepository()
        grn = _grn_in(grn_repo, GoodsReceiptStatus.DRAFT, po_id=po.id)

        intent = _create_intent(po_id=po.id, supplier_id=supplier.id, grn_id=grn.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "po_repo": po_repo,
                "supplier_repo": supplier_repo,
                "grn_repo": grn_repo,
            },
        )
        assert decision.is_denied
        assert "valid_invoice_grn" in decision.explanation

    async def test_vendor_invoice_create_denied_without_items(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        supplier_repo = SupplierRepository()
        supplier = _active_supplier(supplier_repo)
        po_repo = PurchaseOrderRepository()
        po = _issued_po(po_repo, supplier.id)

        intent = _create_intent(po_id=po.id, supplier_id=supplier.id, items="")
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "po_repo": po_repo,
                "supplier_repo": supplier_repo,
            },
        )
        assert decision.is_denied
        assert "vendor_invoice_items" in decision.explanation

    async def test_vendor_invoice_approve_allows_draft_invoice(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        invoice_repo = VendorInvoiceRepository()
        invoice = _invoice_in(invoice_repo, VendorInvoiceStatus.DRAFT)

        intent = _approve_intent(invoice_id=invoice.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"invoice_repo": invoice_repo},
        )
        assert decision.is_allowed

    async def test_vendor_invoice_approve_denied_with_approved_invoice(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        invoice_repo = VendorInvoiceRepository()
        invoice = _invoice_in(invoice_repo, VendorInvoiceStatus.APPROVED)

        intent = _approve_intent(invoice_id=invoice.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"invoice_repo": invoice_repo},
        )
        assert decision.is_denied
        assert "vendor_invoice_editable" in decision.explanation

    async def test_vendor_invoice_pay_allows_approved_invoice(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        invoice_repo = VendorInvoiceRepository()
        invoice = _invoice_in(invoice_repo, VendorInvoiceStatus.APPROVED)

        intent = _pay_intent(invoice_id=invoice.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"invoice_repo": invoice_repo},
        )
        assert decision.is_allowed

    async def test_vendor_invoice_pay_denied_with_draft_invoice(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        invoice_repo = VendorInvoiceRepository()
        invoice = _invoice_in(invoice_repo, VendorInvoiceStatus.DRAFT)

        intent = _pay_intent(invoice_id=invoice.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"invoice_repo": invoice_repo},
        )
        assert decision.is_denied
        assert "vendor_invoice_editable" in decision.explanation

    async def test_vendor_invoice_cancel_allows_draft_invoice(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        invoice_repo = VendorInvoiceRepository()
        invoice = _invoice_in(invoice_repo, VendorInvoiceStatus.DRAFT)

        intent = _cancel_intent(invoice_id=invoice.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"invoice_repo": invoice_repo},
        )
        assert decision.is_allowed

    async def test_vendor_invoice_cancel_denied_with_paid_invoice(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        invoice_repo = VendorInvoiceRepository()
        invoice = _invoice_in(invoice_repo, VendorInvoiceStatus.PAID)

        intent = _cancel_intent(invoice_id=invoice.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"invoice_repo": invoice_repo},
        )
        assert decision.is_denied
        assert "vendor_invoice_editable" in decision.explanation
