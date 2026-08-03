"""Tests for Purchase Order Platform Integration — Intents and Policy (Sprint 4.1 M4 Phase 2).

Covers:
- Purchase order intent definitions (PurchaseOrderCreateIntent,
  PurchaseOrderIssueIntent, PurchaseOrderCancelIntent, PurchaseOrderCloseIntent)
- Intent validation through the existing Intent Platform
- The four purchase order policy rules
- Policy registration via the PolicyRegistry pattern
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from app.capabilities.procurement.domain.entities import Supplier, SupplierStatus
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.domain.rfq_entities import (
    SupplierQuotation,
    SupplierQuotationStatus,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_PURCHASE_ORDER_CANCEL,
    INTENT_TYPE_PURCHASE_ORDER_CLOSE,
    INTENT_TYPE_PURCHASE_ORDER_CREATE,
    INTENT_TYPE_PURCHASE_ORDER_ISSUE,
    PURCHASE_ORDER_INTENT_TYPES,
    PurchaseOrderCancelIntent,
    PurchaseOrderCloseIntent,
    PurchaseOrderCreateIntent,
    PurchaseOrderIssueIntent,
)
from app.capabilities.procurement.policy.approved_quotation_rule import (
    ApprovedQuotationRule,
)
from app.capabilities.procurement.policy.purchase_order_closable_rule import (
    PurchaseOrderClosableRule,
)
from app.capabilities.procurement.policy.purchase_order_editable_rule import (
    PurchaseOrderEditableRule,
)
from app.capabilities.procurement.policy.valid_supplier_rule import ValidSupplierRule
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.supplier_quotation_repo import (
    SupplierQuotationRepository,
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

TODAY = date.today().isoformat()
FUTURE = (date.today() + timedelta(days=10)).isoformat()


def _po_item(product_id: str = "prod-1", quantity: float = 10.0, price: float = 5.0) -> dict:
    """A serialized purchase order line item payload."""
    return {
        "product_id": product_id,
        "description": "Widget",
        "quantity": quantity,
        "unit": "ea",
        "unit_price": price,
        "discount": 0.0,
        "tax": 0.0,
    }


def _active_supplier(repo: SupplierRepository, company: str = "Acme Corp") -> Supplier:
    sup = Supplier(company_name=company, status=SupplierStatus.ACTIVE)
    repo._repo._entities[sup.id] = sup  # type: ignore[attr-defined]
    return sup


def _accepted_quotation(
    repo: SupplierQuotationRepository,
    supplier_id: str = "sup-1",
) -> SupplierQuotation:
    q = SupplierQuotation(
        rfq_id="rfq-1",
        supplier_id=supplier_id,
        quotation_number="QTN-1",
        status=SupplierQuotationStatus.ACCEPTED,
    )
    repo._repo._entities[q.id] = q  # type: ignore[attr-defined]
    return q


def _po_in(
    repo: PurchaseOrderRepository,
    status: PurchaseOrderStatus = PurchaseOrderStatus.DRAFT,
) -> PurchaseOrder:
    po = PurchaseOrder(
        po_number="PO-20260101-0001",
        supplier_id="sup-1",
        status=status,
    )
    repo._repo._entities[po.id] = po  # type: ignore[attr-defined]
    return po


# ---------------------------------------------------------------------------
# Intent builders
# ---------------------------------------------------------------------------


def _create_intent(**overrides: object) -> PurchaseOrderCreateIntent:
    payload: dict[str, str] = {
        "supplier_id": "sup-1",
        "purchase_requisition_id": "pr-1",
        "rfq_id": "rfq-1",
        "quotation_id": "qtn-1",
        "order_date": TODAY,
        "expected_delivery": FUTURE,
        "currency": "USD",
        "remarks": "",
        "items": json.dumps([_po_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return PurchaseOrderCreateIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _issue_intent(**overrides: object) -> PurchaseOrderIssueIntent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "po_number": "PO-20260101-0001",
        "order_date": TODAY,
        "expected_delivery": FUTURE,
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return PurchaseOrderIssueIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _cancel_intent(**overrides: object) -> PurchaseOrderCancelIntent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "po_number": "PO-20260101-0001",
        "reason": "duplicate order",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return PurchaseOrderCancelIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _close_intent(**overrides: object) -> PurchaseOrderCloseIntent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "po_number": "PO-20260101-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return PurchaseOrderCloseIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


# ===========================================================================
# 1. Purchase order intent definitions
# ===========================================================================


class TestPurchaseOrderIntentTypes:
    def test_type_constants(self) -> None:
        assert INTENT_TYPE_PURCHASE_ORDER_CREATE == "procurement.purchase_order.create"
        assert INTENT_TYPE_PURCHASE_ORDER_ISSUE == "procurement.purchase_order.issue"
        assert INTENT_TYPE_PURCHASE_ORDER_CANCEL == "procurement.purchase_order.cancel"
        assert INTENT_TYPE_PURCHASE_ORDER_CLOSE == "procurement.purchase_order.close"

    def test_purchase_order_intent_types_tuple(self) -> None:
        assert set(PURCHASE_ORDER_INTENT_TYPES) == {
            INTENT_TYPE_PURCHASE_ORDER_CREATE,
            INTENT_TYPE_PURCHASE_ORDER_ISSUE,
            INTENT_TYPE_PURCHASE_ORDER_CANCEL,
            INTENT_TYPE_PURCHASE_ORDER_CLOSE,
        }


class TestPurchaseOrderCreateIntent:
    def test_intent_type(self) -> None:
        assert PurchaseOrderCreateIntent().intent_type == "procurement.purchase_order.create"

    def test_defaults(self) -> None:
        intent = PurchaseOrderCreateIntent()
        assert intent.status == IntentStatus.DRAFT
        assert intent.source == IntentSource.USER
        assert intent.priority == IntentPriority.NORMAL
        assert intent.description == "Create a new purchase order"
        assert intent.intent_id

    def test_is_platform_intent(self) -> None:
        assert isinstance(PurchaseOrderCreateIntent(), Intent)

    def test_payload(self) -> None:
        intent = _create_intent()
        assert intent.action_payload["supplier_id"] == "sup-1"
        assert intent.action_payload["quotation_id"] == "qtn-1"
        assert intent.action_payload["items"]

    def test_frozen(self) -> None:
        intent = PurchaseOrderCreateIntent()
        with pytest.raises(AttributeError):
            intent.intent_type = "other"  # type: ignore[misc]

    def test_equality_by_id(self) -> None:
        a = PurchaseOrderCreateIntent(intent_id="i-1")
        b = PurchaseOrderCreateIntent(intent_id="i-1", description="different")
        assert a == b
        assert hash(a) == hash(b)

    def test_to_dict(self) -> None:
        d = _create_intent().to_dict()
        assert d["intent_type"] == "procurement.purchase_order.create"
        assert d["status"] == "draft"
        assert d["action_payload"]["items"]


class TestPurchaseOrderIssueIntent:
    def test_intent_type(self) -> None:
        assert PurchaseOrderIssueIntent().intent_type == "procurement.purchase_order.issue"

    def test_payload(self) -> None:
        intent = _issue_intent()
        assert intent.action_payload["po_id"] == "po-1"
        assert intent.action_payload["order_date"] == TODAY

    def test_is_platform_intent(self) -> None:
        assert isinstance(PurchaseOrderIssueIntent(), Intent)

    def test_frozen(self) -> None:
        intent = PurchaseOrderIssueIntent()
        with pytest.raises(AttributeError):
            intent.intent_type = "other"  # type: ignore[misc]


class TestPurchaseOrderCancelIntent:
    def test_intent_type(self) -> None:
        assert PurchaseOrderCancelIntent().intent_type == "procurement.purchase_order.cancel"

    def test_payload(self) -> None:
        intent = _cancel_intent()
        assert intent.action_payload["po_id"] == "po-1"
        assert intent.action_payload["reason"] == "duplicate order"

    def test_is_platform_intent(self) -> None:
        assert isinstance(PurchaseOrderCancelIntent(), Intent)


class TestPurchaseOrderCloseIntent:
    def test_intent_type(self) -> None:
        assert PurchaseOrderCloseIntent().intent_type == "procurement.purchase_order.close"

    def test_payload(self) -> None:
        intent = _close_intent()
        assert intent.action_payload["po_id"] == "po-1"

    def test_is_platform_intent(self) -> None:
        assert isinstance(PurchaseOrderCloseIntent(), Intent)


# ===========================================================================
# 2. Intent validation
# ===========================================================================


class TestPurchaseOrderIntentValidation:
    @pytest.fixture
    def processor(self) -> IntentProcessor:
        return IntentProcessor(validators=get_default_validators())

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "intent",
        [
            _create_intent(),
            _issue_intent(),
            _cancel_intent(),
            _close_intent(),
        ],
    )
    async def test_valid_purchase_order_intents(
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
        intent = PurchaseOrderCreateIntent(status=IntentStatus.APPROVED)
        result = await processor.process(intent)
        assert not result.is_valid
        assert result.has_errors

    @pytest.mark.asyncio
    async def test_metadata_too_many_keys_fails(self, processor: IntentProcessor) -> None:
        intent = PurchaseOrderCreateIntent(metadata={f"k{i}": "v" for i in range(51)})
        result = await processor.process(intent)
        assert not result.is_valid


# ===========================================================================
# 3. Policy rules
# ===========================================================================


class TestValidSupplierRule:
    def test_name_and_priority(self) -> None:
        rule = ValidSupplierRule()
        assert rule.name == "valid_supplier"
        assert rule.priority == 65

    def test_no_intent_warns(self) -> None:
        result = ValidSupplierRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_po_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ValidSupplierRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_supplier_id_fails(self) -> None:
        intent = _create_intent(supplier_id="")
        result = ValidSupplierRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "supplier_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _create_intent()
        result = ValidSupplierRule().evaluate(PolicyContext(intent=intent, configuration={}))
        assert result.status == RuleStatus.SKIPPED
        assert "supplier_repo" in result.message

    def test_supplier_not_found_fails(self) -> None:
        repo = SupplierRepository()
        intent = _create_intent(supplier_id="missing")
        result = ValidSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_inactive_supplier_fails(self) -> None:
        repo = SupplierRepository()
        sup = Supplier(company_name="Inactive Co", status=SupplierStatus.INACTIVE)
        repo._repo._entities[sup.id] = sup  # type: ignore[attr-defined]
        intent = _create_intent(supplier_id=sup.id)
        result = ValidSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "not active" in result.message

    def test_active_supplier_passes(self) -> None:
        repo = SupplierRepository()
        sup = _active_supplier(repo)
        intent = _create_intent(supplier_id=sup.id)
        result = ValidSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestApprovedQuotationRule:
    def test_name_and_priority(self) -> None:
        rule = ApprovedQuotationRule()
        assert rule.name == "approved_quotation"
        assert rule.priority == 66

    def test_no_intent_warns(self) -> None:
        result = ApprovedQuotationRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_po_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ApprovedQuotationRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_quotation_id_fails(self) -> None:
        intent = _create_intent(quotation_id="")
        result = ApprovedQuotationRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "quotation_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _create_intent()
        result = ApprovedQuotationRule().evaluate(PolicyContext(intent=intent, configuration={}))
        assert result.status == RuleStatus.SKIPPED
        assert "quotation_repo" in result.message

    def test_quotation_not_found_fails(self) -> None:
        repo = SupplierQuotationRepository()
        intent = _create_intent(quotation_id="missing")
        result = ApprovedQuotationRule().evaluate(
            PolicyContext(intent=intent, configuration={"quotation_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_unaccepted_quotation_fails(self) -> None:
        repo = SupplierQuotationRepository()
        q = SupplierQuotation(
            rfq_id="rfq-1",
            supplier_id="sup-1",
            quotation_number="QTN-1",
            status=SupplierQuotationStatus.SUBMITTED,
        )
        repo._repo._entities[q.id] = q  # type: ignore[attr-defined]
        intent = _create_intent(quotation_id=q.id)
        result = ApprovedQuotationRule().evaluate(
            PolicyContext(intent=intent, configuration={"quotation_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "not accepted" in result.message

    def test_accepted_quotation_passes(self) -> None:
        repo = SupplierQuotationRepository()
        q = _accepted_quotation(repo)
        intent = _create_intent(quotation_id=q.id)
        result = ApprovedQuotationRule().evaluate(
            PolicyContext(intent=intent, configuration={"quotation_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestPurchaseOrderEditableRule:
    def test_name_and_priority(self) -> None:
        rule = PurchaseOrderEditableRule()
        assert rule.name == "purchase_order_editable"
        assert rule.priority == 67

    def test_no_intent_warns(self) -> None:
        result = PurchaseOrderEditableRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_po_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = PurchaseOrderEditableRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_po_id_fails(self) -> None:
        intent = _issue_intent(po_id="")
        result = PurchaseOrderEditableRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "po_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _issue_intent()
        result = PurchaseOrderEditableRule().evaluate(PolicyContext(intent=intent, configuration={}))
        assert result.status == RuleStatus.SKIPPED
        assert "po_repo" in result.message

    def test_po_not_found_fails(self) -> None:
        repo = PurchaseOrderRepository()
        intent = _issue_intent(po_id="missing")
        result = PurchaseOrderEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_issue_draft_passes(self) -> None:
        repo = PurchaseOrderRepository()
        po = _po_in(repo, PurchaseOrderStatus.DRAFT)
        intent = _issue_intent(po_id=po.id)
        result = PurchaseOrderEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_issue_issued_fails(self) -> None:
        repo = PurchaseOrderRepository()
        po = _po_in(repo, PurchaseOrderStatus.ISSUED)
        intent = _issue_intent(po_id=po.id)
        result = PurchaseOrderEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be modified" in result.message

    def test_cancel_issued_passes(self) -> None:
        repo = PurchaseOrderRepository()
        po = _po_in(repo, PurchaseOrderStatus.ISSUED)
        intent = _cancel_intent(po_id=po.id)
        result = PurchaseOrderEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_cancel_closed_fails(self) -> None:
        repo = PurchaseOrderRepository()
        po = _po_in(repo, PurchaseOrderStatus.CLOSED)
        intent = _cancel_intent(po_id=po.id)
        result = PurchaseOrderEditableRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be modified" in result.message


class TestPurchaseOrderClosableRule:
    def test_name_and_priority(self) -> None:
        rule = PurchaseOrderClosableRule()
        assert rule.name == "purchase_order_closable"
        assert rule.priority == 68

    def test_no_intent_warns(self) -> None:
        result = PurchaseOrderClosableRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_po_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = PurchaseOrderClosableRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_po_id_fails(self) -> None:
        intent = _close_intent(po_id="")
        result = PurchaseOrderClosableRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "po_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _close_intent()
        result = PurchaseOrderClosableRule().evaluate(PolicyContext(intent=intent, configuration={}))
        assert result.status == RuleStatus.SKIPPED
        assert "po_repo" in result.message

    def test_po_not_found_fails(self) -> None:
        repo = PurchaseOrderRepository()
        intent = _close_intent(po_id="missing")
        result = PurchaseOrderClosableRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_close_issued_passes(self) -> None:
        repo = PurchaseOrderRepository()
        po = _po_in(repo, PurchaseOrderStatus.ISSUED)
        intent = _close_intent(po_id=po.id)
        result = PurchaseOrderClosableRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_close_acknowledged_passes(self) -> None:
        repo = PurchaseOrderRepository()
        po = _po_in(repo, PurchaseOrderStatus.ACKNOWLEDGED)
        intent = _close_intent(po_id=po.id)
        result = PurchaseOrderClosableRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_close_draft_fails(self) -> None:
        repo = PurchaseOrderRepository()
        po = _po_in(repo, PurchaseOrderStatus.DRAFT)
        intent = _close_intent(po_id=po.id)
        result = PurchaseOrderClosableRule().evaluate(
            PolicyContext(intent=intent, configuration={"po_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "cannot be closed" in result.message


# ===========================================================================
# 4. Policy registration
# ===========================================================================


class TestPurchaseOrderPolicyRegistration:
    def test_get_po_rules_returns_four_sorted(self) -> None:
        from app.capabilities.procurement.policy.registration import get_po_rules

        rules = get_po_rules()
        assert len(rules) == 4
        assert [r.name for r in rules] == [
            "valid_supplier",
            "approved_quotation",
            "purchase_order_editable",
            "purchase_order_closable",
        ]
        assert [r.priority for r in rules] == sorted(r.priority for r in rules)

    def test_register_po_rules(self) -> None:
        from app.capabilities.procurement.policy.registration import register_po_rules

        registry = PolicyRegistry()
        names = register_po_rules(registry)
        assert len(names) == 4
        assert registry.count() == 9  # 5 platform builtins + 4 PO rules
        assert set(names) == {
            "valid_supplier",
            "approved_quotation",
            "purchase_order_editable",
            "purchase_order_closable",
        }
        for name in names:
            assert registry.has(name)

    def test_registered_rules_resolve_in_priority_order(self) -> None:
        from app.capabilities.procurement.policy.registration import register_po_rules

        registry = PolicyRegistry()
        register_po_rules(registry)
        resolved_names = [r.name for r in registry.resolve()]
        po_names = [
            n
            for n in resolved_names
            if n
            in {
                "valid_supplier",
                "approved_quotation",
                "purchase_order_editable",
                "purchase_order_closable",
            }
        ]
        assert po_names == [
            "valid_supplier",
            "approved_quotation",
            "purchase_order_editable",
            "purchase_order_closable",
        ]

    def test_duplicate_registration_raises(self) -> None:
        from app.capabilities.procurement.policy.registration import get_po_rules

        registry = PolicyRegistry()
        for rule in get_po_rules():
            registry.register(rule)
        with pytest.raises(PolicyRuleConflictError):
            registry.register(ValidSupplierRule())

    def test_all_rules_exported_from_package(self) -> None:
        from app.capabilities.procurement import policy as policy_pkg

        for cls in (
            ValidSupplierRule,
            ApprovedQuotationRule,
            PurchaseOrderEditableRule,
            PurchaseOrderClosableRule,
        ):
            assert getattr(policy_pkg, cls.__name__) is cls


# ===========================================================================
# 5. Pipeline integration (registered rules via PolicyEngine)
# ===========================================================================


@pytest.mark.asyncio
class TestPurchaseOrderPolicyEngineIntegration:
    @pytest.fixture
    def registry(self) -> PolicyRegistry:
        from app.capabilities.procurement.policy.registration import register_po_rules

        registry = PolicyRegistry()
        register_po_rules(registry)
        return registry

    async def test_purchase_order_create_allows_with_accepted_quotation(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        supplier_repo = SupplierRepository()
        supplier = _active_supplier(supplier_repo)
        quotation_repo = SupplierQuotationRepository()
        quotation = _accepted_quotation(quotation_repo, supplier.id)

        intent = _create_intent(supplier_id=supplier.id, quotation_id=quotation.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "supplier_repo": supplier_repo,
                "quotation_repo": quotation_repo,
            },
        )
        assert decision.is_allowed

    async def test_purchase_order_create_denied_with_unaccepted_quotation(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        supplier_repo = SupplierRepository()
        supplier = _active_supplier(supplier_repo)
        quotation_repo = SupplierQuotationRepository()
        quotation = SupplierQuotation(
            rfq_id="rfq-1",
            supplier_id=supplier.id,
            quotation_number="QTN-1",
            status=SupplierQuotationStatus.SUBMITTED,
        )
        quotation_repo._repo._entities[quotation.id] = quotation  # type: ignore[attr-defined]

        intent = _create_intent(supplier_id=supplier.id, quotation_id=quotation.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "supplier_repo": supplier_repo,
                "quotation_repo": quotation_repo,
            },
        )
        assert decision.is_denied
        assert "approved_quotation" in decision.explanation

    async def test_purchase_order_create_denied_with_inactive_supplier(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        supplier_repo = SupplierRepository()
        supplier = Supplier(company_name="Inactive Co", status=SupplierStatus.INACTIVE)
        supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
        quotation_repo = SupplierQuotationRepository()
        quotation = _accepted_quotation(quotation_repo, supplier.id)

        intent = _create_intent(supplier_id=supplier.id, quotation_id=quotation.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "supplier_repo": supplier_repo,
                "quotation_repo": quotation_repo,
            },
        )
        assert decision.is_denied
        assert "valid_supplier" in decision.explanation

    async def test_purchase_order_issue_allows_draft_po(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        po_repo = PurchaseOrderRepository()
        po = _po_in(po_repo, PurchaseOrderStatus.DRAFT)

        intent = _issue_intent(po_id=po.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"po_repo": po_repo},
        )
        assert decision.is_allowed

    async def test_purchase_order_issue_denied_with_issued_po(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        po_repo = PurchaseOrderRepository()
        po = _po_in(po_repo, PurchaseOrderStatus.ISSUED)

        intent = _issue_intent(po_id=po.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"po_repo": po_repo},
        )
        assert decision.is_denied
        assert "purchase_order_editable" in decision.explanation

    async def test_purchase_order_cancel_allows_issued_po(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        po_repo = PurchaseOrderRepository()
        po = _po_in(po_repo, PurchaseOrderStatus.ISSUED)

        intent = _cancel_intent(po_id=po.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"po_repo": po_repo},
        )
        assert decision.is_allowed

    async def test_purchase_order_close_allows_issued_po(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        po_repo = PurchaseOrderRepository()
        po = _po_in(po_repo, PurchaseOrderStatus.ISSUED)

        intent = _close_intent(po_id=po.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"po_repo": po_repo},
        )
        assert decision.is_allowed

    async def test_purchase_order_close_denied_with_draft_po(
        self, registry: PolicyRegistry
    ) -> None:
        from app.core.policy.engine import PolicyEngine

        engine = PolicyEngine(registry=registry)
        po_repo = PurchaseOrderRepository()
        po = _po_in(po_repo, PurchaseOrderStatus.DRAFT)

        intent = _close_intent(po_id=po.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"po_repo": po_repo},
        )
        assert decision.is_denied
        assert "purchase_order_closable" in decision.explanation
