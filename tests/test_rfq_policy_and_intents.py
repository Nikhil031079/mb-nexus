"""Tests for RFQ Platform Integration — Intents and Policy (Sprint 4.1 M3 Phase 2).

Covers:
- RFQ intent definitions (RFQCreateIntent, RFQIssueIntent,
  SupplierQuotationSubmitIntent, RFQAwardIntent)
- Intent validation through the existing Intent Platform
- The five RFQ policy rules
- Policy registration via the PolicyRegistry pattern
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from app.capabilities.procurement.domain.entities import (
    PurchaseRequisition,
    PurchaseRequisitionStatus,
    Supplier,
    SupplierStatus,
)
from app.capabilities.procurement.domain.rfq_entities import SupplierQuotation
from app.capabilities.procurement.intents import (
    INTENT_TYPE_RFQ_AWARD,
    INTENT_TYPE_RFQ_CLOSE,
    INTENT_TYPE_RFQ_CREATE,
    INTENT_TYPE_RFQ_ISSUE,
    INTENT_TYPE_RFQ_UPDATE,
    INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT,
    RFQ_INTENT_TYPES,
    RFQAwardIntent,
    RFQCreateIntent,
    RFQIssueIntent,
    SupplierQuotationSubmitIntent,
)
from app.capabilities.procurement.policy.active_supplier_rule import ActiveSupplierRule
from app.capabilities.procurement.policy.approved_purchase_requisition_rule import (
    ApprovedPurchaseRequisitionRule,
)
from app.capabilities.procurement.policy.rfq_has_items_rule import RFQHasItemsRule
from app.capabilities.procurement.policy.unique_supplier_quotation_rule import (
    UniqueSupplierQuotationRule,
)
from app.capabilities.procurement.policy.valid_closing_date_rule import (
    ValidClosingDateRule,
)
from app.capabilities.procurement.repositories.purchase_requisition_repo import (
    PurchaseRequisitionRepository,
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

TODAY = date.today()
TOMORROW = (TODAY + timedelta(days=1)).isoformat()
FUTURE = (TODAY + timedelta(days=10)).isoformat()
PAST = (TODAY - timedelta(days=5)).isoformat()


def _item(product_id: str = "prod-1", quantity: float = 10.0, price: float = 5.0) -> dict:
    """A serialized RFQ line item payload."""
    return {
        "product_id": product_id,
        "description": "Widget",
        "quantity": quantity,
        "unit": "ea",
        "estimated_price": price,
    }


def _qtn_item(product_id: str = "prod-1", quantity: float = 10.0, price: float = 4.0) -> dict:
    """A serialized supplier quotation line item payload."""
    return {
        "product_id": product_id,
        "description": "Widget",
        "quantity": quantity,
        "quoted_price": price,
        "discount": 0.0,
        "tax": 0.0,
    }


# ---------------------------------------------------------------------------
# Intent builders
# ---------------------------------------------------------------------------


def _create_intent(**overrides: object) -> RFQCreateIntent:
    payload: dict[str, str] = {
        "purchase_requisition_id": "pr-1",
        "title": "RFQ for widgets",
        "description": "Monthly widget supply",
        "issue_date": TOMORROW,
        "closing_date": FUTURE,
        "currency": "USD",
        "remarks": "",
        "items": json.dumps([_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return RFQCreateIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _issue_intent(**overrides: object) -> RFQIssueIntent:
    payload: dict[str, str] = {
        "rfq_id": "rfq-1",
        "rfq_number": "RFQ-20260101-0001",
        "issue_date": TOMORROW,
        "closing_date": FUTURE,
        "supplier_ids": json.dumps(["sup-1"]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return RFQIssueIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _submit_intent(**overrides: object) -> SupplierQuotationSubmitIntent:
    payload: dict[str, str] = {
        "rfq_id": "rfq-1",
        "supplier_id": "sup-1",
        "quotation_number": "QTN-20260101-0001",
        "submission_date": TODAY.isoformat(),
        "currency": "USD",
        "delivery_days": "30",
        "payment_terms": "net_30",
        "total_amount": "40.0",
        "items": json.dumps([_qtn_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return SupplierQuotationSubmitIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _award_intent(**overrides: object) -> RFQAwardIntent:
    payload: dict[str, str] = {
        "rfq_id": "rfq-1",
        "rfq_number": "RFQ-20260101-0001",
        "quotation_id": "qtn-1",
        "supplier_id": "sup-1",
        "total_amount": "37.8",
        "remarks": "",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return RFQAwardIntent(
        created_by="user-1",
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


# ===========================================================================
# 1. RFQ Intent definitions
# ===========================================================================


class TestRFQIntentTypes:
    def test_type_constants(self) -> None:
        assert INTENT_TYPE_RFQ_CREATE == "procurement.rfq.create"
        assert INTENT_TYPE_RFQ_UPDATE == "procurement.rfq.update"
        assert INTENT_TYPE_RFQ_ISSUE == "procurement.rfq.issue"
        assert INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT == "procurement.supplier_quotation.submit"
        assert INTENT_TYPE_RFQ_CLOSE == "procurement.rfq.close"
        assert INTENT_TYPE_RFQ_AWARD == "procurement.rfq.award"

    def test_rfq_intent_types_tuple(self) -> None:
        assert set(RFQ_INTENT_TYPES) == {
            INTENT_TYPE_RFQ_CREATE,
            INTENT_TYPE_RFQ_UPDATE,
            INTENT_TYPE_RFQ_ISSUE,
            INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT,
            INTENT_TYPE_RFQ_CLOSE,
            INTENT_TYPE_RFQ_AWARD,
        }


class TestRFQCreateIntent:
    def test_intent_type(self) -> None:
        assert RFQCreateIntent().intent_type == "procurement.rfq.create"

    def test_defaults(self) -> None:
        intent = RFQCreateIntent()
        assert intent.status == IntentStatus.DRAFT
        assert intent.source == IntentSource.USER
        assert intent.priority == IntentPriority.NORMAL
        assert intent.description == "Create a new Request for Quotation"
        assert intent.intent_id

    def test_is_platform_intent(self) -> None:
        assert isinstance(RFQCreateIntent(), Intent)

    def test_payload(self) -> None:
        intent = _create_intent()
        assert intent.action_payload["purchase_requisition_id"] == "pr-1"
        assert intent.action_payload["closing_date"] == FUTURE

    def test_frozen(self) -> None:
        intent = RFQCreateIntent()
        with pytest.raises(AttributeError):
            intent.intent_type = "other"  # type: ignore[misc]

    def test_equality_by_id(self) -> None:
        a = RFQCreateIntent(intent_id="i-1")
        b = RFQCreateIntent(intent_id="i-1", description="different")
        assert a == b
        assert hash(a) == hash(b)

    def test_to_dict(self) -> None:
        d = _create_intent().to_dict()
        assert d["intent_type"] == "procurement.rfq.create"
        assert d["status"] == "draft"
        assert d["action_payload"]["items"]


class TestRFQIssueIntent:
    def test_intent_type(self) -> None:
        assert RFQIssueIntent().intent_type == "procurement.rfq.issue"

    def test_payload(self) -> None:
        intent = _issue_intent()
        assert intent.action_payload["rfq_id"] == "rfq-1"
        assert intent.action_payload["supplier_ids"]

    def test_is_platform_intent(self) -> None:
        assert isinstance(RFQIssueIntent(), Intent)

    def test_frozen(self) -> None:
        intent = RFQIssueIntent()
        with pytest.raises(AttributeError):
            intent.intent_type = "other"  # type: ignore[misc]


class TestSupplierQuotationSubmitIntent:
    def test_intent_type(self) -> None:
        assert SupplierQuotationSubmitIntent().intent_type == "procurement.supplier_quotation.submit"

    def test_payload(self) -> None:
        intent = _submit_intent()
        assert intent.action_payload["rfq_id"] == "rfq-1"
        assert intent.action_payload["supplier_id"] == "sup-1"
        assert intent.action_payload["items"]

    def test_is_platform_intent(self) -> None:
        assert isinstance(SupplierQuotationSubmitIntent(), Intent)


class TestRFQAwardIntent:
    def test_intent_type(self) -> None:
        assert RFQAwardIntent().intent_type == "procurement.rfq.award"

    def test_payload(self) -> None:
        intent = _award_intent()
        assert intent.action_payload["rfq_id"] == "rfq-1"
        assert intent.action_payload["quotation_id"] == "qtn-1"
        assert intent.action_payload["supplier_id"] == "sup-1"

    def test_is_platform_intent(self) -> None:
        assert isinstance(RFQAwardIntent(), Intent)


# ===========================================================================
# 2. Intent validation
# ===========================================================================


class TestRFQIntentValidation:
    @pytest.fixture
    def processor(self) -> IntentProcessor:
        return IntentProcessor(validators=get_default_validators())

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "intent",
        [
            _create_intent(),
            _issue_intent(),
            _submit_intent(),
            _award_intent(),
        ],
    )
    async def test_valid_rfq_intents(self, processor: IntentProcessor, intent: Intent) -> None:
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
        intent = RFQCreateIntent(status=IntentStatus.APPROVED)
        result = await processor.process(intent)
        assert not result.is_valid
        assert result.has_errors

    @pytest.mark.asyncio
    async def test_metadata_too_many_keys_fails(self, processor: IntentProcessor) -> None:
        intent = RFQCreateIntent(metadata={f"k{i}": "v" for i in range(51)})
        result = await processor.process(intent)
        assert not result.is_valid


# ===========================================================================
# 3. Policy rules
# ===========================================================================


class TestApprovedPurchaseRequisitionRule:
    def test_name_and_priority(self) -> None:
        rule = ApprovedPurchaseRequisitionRule()
        assert rule.name == "approved_purchase_requisition"
        assert rule.priority == 60

    def test_no_intent_warns(self) -> None:
        result = ApprovedPurchaseRequisitionRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_rfq_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ApprovedPurchaseRequisitionRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_requisition_id_fails(self) -> None:
        intent = _create_intent(purchase_requisition_id="")
        result = ApprovedPurchaseRequisitionRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "purchase_requisition_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _create_intent()
        result = ApprovedPurchaseRequisitionRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "requisition_repo" in result.message

    def test_requisition_not_found_fails(self) -> None:
        repo = PurchaseRequisitionRepository()
        intent = _create_intent(purchase_requisition_id="missing")
        result = ApprovedPurchaseRequisitionRule().evaluate(
            PolicyContext(intent=intent, configuration={"requisition_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_not_approved_fails(self) -> None:
        repo = PurchaseRequisitionRepository()
        req = PurchaseRequisition(pr_number="PR-1", status=PurchaseRequisitionStatus.SUBMITTED)
        repo._repo._entities[req.id] = req  # type: ignore[attr-defined]
        intent = _create_intent(purchase_requisition_id=req.id)
        result = ApprovedPurchaseRequisitionRule().evaluate(
            PolicyContext(intent=intent, configuration={"requisition_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "not approved" in result.message

    def test_approved_passes(self) -> None:
        repo = PurchaseRequisitionRepository()
        req = PurchaseRequisition(pr_number="PR-1", status=PurchaseRequisitionStatus.APPROVED)
        repo._repo._entities[req.id] = req  # type: ignore[attr-defined]
        intent = _create_intent(purchase_requisition_id=req.id)
        result = ApprovedPurchaseRequisitionRule().evaluate(
            PolicyContext(intent=intent, configuration={"requisition_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestActiveSupplierRule:
    def test_name_and_priority(self) -> None:
        rule = ActiveSupplierRule()
        assert rule.name == "active_supplier"
        assert rule.priority == 61

    def test_no_intent_warns(self) -> None:
        result = ActiveSupplierRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_rfq_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ActiveSupplierRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_submit_missing_supplier_fails(self) -> None:
        intent = _submit_intent(supplier_id="")
        result = ActiveSupplierRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "supplier_id" in result.message

    def test_issue_missing_suppliers_fails(self) -> None:
        intent = _issue_intent(supplier_ids="")
        result = ActiveSupplierRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "supplier_ids" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _submit_intent()
        result = ActiveSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "supplier_repo" in result.message

    def test_supplier_not_found_fails(self) -> None:
        repo = SupplierRepository()
        intent = _submit_intent(supplier_id="missing")
        result = ActiveSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message

    def test_inactive_supplier_fails(self) -> None:
        repo = SupplierRepository()
        supplier = Supplier(company_name="Inactive Co", status=SupplierStatus.INACTIVE)
        repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
        intent = _submit_intent(supplier_id=supplier.id)
        result = ActiveSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "not active" in result.message

    def test_active_supplier_submit_passes(self) -> None:
        repo = SupplierRepository()
        supplier = Supplier(company_name="Active Co", status=SupplierStatus.ACTIVE)
        repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
        intent = _submit_intent(supplier_id=supplier.id)
        result = ActiveSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.PASS

    def test_issue_multiple_suppliers_passes(self) -> None:
        repo = SupplierRepository()
        sup_a = Supplier(company_name="A", status=SupplierStatus.ACTIVE)
        sup_b = Supplier(company_name="B", status=SupplierStatus.ACTIVE)
        repo._repo._entities[sup_a.id] = sup_a  # type: ignore[attr-defined]
        repo._repo._entities[sup_b.id] = sup_b  # type: ignore[attr-defined]
        intent = _issue_intent(supplier_ids=json.dumps([sup_a.id, sup_b.id]))
        result = ActiveSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.PASS
        assert "2" in result.message

    def test_issue_one_inactive_supplier_fails(self) -> None:
        repo = SupplierRepository()
        sup_a = Supplier(company_name="A", status=SupplierStatus.ACTIVE)
        sup_b = Supplier(company_name="B", status=SupplierStatus.BLACKLISTED)
        repo._repo._entities[sup_a.id] = sup_a  # type: ignore[attr-defined]
        repo._repo._entities[sup_b.id] = sup_b  # type: ignore[attr-defined]
        intent = _issue_intent(supplier_ids=json.dumps([sup_a.id, sup_b.id]))
        result = ActiveSupplierRule().evaluate(
            PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert sup_b.id in result.message


class TestRFQHasItemsRule:
    def test_name_and_priority(self) -> None:
        rule = RFQHasItemsRule()
        assert rule.name == "rfq_has_items"
        assert rule.priority == 62

    def test_no_intent_warns(self) -> None:
        result = RFQHasItemsRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_rfq_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = RFQHasItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_no_items_fails(self) -> None:
        intent = _create_intent(items=json.dumps([]))
        result = RFQHasItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "line items" in result.message

    def test_missing_items_key_fails(self) -> None:
        intent = _create_intent(items="")
        result = RFQHasItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL

    def test_with_items_passes(self) -> None:
        intent = _create_intent()
        result = RFQHasItemsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.PASS


class TestValidClosingDateRule:
    def test_name_and_priority(self) -> None:
        rule = ValidClosingDateRule()
        assert rule.name == "valid_closing_date"
        assert rule.priority == 63

    def test_no_intent_warns(self) -> None:
        result = ValidClosingDateRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_rfq_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = ValidClosingDateRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_closing_date_fails(self) -> None:
        intent = _create_intent(closing_date="")
        result = ValidClosingDateRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "closing_date" in result.message

    def test_invalid_closing_date_fails(self) -> None:
        intent = _create_intent(closing_date="not-a-date")
        result = ValidClosingDateRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "not a valid ISO date" in result.message

    def test_past_closing_date_fails(self) -> None:
        intent = _create_intent(closing_date=PAST)
        result = ValidClosingDateRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "in the past" in result.message

    def test_closing_before_issue_fails(self) -> None:
        intent = _create_intent(issue_date=FUTURE, closing_date=TOMORROW)
        result = ValidClosingDateRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "cannot be before" in result.message

    def test_valid_closing_passes(self) -> None:
        intent = _create_intent()
        result = ValidClosingDateRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.PASS

    def test_issue_intent_valid_passes(self) -> None:
        intent = _issue_intent()
        result = ValidClosingDateRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.PASS


class TestUniqueSupplierQuotationRule:
    def test_name_and_priority(self) -> None:
        rule = UniqueSupplierQuotationRule()
        assert rule.name == "unique_supplier_quotation"
        assert rule.priority == 64

    def test_no_intent_warns(self) -> None:
        result = UniqueSupplierQuotationRule().evaluate(PolicyContext(intent=None))
        assert result.status == RuleStatus.WARNING

    def test_non_rfq_intent_skipped(self) -> None:
        intent = Intent(intent_type="order.create")
        result = UniqueSupplierQuotationRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_rfq_id_fails(self) -> None:
        intent = _submit_intent(rfq_id="")
        result = UniqueSupplierQuotationRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "rfq_id" in result.message

    def test_missing_supplier_id_fails(self) -> None:
        intent = _submit_intent(supplier_id="")
        result = UniqueSupplierQuotationRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL
        assert "supplier_id" in result.message

    def test_no_repo_skipped(self) -> None:
        intent = _submit_intent()
        result = UniqueSupplierQuotationRule().evaluate(
            PolicyContext(intent=intent, configuration={})
        )
        assert result.status == RuleStatus.SKIPPED
        assert "quotation_repo" in result.message

    def test_duplicate_quotation_fails(self) -> None:
        repo = SupplierQuotationRepository()
        repo._repo._entities["q1"] = SupplierQuotation(  # type: ignore[attr-defined]
            rfq_id="rfq-1", supplier_id="sup-1", quotation_number="QTN-1"
        )
        intent = _submit_intent()
        result = UniqueSupplierQuotationRule().evaluate(
            PolicyContext(intent=intent, configuration={"quotation_repo": repo})
        )
        assert result.status == RuleStatus.FAIL
        assert "already has a quotation" in result.message

    def test_unique_quotation_passes(self) -> None:
        repo = SupplierQuotationRepository()
        repo._repo._entities["q1"] = SupplierQuotation(  # type: ignore[attr-defined]
            rfq_id="rfq-1", supplier_id="sup-9", quotation_number="QTN-1"
        )
        intent = _submit_intent(supplier_id="sup-1")
        result = UniqueSupplierQuotationRule().evaluate(
            PolicyContext(intent=intent, configuration={"quotation_repo": repo})
        )
        assert result.status == RuleStatus.PASS


# ===========================================================================
# 4. Policy registration
# ===========================================================================


class TestRFQPolicyRegistration:
    def test_get_rfq_rules_returns_five_sorted(self) -> None:
        from app.capabilities.procurement.policy.registration import get_rfq_rules

        rules = get_rfq_rules()
        assert len(rules) == 5
        assert [r.name for r in rules] == [
            "approved_purchase_requisition",
            "active_supplier",
            "rfq_has_items",
            "valid_closing_date",
            "unique_supplier_quotation",
        ]
        assert [r.priority for r in rules] == sorted(r.priority for r in rules)

    def test_register_rfq_rules(self) -> None:
        from app.capabilities.procurement.policy.registration import register_rfq_rules

        registry = PolicyRegistry()
        names = register_rfq_rules(registry)
        assert len(names) == 5
        assert registry.count() == 10  # 5 platform builtins + 5 RFQ rules
        assert set(names) == {
            "approved_purchase_requisition",
            "active_supplier",
            "rfq_has_items",
            "valid_closing_date",
            "unique_supplier_quotation",
        }
        for name in names:
            assert registry.has(name)

    def test_registered_rules_resolve_in_priority_order(self) -> None:
        from app.capabilities.procurement.policy.registration import register_rfq_rules

        registry = PolicyRegistry()
        register_rfq_rules(registry)
        resolved_names = [r.name for r in registry.resolve()]
        rfq_names = [n for n in resolved_names if n in {"approved_purchase_requisition", "active_supplier", "rfq_has_items", "valid_closing_date", "unique_supplier_quotation"}]
        assert rfq_names == [
            "approved_purchase_requisition",
            "active_supplier",
            "rfq_has_items",
            "valid_closing_date",
            "unique_supplier_quotation",
        ]

    def test_duplicate_registration_raises(self) -> None:
        from app.capabilities.procurement.policy.registration import get_rfq_rules

        registry = PolicyRegistry()
        for rule in get_rfq_rules():
            registry.register(rule)
        with pytest.raises(PolicyRuleConflictError):
            registry.register(ActiveSupplierRule())

    def test_all_rules_exported_from_package(self) -> None:
        from app.capabilities.procurement import policy as policy_pkg

        for cls in (
            ApprovedPurchaseRequisitionRule,
            ActiveSupplierRule,
            RFQHasItemsRule,
            ValidClosingDateRule,
            UniqueSupplierQuotationRule,
        ):
            assert getattr(policy_pkg, cls.__name__) is cls


# ===========================================================================
# 5. Pipeline integration (registered rules via PolicyEngine)
# ===========================================================================


@pytest.mark.asyncio
class TestRFQPolicyEngineIntegration:
    async def test_rfq_create_allows_with_approved_requisition(self) -> None:
        from app.capabilities.procurement.policy.registration import register_rfq_rules
        from app.core.policy.engine import PolicyEngine

        registry = PolicyRegistry()
        register_rfq_rules(registry)
        engine = PolicyEngine(registry=registry)

        requisition_repo = PurchaseRequisitionRepository()
        req = PurchaseRequisition(pr_number="PR-1", status=PurchaseRequisitionStatus.APPROVED)
        requisition_repo._repo._entities[req.id] = req  # type: ignore[attr-defined]

        intent = _create_intent(purchase_requisition_id=req.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"requisition_repo": requisition_repo},
        )
        assert decision.is_allowed

    async def test_rfq_create_denied_with_unapproved_requisition(self) -> None:
        from app.capabilities.procurement.policy.registration import register_rfq_rules
        from app.core.policy.engine import PolicyEngine

        registry = PolicyRegistry()
        register_rfq_rules(registry)
        engine = PolicyEngine(registry=registry)

        requisition_repo = PurchaseRequisitionRepository()
        req = PurchaseRequisition(pr_number="PR-1", status=PurchaseRequisitionStatus.SUBMITTED)
        requisition_repo._repo._entities[req.id] = req  # type: ignore[attr-defined]

        intent = _create_intent(purchase_requisition_id=req.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"requisition_repo": requisition_repo},
        )
        assert decision.is_denied
        assert "approved_purchase_requisition" in decision.explanation

    async def test_rfq_create_denied_without_items(self) -> None:
        from app.capabilities.procurement.policy.registration import register_rfq_rules
        from app.core.policy.engine import PolicyEngine

        registry = PolicyRegistry()
        register_rfq_rules(registry)
        engine = PolicyEngine(registry=registry)

        requisition_repo = PurchaseRequisitionRepository()
        req = PurchaseRequisition(pr_number="PR-1", status=PurchaseRequisitionStatus.APPROVED)
        requisition_repo._repo._entities[req.id] = req  # type: ignore[attr-defined]

        intent = _create_intent(purchase_requisition_id=req.id, items=json.dumps([]))
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"requisition_repo": requisition_repo},
        )
        assert decision.is_denied
        assert "rfq_has_items" in decision.explanation

    async def test_quotation_submit_denied_on_duplicate(self) -> None:
        from app.capabilities.procurement.policy.registration import register_rfq_rules
        from app.core.policy.engine import PolicyEngine

        registry = PolicyRegistry()
        register_rfq_rules(registry)
        engine = PolicyEngine(registry=registry)

        supplier_repo = SupplierRepository()
        supplier = Supplier(company_name="Active Co", status=SupplierStatus.ACTIVE)
        supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]

        quotation_repo = SupplierQuotationRepository()
        quotation_repo._repo._entities["q1"] = SupplierQuotation(  # type: ignore[attr-defined]
            rfq_id="rfq-1", supplier_id=supplier.id, quotation_number="QTN-1"
        )

        intent = _submit_intent(supplier_id=supplier.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "supplier_repo": supplier_repo,
                "quotation_repo": quotation_repo,
            },
        )
        assert decision.is_denied
        assert "unique_supplier_quotation" in decision.explanation

    async def test_quotation_submit_allows_unique_active_supplier(self) -> None:
        from app.capabilities.procurement.policy.registration import register_rfq_rules
        from app.core.policy.engine import PolicyEngine

        registry = PolicyRegistry()
        register_rfq_rules(registry)
        engine = PolicyEngine(registry=registry)

        supplier_repo = SupplierRepository()
        supplier = Supplier(company_name="Active Co", status=SupplierStatus.ACTIVE)
        supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]

        intent = _submit_intent(supplier_id=supplier.id)
        decision = await engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={
                "supplier_repo": supplier_repo,
                "quotation_repo": SupplierQuotationRepository(),
            },
        )
        assert decision.is_allowed

