"""Tests for Goods Receipt Platform Integration — Intents and Policy (Sprint 4.1 M5 Phase 2).

Covers:
- Goods receipt intent definitions (GoodsReceiptCreateIntent,
  GoodsReceiptReceiveIntent, GoodsReceiptCompleteIntent, GoodsReceiptCancelIntent)
- Intent validation through the existing Intent Platform
- The four goods receipt policy rules
- Policy registration via the PolicyRegistry pattern
"""

from __future__ import annotations

import json

import pytest

from app.capabilities.procurement.domain.entities import Supplier, SupplierStatus, Warehouse
from app.capabilities.procurement.domain.goods_receipt import (
    GoodsReceipt,
    GoodsReceiptStatus,
)
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.intents import (
    GOODS_RECEIPT_INTENT_TYPES,
    INTENT_TYPE_GOODS_RECEIPT_CANCEL,
    INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
    INTENT_TYPE_GOODS_RECEIPT_CREATE,
    INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
    GoodsReceiptCancelIntent,
    GoodsReceiptCompleteIntent,
    GoodsReceiptCreateIntent,
    GoodsReceiptReceiveIntent,
)
from app.capabilities.procurement.policy.goods_receipt_editable_rule import (
    GoodsReceiptEditableRule,
)
from app.capabilities.procurement.policy.goods_receipt_items_rule import (
    GoodsReceiptItemsRule,
)
from app.capabilities.procurement.policy.valid_receipt_po_rule import (
    ValidReceiptPurchaseOrderRule,
)
from app.capabilities.procurement.policy.valid_receipt_supplier_rule import (
    ValidReceiptSupplierRule,
)
from app.capabilities.procurement.repositories.goods_receipt_repo import (
    GoodsReceiptRepository,
)
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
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


def _grn_item(
    po_item_id: str = "po-item-1",
    product_id: str = "prod-1",
    received: float = 10.0,
) -> dict:
    """A serialized goods receipt line item payload."""
    return {
        "po_item_id": po_item_id,
        "product_id": product_id,
        "description": "Widget",
        "quantity_ordered": 10.0,
        "quantity_received": received,
        "quantity_accepted": received,
        "quantity_rejected": 0.0,
        "unit": "ea",
    }


def _active_supplier(repo: SupplierRepository, company: str = "Acme Corp") -> Supplier:
    sup = Supplier(company_name=company, status=SupplierStatus.ACTIVE)
    repo._repo._entities[sup.id] = sup  # type: ignore[attr-defined]
    return sup


def _active_warehouse(repo: SupplierRepository) -> Warehouse:
    return _warehouse_in_repo(repo)


def _warehouse_in_repo(repo: object, name: str = "Main Warehouse") -> Warehouse:
    wh = Warehouse(name=name, code="MAIN", id="wh-1")
    repo._repo._entities[wh.id] = wh  # type: ignore[attr-defined]
    return wh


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
    status: GoodsReceiptStatus = GoodsReceiptStatus.DRAFT,
) -> GoodsReceipt:
    grn = GoodsReceipt(
        grn_number="GRN-20260115-0001",
        po_id="po-1",
        status=status,
    )
    repo._repo._entities[grn.id] = grn  # type: ignore[attr-defined]
    return grn


# ---------------------------------------------------------------------------
# Intent builders
# ---------------------------------------------------------------------------


def _create_intent(**overrides: object) -> GoodsReceiptCreateIntent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "supplier_id": "sup-1",
        "warehouse_id": "wh-1",
        "received_date": TODAY,
        "remarks": "",
        "items": json.dumps([_grn_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return GoodsReceiptCreateIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _receive_intent(**overrides: object) -> GoodsReceiptReceiveIntent:
    payload: dict[str, str] = {
        "grn_id": "grn-1",
        "grn_number": "GRN-20260115-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return GoodsReceiptReceiveIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _complete_intent(**overrides: object) -> GoodsReceiptCompleteIntent:
    payload: dict[str, str] = {
        "grn_id": "grn-1",
        "grn_number": "GRN-20260115-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return GoodsReceiptCompleteIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _cancel_intent(**overrides: object) -> GoodsReceiptCancelIntent:
    payload: dict[str, str] = {
        "grn_id": "grn-1",
        "grn_number": "GRN-20260115-0001",
        "reason": "wrong goods received",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return GoodsReceiptCancelIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


# ===========================================================================
# 1. Goods receipt intent definitions
# ===========================================================================


class TestGoodsReceiptIntentTypes:
    def test_type_constants(self) -> None:
        assert INTENT_TYPE_GOODS_RECEIPT_CREATE == "procurement.goods_receipt.create"
        assert INTENT_TYPE_GOODS_RECEIPT_RECEIVE == "procurement.goods_receipt.receive"
        assert INTENT_TYPE_GOODS_RECEIPT_COMPLETE == "procurement.goods_receipt.complete"
        assert INTENT_TYPE_GOODS_RECEIPT_CANCEL == "procurement.goods_receipt.cancel"

    def test_goods_receipt_intent_types_tuple(self) -> None:
        assert set(GOODS_RECEIPT_INTENT_TYPES) == {
            INTENT_TYPE_GOODS_RECEIPT_CREATE,
            INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
            INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
            INTENT_TYPE_GOODS_RECEIPT_CANCEL,
        }


class TestGoodsReceiptCreateIntent:
    def test_intent_type(self) -> None:
        assert GoodsReceiptCreateIntent().intent_type == "procurement.goods_receipt.create"

    def test_defaults(self) -> None:
        intent = GoodsReceiptCreateIntent()
        assert intent.status == IntentStatus.DRAFT
        assert intent.source == IntentSource.USER
        assert intent.priority == IntentPriority.NORMAL
        assert intent.description == "Create a new goods receipt"
        assert intent.intent_id

    def test_is_platform_intent(self) -> None:
        assert isinstance(GoodsReceiptCreateIntent(), Intent)

    def test_payload(self) -> None:
        intent = _create_intent()
        assert intent.action_payload["po_id"] == "po-1"
        assert intent.action_payload["supplier_id"] == "sup-1"
        assert intent.action_payload["warehouse_id"] == "wh-1"
        assert intent.action_payload["items"]

    def test_frozen(self) -> None:
        intent = GoodsReceiptCreateIntent()
        with pytest.raises(AttributeError):
            intent.intent_type = "other"  # type: ignore[misc]

    def test_equality_by_id(self) -> None:
        a = GoodsReceiptCreateIntent(intent_id="i-1")
        b = GoodsReceiptCreateIntent(intent_id="i-1", description="different")
        assert a == b
        assert hash(a) == hash(b)

    def test_to_dict(self) -> None:
        d = _create_intent().to_dict()
        assert d["intent_type"] == "procurement.goods_receipt.create"
        assert d["status"] == "draft"
        assert d["action_payload"]["items"]


class TestGoodsReceiptReceiveIntent:
    def test_intent_type(self) -> None:
        assert GoodsReceiptReceiveIntent().intent_type == "procurement.goods_receipt.receive"

    def test_payload(self) -> None:
        intent = _receive_intent()
        assert intent.action_payload["grn_id"] == "grn-1"

    def test_is_platform_intent(self) -> None:
        assert isinstance(GoodsReceiptReceiveIntent(), Intent)

    def test_frozen(self) -> None:
        intent = GoodsReceiptReceiveIntent()
        with pytest.raises(AttributeError):
            intent.intent_type = "other"  # type: ignore[misc]


class TestGoodsReceiptCompleteIntent:
    def test_intent_type(self) -> None:
        assert GoodsReceiptCompleteIntent().intent_type == "procurement.goods_receipt.complete"

    def test_payload(self) -> None:
        intent = _complete_intent()
        assert intent.action_payload["grn_id"] == "grn-1"

    def test_is_platform_intent(self) -> None:
        assert isinstance(GoodsReceiptCompleteIntent(), Intent)


class TestGoodsReceiptCancelIntent:
    def test_intent_type(self) -> None:
        assert GoodsReceiptCancelIntent().intent_type == "procurement.goods_receipt.cancel"

    def test_payload(self) -> None:
        intent = _cancel_intent()
        assert intent.action_payload["grn_id"] == "grn-1"
        assert intent.action_payload["reason"] == "wrong goods received"

    def test_is_platform_intent(self) -> None:
        assert isinstance(GoodsReceiptCancelIntent(), Intent)


# ===========================================================================
# 2. Intent validation
# ===========================================================================


class TestGoodsReceiptIntentValidation:
    @pytest.fixture
    def processor(self) -> IntentProcessor:
        return IntentProcessor(validators=get_default_validators())

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "intent",
        [
            _create_intent(),
            _receive_intent(),
            _complete_intent(),
            _cancel_intent(),
        ],
    )
    async def test_valid_goods_receipt_intents(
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
        intent = GoodsReceiptCreateIntent(status=IntentStatus.APPROVED)
        result = await processor.process(intent)
        assert not result.is_valid
        assert result.has_errors

    @pytest.mark.asyncio
    async def test_metadata_too_many_keys_fails(self, processor: IntentProcessor) -> None:
        intent = GoodsReceiptCreateIntent(metadata={f"k{i}": "v" for i in range(51)})
        result = await processor.process(intent)
        assert not result.is_valid


# ===========================================================================
# 3. Policy rules
# ===========================================================================


class TestValidReceiptPurchaseOrderRule:
    def test_name_and_priority(self) -> None:
        rule = ValidReceiptPurchaseOrderRule()
        assert rule.name == "valid_receipt_po"
        assert rule.priority == 69

    def test_no_intent_warns(self) -> None:
        result = ValidReceiptPurchaseOrderRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_grn_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ValidReceiptPurchaseOrderRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_po_id_fails(self) -> None:
        intent = _create_intent(po_id="")
        result = ValidReceiptPurchaseOrderRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "po_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _create_intent()
        result = ValidReceiptPurchaseOrderRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "po_repo" in result.message

    def test_po_not_found_fails(self) -> None:
        repo = PurchaseOrderRepository()
        intent = _create_intent(po_id="missing")
        result = ValidReceiptPurchaseOrderRule().evaluate(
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
        result = ValidReceiptPurchaseOrderRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot receive goods" in result.message

    def test_issued_po_passes(self) -> None:
        repo = PurchaseOrderRepository()
        po = _issued_po(repo)
        intent = _create_intent(po_id=po.id)
        result = ValidReceiptPurchaseOrderRule().evaluate(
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
        result = ValidReceiptPurchaseOrderRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestValidReceiptSupplierRule:
    def test_name_and_priority(self) -> None:
        rule = ValidReceiptSupplierRule()
        assert rule.name == "valid_receipt_supplier"
        assert rule.priority == 70

    def test_no_intent_warns(self) -> None:
        result = ValidReceiptSupplierRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_grn_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ValidReceiptSupplierRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_supplier_id_fails(self) -> None:
        intent = _create_intent(supplier_id="")
        result = ValidReceiptSupplierRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "supplier_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _create_intent()
        result = ValidReceiptSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "supplier_repo" in result.message

    def test_supplier_not_found_fails(self) -> None:
        repo = SupplierRepository()
        intent = _create_intent(supplier_id="missing")
        result = ValidReceiptSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_inactive_supplier_fails(self) -> None:
        repo = SupplierRepository()
        sup = Supplier(company_name="Inactive Co", status=SupplierStatus.INACTIVE)
        repo._repo._entities[sup.id] = sup  # type: ignore[attr-defined]
        intent = _create_intent(supplier_id=sup.id)
        result = ValidReceiptSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "not active" in result.message

    def test_active_supplier_passes(self) -> None:
        repo = SupplierRepository()
        sup = _active_supplier(repo)
        intent = _create_intent(supplier_id=sup.id)
        result = ValidReceiptSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestGoodsReceiptEditableRule:
    def test_name_and_priority(self) -> None:
        rule = GoodsReceiptEditableRule()
        assert rule.name == "goods_receipt_editable"
        assert rule.priority == 71

    def test_no_intent_warns(self) -> None:
        result = GoodsReceiptEditableRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_grn_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = GoodsReceiptEditableRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_grn_id_fails(self) -> None:
        intent = _receive_intent(grn_id="")
        result = GoodsReceiptEditableRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "grn_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _receive_intent()
        result = GoodsReceiptEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "grn_repo" in result.message

    def test_grn_not_found_fails(self) -> None:
        repo = GoodsReceiptRepository()
        intent = _receive_intent(grn_id="missing")
        result = GoodsReceiptEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_receive_draft_passes(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.DRAFT)
        intent = _receive_intent(grn_id=grn.id)
        result = GoodsReceiptEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_receive_received_fails(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.RECEIVED)
        intent = _receive_intent(grn_id=grn.id)
        result = GoodsReceiptEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be modified" in result.message

    def test_complete_received_passes(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.RECEIVED)
        intent = _complete_intent(grn_id=grn.id)
        result = GoodsReceiptEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_complete_draft_fails(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.DRAFT)
        intent = _complete_intent(grn_id=grn.id)
        result = GoodsReceiptEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be modified" in result.message

    def test_cancel_draft_passes(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.DRAFT)
        intent = _cancel_intent(grn_id=grn.id)
        result = GoodsReceiptEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_cancel_received_passes(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.RECEIVED)
        intent = _cancel_intent(grn_id=grn.id)
        result = GoodsReceiptEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_cancel_completed_fails(self) -> None:
        repo = GoodsReceiptRepository()
        grn = _grn_in(repo, GoodsReceiptStatus.COMPLETED)
        intent = _cancel_intent(grn_id=grn.id)
        result = GoodsReceiptEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"grn_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be modified" in result.message


class TestGoodsReceiptItemsRule:
    def test_name_and_priority(self) -> None:
        rule = GoodsReceiptItemsRule()
        assert rule.name == "goods_receipt_items"
        assert rule.priority == 72

    def test_no_intent_warns(self) -> None:
        result = GoodsReceiptItemsRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_grn_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = GoodsReceiptItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_items_fails(self) -> None:
        intent = _create_intent(items="")
        result = GoodsReceiptItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "items" in result.message

    def test_missing_po_item_id_fails(self) -> None:
        item = _grn_item(po_item_id="")
        intent = _create_intent(items=json.dumps([item]))
        result = GoodsReceiptItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "po_item_id" in result.message

    def test_missing_product_id_fails(self) -> None:
        item = _grn_item(product_id="")
        intent = _create_intent(items=json.dumps([item]))
        result = GoodsReceiptItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "product_id" in result.message

    def test_non_positive_received_fails(self) -> None:
        item = _grn_item(received=0)
        intent = _create_intent(items=json.dumps([item]))
        result = GoodsReceiptItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "quantity_received" in result.message

    def test_valid_items_pass(self) -> None:
        intent = _create_intent()
        result = GoodsReceiptItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.PASS


# ===========================================================================
# 4. Policy registration
# ===========================================================================


class TestGoodsReceiptPolicyRegistration:
    def test_get_grn_rules_returns_four_sorted(self) -> None:
        from app.capabilities.procurement.policy.registration import get_grn_rules

        rules = get_grn_rules()
        assert len(rules) == 4
        assert [r.name for r in rules] == [
            "valid_receipt_po",
            "valid_receipt_supplier",
            "goods_receipt_editable",
            "goods_receipt_items",
        ]
        assert [r.priority for r in rules] == sorted(r.priority for r in rules)

    def test_register_grn_rules(self) -> None:
        from app.capabilities.procurement.policy.registration import register_grn_rules

        registry = PolicyRegistry()
        names = register_grn_rules(registry)
        assert len(names) == 4
        assert registry.count() == 9  # 5 platform builtins + 4 GRN rules
        assert set(names) == {
            "valid_receipt_po",
            "valid_receipt_supplier",
            "goods_receipt_editable",
            "goods_receipt_items",
        }
        for name in names:
            assert registry.has(name)

    def test_registered_rules_resolve_in_priority_order(self) -> None:
        from app.capabilities.procurement.policy.registration import register_grn_rules

        registry = PolicyRegistry()
        register_grn_rules(registry)
        resolved_names = [r.name for r in registry.resolve()]
        grn_names = [
            n
            for n in resolved_names
            if n
            in {
                "valid_receipt_po",
                "valid_receipt_supplier",
                "goods_receipt_editable",
                "goods_receipt_items",
            }
        ]
        assert grn_names == [
            "valid_receipt_po",
            "valid_receipt_supplier",
            "goods_receipt_editable",
            "goods_receipt_items",
        ]

    def test_duplicate_registration_raises(self) -> None:
        from app.capabilities.procurement.policy.registration import get_grn_rules

        registry = PolicyRegistry()
        for rule in get_grn_rules():
            registry.register(rule)
        with pytest.raises(PolicyRuleConflictError):
            registry.register(ValidReceiptPurchaseOrderRule())

    def test_all_rules_exported_from_package(self) -> None:
        from app.capabilities.procurement import policy as policy_pkg

        for cls in (
            ValidReceiptPurchaseOrderRule,
            ValidReceiptSupplierRule,
            GoodsReceiptEditableRule,
            GoodsReceiptItemsRule,
        ):
            assert getattr(policy_pkg, cls.__name__) is cls


# ===========================================================================
# 5. Pipeline integration (registered rules via PolicyEngine)
# ===========================================================================


@pytest.mark.asyncio
class TestGoodsReceiptPolicyEngineIntegration:
    @pytest.fixture
    def registry(self) -> PolicyRegistry:
        from app.capabilities.procurement.policy.registration import register_grn_rules

        registry = PolicyRegistry()
        register_grn_rules(registry)
        return registry

    async def test_goods_receipt_create_allows_with_issued_po(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        supplier_repo = SupplierRepository()
        supplier = _active_supplier(supplier_repo)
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
        assert decision.is_allowed

    async def test_goods_receipt_create_denied_with_draft_po(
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
        assert "valid_receipt_po" in decision.explanation

    async def test_goods_receipt_create_denied_with_inactive_supplier(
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
        assert "valid_receipt_supplier" in decision.explanation

    async def test_goods_receipt_create_denied_without_items(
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
        assert "goods_receipt_items" in decision.explanation

    async def test_goods_receipt_receive_allows_draft_grn(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        grn_repo = GoodsReceiptRepository()
        grn = _grn_in(grn_repo, GoodsReceiptStatus.DRAFT)

        intent = _receive_intent(grn_id=grn.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"grn_repo": grn_repo},
        )
        assert decision.is_allowed

    async def test_goods_receipt_receive_denied_with_received_grn(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        grn_repo = GoodsReceiptRepository()
        grn = _grn_in(grn_repo, GoodsReceiptStatus.RECEIVED)

        intent = _receive_intent(grn_id=grn.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"grn_repo": grn_repo},
        )
        assert decision.is_denied
        assert "goods_receipt_editable" in decision.explanation

    async def test_goods_receipt_complete_allows_received_grn(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        grn_repo = GoodsReceiptRepository()
        grn = _grn_in(grn_repo, GoodsReceiptStatus.RECEIVED)

        intent = _complete_intent(grn_id=grn.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"grn_repo": grn_repo},
        )
        assert decision.is_allowed

    async def test_goods_receipt_complete_denied_with_draft_grn(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        grn_repo = GoodsReceiptRepository()
        grn = _grn_in(grn_repo, GoodsReceiptStatus.DRAFT)

        intent = _complete_intent(grn_id=grn.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"grn_repo": grn_repo},
        )
        assert decision.is_denied
        assert "goods_receipt_editable" in decision.explanation

    async def test_goods_receipt_cancel_allows_draft_grn(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        grn_repo = GoodsReceiptRepository()
        grn = _grn_in(grn_repo, GoodsReceiptStatus.DRAFT)

        intent = _cancel_intent(grn_id=grn.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"grn_repo": grn_repo},
        )
        assert decision.is_allowed

    async def test_goods_receipt_cancel_allows_received_grn(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        grn_repo = GoodsReceiptRepository()
        grn = _grn_in(grn_repo, GoodsReceiptStatus.RECEIVED)

        intent = _cancel_intent(grn_id=grn.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"grn_repo": grn_repo},
        )
        assert decision.is_allowed

    async def test_goods_receipt_cancel_denied_with_completed_grn(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        grn_repo = GoodsReceiptRepository()
        grn = _grn_in(grn_repo, GoodsReceiptStatus.COMPLETED)

        intent = _cancel_intent(grn_id=grn.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"grn_repo": grn_repo},
        )
        assert decision.is_denied
        assert "goods_receipt_editable" in decision.explanation
