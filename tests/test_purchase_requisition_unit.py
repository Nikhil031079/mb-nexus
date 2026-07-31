"""Unit tests for purchase requisition (Sprint 4.1 M2).

Covers:
- PurchaseRequisition / PurchaseRequisitionItem domain entities
- Purchase requisition lifecycle StateMachine transitions
- PurchaseRequisitionValidator
- PurchaseRequisitionService (drafting, transitions, queries, PR numbers)
- The six requisition policy rules
- Requisition domain events
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.capabilities.procurement.domain.entities import (
    Department,
    PurchaseRequisition,
    PurchaseRequisitionItem,
    PurchaseRequisitionPriority,
    PurchaseRequisitionStatus,
    Warehouse,
)
from app.capabilities.procurement.domain.exceptions import (
    InvalidPurchaseRequisitionStateError,
    PurchaseRequisitionNotFoundError,
    PurchaseRequisitionValidationError,
)
from app.capabilities.procurement.events.domain_events import (
    ProcurementRequisitionApproved,
    ProcurementRequisitionCancelFailed,
    ProcurementRequisitionCancelled,
    ProcurementRequisitionCancelRequested,
    ProcurementRequisitionCreated,
    ProcurementRequisitionCreateFailed,
    ProcurementRequisitionCreateRequested,
    ProcurementRequisitionRejected,
    ProcurementRequisitionSubmitFailed,
    ProcurementRequisitionSubmitRequested,
    ProcurementRequisitionSubmitted,
    ProcurementRequisitionUpdated,
)
from app.capabilities.procurement.policy.department_exists_rule import DepartmentExistsRule
from app.capabilities.procurement.policy.positive_quantity_rule import PositiveQuantityRule
from app.capabilities.procurement.policy.product_exists_rule import ProductExistsRule
from app.capabilities.procurement.policy.required_date_rule import RequiredDateRule
from app.capabilities.procurement.policy.requisition_approval_required_rule import (
    RequisitionApprovalRequiredRule,
)
from app.capabilities.procurement.policy.warehouse_exists_rule import WarehouseExistsRule
from app.capabilities.procurement.repositories.department_repo import DepartmentRepository
from app.capabilities.procurement.repositories.warehouse_repo import WarehouseRepository
from app.capabilities.procurement.services.purchase_requisition_service import (
    PurchaseRequisitionService,
)
from app.capabilities.procurement.validators.requisition_validators import (
    PurchaseRequisitionValidator,
)
from app.capabilities.procurement.workflow.purchase_requisition_lifecycle import (
    EVENT_APPROVE,
    EVENT_BEGIN_REVIEW,
    EVENT_CANCEL,
    EVENT_CONVERT,
    EVENT_REJECT,
    EVENT_SUBMIT,
    STATE_APPROVED,
    STATE_CANCELLED,
    STATE_CONVERTED_TO_RFQ,
    STATE_DRAFT,
    STATE_REJECTED,
    STATE_SUBMITTED,
    STATE_UNDER_REVIEW,
    build_purchase_requisition_lifecycle,
)
from app.core.events.domain import DomainEvent
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleStatus

FUTURE = (date.today() + timedelta(days=10)).isoformat()


def _item(
    product_id: str = "prod-1",
    quantity: float = 5.0,
    price: float = 10.0,
    tax: float = 0.0,
) -> PurchaseRequisitionItem:
    return PurchaseRequisitionItem(
        product_id=product_id,
        description="Widget",
        quantity=quantity,
        unit="ea",
        estimated_price=price,
        tax=tax,
    )


def _requisition(
    items: list[PurchaseRequisitionItem] | None = None,
    status: PurchaseRequisitionStatus = PurchaseRequisitionStatus.DRAFT,
) -> PurchaseRequisition:
    return PurchaseRequisition(
        pr_number="PR-20260101-0001",
        requestor_id="user-1",
        department_id="dept-1",
        warehouse_id="wh-1",
        priority=PurchaseRequisitionPriority.MEDIUM,
        required_date=date.today() + timedelta(days=10),
        currency="USD",
        status=status,
        items=items if items is not None else [_item()],
    )


def _make_requisition_intent(
    *,
    intent_type: str = "procurement.requisition.create",
    items_payload: list[dict] | None = None,
    department_id: str = "dept-1",
    warehouse_id: str = "wh-1",
    required_date: str = FUTURE,
) -> object:
    import json as _json

    from app.core.intent.enums import IntentPriority, IntentSource
    from app.core.intent.models import Intent

    return Intent(
        intent_type=intent_type,
        description="Test requisition",
        source=IntentSource.USER,
        priority=IntentPriority.NORMAL,
        created_by="user-1",
        tenant_id="t-1",
        action_payload={
            "requestor_id": "user-1",
            "department_id": department_id,
            "warehouse_id": warehouse_id,
            "items": _json.dumps(
                items_payload
                if items_payload is not None
                else [
                    {
                        "product_id": "prod-1",
                        "description": "Widget",
                        "quantity": 5,
                        "unit": "ea",
                        "estimated_price": 10.0,
                        "tax": 0.0,
                    }
                ]
            ),
            "priority": "medium",
            "required_date": required_date,
            "currency": "USD",
            "remarks": "",
        },
        metadata={"request_source": "test"},
    )


# ===========================================================================
# 1. Domain entities
# ===========================================================================


class TestPurchaseRequisitionItem:
    def test_line_total(self) -> None:
        item = _item(quantity=5.0, price=10.0)
        assert item.line_total == 50.0

    def test_tax_amount_percentage(self) -> None:
        item = _item(quantity=10.0, price=100.0, tax=5.0)
        assert item.line_total == 1000.0
        assert item.tax_amount == 50.0

    def test_to_dict(self) -> None:
        d = _item().to_dict()
        assert d["product_id"] == "prod-1"
        assert d["quantity"] == 5.0
        assert d["estimated_price"] == 10.0
        assert d["line_total"] == 50.0

    def test_from_dict(self) -> None:
        item = PurchaseRequisitionItem.from_dict(
            {
                "product_id": "p1",
                "description": "Desc",
                "quantity": 2,
                "unit": "box",
                "estimated_price": 25.0,
                "tax": 10.0,
            }
        )
        assert item.product_id == "p1"
        assert item.quantity == 2.0
        assert item.estimated_price == 25.0
        assert item.tax == 10.0


class TestPurchaseRequisition:
    def test_totals(self) -> None:
        r = _requisition(
            items=[
                _item(product_id="p1", quantity=2, price=10.0, tax=5.0),
                _item(product_id="p2", quantity=1, price=100.0, tax=0.0),
            ]
        )
        assert r.total_amount == 120.0
        assert r.total_tax == 1.0
        assert r.grand_total == 121.0
        assert r.item_count == 2

    def test_default_status_is_draft(self) -> None:
        assert _requisition().status == PurchaseRequisitionStatus.DRAFT
        assert _requisition().is_draft

    def test_status_helpers(self) -> None:
        assert _requisition(status=PurchaseRequisitionStatus.SUBMITTED).is_submitted
        assert _requisition(status=PurchaseRequisitionStatus.UNDER_REVIEW).is_under_review
        assert _requisition(status=PurchaseRequisitionStatus.APPROVED).is_approved
        assert _requisition(status=PurchaseRequisitionStatus.REJECTED).is_rejected
        assert _requisition(status=PurchaseRequisitionStatus.CANCELLED).is_cancelled

    def test_is_terminal(self) -> None:
        assert _requisition(status=PurchaseRequisitionStatus.REJECTED).is_terminal
        assert _requisition(status=PurchaseRequisitionStatus.CANCELLED).is_terminal
        assert _requisition(status=PurchaseRequisitionStatus.CONVERTED_TO_RFQ).is_terminal
        assert not _requisition().is_terminal

    def test_add_remove_set_items(self) -> None:
        r = _requisition(items=[_item()])
        added = _item(product_id="p2")
        r.add_item(added)
        assert r.item_count == 2
        assert r.remove_item(added.id)
        assert r.item_count == 1
        r.set_items([_item(product_id="p9")])
        assert r.item_count == 1
        assert r.items[0].product_id == "p9"

    def test_to_dict_round_trip(self) -> None:
        r = _requisition()
        d = r.to_dict()
        assert d["pr_number"] == "PR-20260101-0001"
        assert d["status"] == "draft"
        assert d["required_date"] is not None
        assert len(d["items"]) == 1
        assert d["grand_total"] == 50.0

    def test_equality_by_id(self) -> None:
        r1 = _requisition()
        r2 = _requisition()
        r2.id = r1.id
        assert r1 == r2


# ===========================================================================
# 2. Lifecycle StateMachine
# ===========================================================================


class TestPurchaseRequisitionLifecycle:
    def test_happy_path(self) -> None:
        sm = build_purchase_requisition_lifecycle()
        assert sm.current_state == STATE_DRAFT

        res = sm.transition(EVENT_SUBMIT)
        assert res.success and res.new_state == STATE_SUBMITTED

        res = sm.transition(EVENT_BEGIN_REVIEW)
        assert res.success and res.new_state == STATE_UNDER_REVIEW

        res = sm.transition(EVENT_APPROVE)
        assert res.success and res.new_state == STATE_APPROVED

        res = sm.transition(EVENT_CONVERT)
        assert res.success and res.new_state == STATE_CONVERTED_TO_RFQ

    def test_reject_from_submitted(self) -> None:
        sm = build_purchase_requisition_lifecycle()
        sm.transition(EVENT_SUBMIT)
        res = sm.transition(EVENT_REJECT)
        assert res.success and res.new_state == STATE_REJECTED

    def test_cancel_from_any_active_state(self) -> None:
        for events in (("submit",), ("submit", "begin_review")):
            sm = build_purchase_requisition_lifecycle()
            for event in events:
                sm.transition(event)
            res = sm.transition(EVENT_CANCEL)
            assert res.success and res.new_state == STATE_CANCELLED

    def test_approve_from_draft_fails(self) -> None:
        sm = build_purchase_requisition_lifecycle()
        with pytest.raises(ValueError):
            sm.transition(EVENT_APPROVE)

    def test_unknown_event_raises(self) -> None:
        sm = build_purchase_requisition_lifecycle()
        with pytest.raises(ValueError):
            sm.transition("bogus")


# ===========================================================================
# 3. Validators
# ===========================================================================


class TestPurchaseRequisitionValidator:
    def test_valid_data_passes(self) -> None:
        PurchaseRequisitionValidator.validate_requisition_data(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[{"product_id": "p1", "quantity": 1}],
            required_date=FUTURE,
            priority=PurchaseRequisitionPriority.MEDIUM,
            currency="USD",
        )

    def test_missing_requestor_fails(self) -> None:
        with pytest.raises(PurchaseRequisitionValidationError):
            PurchaseRequisitionValidator.validate_requisition_data(
                requestor_id="",
                department_id="d1",
                warehouse_id="w1",
                items=[{"product_id": "p1", "quantity": 1}],
            )

    def test_missing_required_date_fails(self) -> None:
        with pytest.raises(PurchaseRequisitionValidationError):
            PurchaseRequisitionValidator.validate_requisition_data(
                requestor_id="u1",
                department_id="d1",
                warehouse_id="w1",
                items=[{"product_id": "p1", "quantity": 1}],
            )

    def test_past_required_date_fails(self) -> None:
        past = (date.today() - timedelta(days=1)).isoformat()
        with pytest.raises(PurchaseRequisitionValidationError):
            PurchaseRequisitionValidator.validate_required_date(past)

    def test_negative_quantity_fails(self) -> None:
        with pytest.raises(PurchaseRequisitionValidationError):
            PurchaseRequisitionValidator.validate_items([{"product_id": "p1", "quantity": -1}])

    def test_unsupported_currency_fails(self) -> None:
        with pytest.raises(PurchaseRequisitionValidationError):
            PurchaseRequisitionValidator.validate_currency("XYZ")


# ===========================================================================
# 4. Service
# ===========================================================================


@pytest.mark.asyncio
class TestPurchaseRequisitionService:
    @pytest.fixture
    def service(self) -> PurchaseRequisitionService:
        return PurchaseRequisitionService()

    async def test_create_draft(self, service: PurchaseRequisitionService) -> None:
        r = await service.create_draft(
            requestor_id="user-1",
            department_id="dept-1",
            warehouse_id="wh-1",
            items=[_item()],
            required_date=FUTURE,
        )
        assert r.status == PurchaseRequisitionStatus.DRAFT
        assert r.pr_number.startswith("PR-")
        assert r.total_amount == 50.0

    async def test_pr_number_format_and_increment(
        self, service: PurchaseRequisitionService
    ) -> None:
        first = await service.create_draft(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[_item()],
            required_date=FUTURE,
        )
        second = await service.create_draft(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[_item()],
            required_date=FUTURE,
        )
        import re

        assert re.fullmatch(r"PR-\d{8}-\d{4}", first.pr_number)
        assert second.pr_number != first.pr_number

    async def test_create_draft_invalid_fails(self, service: PurchaseRequisitionService) -> None:
        with pytest.raises(PurchaseRequisitionValidationError):
            await service.create_draft(
                requestor_id="u1",
                department_id="d1",
                warehouse_id="w1",
                items=[],
                required_date=FUTURE,
            )

    async def test_update_draft_only(self, service: PurchaseRequisitionService) -> None:
        r = await service.create_draft(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[_item()],
            required_date=FUTURE,
        )
        updated = await service.update_draft(r.id, remarks="please expedite")
        assert updated.remarks == "please expedite"
        assert updated.status == PurchaseRequisitionStatus.DRAFT

    async def test_update_submitted_fails(self, service: PurchaseRequisitionService) -> None:
        r = await service.create_draft(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[_item()],
            required_date=FUTURE,
        )
        await service.submit(r.id)
        with pytest.raises(InvalidPurchaseRequisitionStateError):
            await service.update_draft(r.id, remarks="nope")

    async def test_full_lifecycle(self, service: PurchaseRequisitionService) -> None:
        r = await service.create_draft(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[_item()],
            required_date=FUTURE,
        )
        await service.submit(r.id)
        await service.begin_review(r.id)
        approved = await service.approve(r.id)
        assert approved.status == PurchaseRequisitionStatus.APPROVED
        converted = await service.convert_to_rfq(r.id)
        assert converted.status == PurchaseRequisitionStatus.CONVERTED_TO_RFQ

    async def test_approve_after_review_from_draft(
        self, service: PurchaseRequisitionService
    ) -> None:
        r = await service.create_draft(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[_item()],
            required_date=FUTURE,
        )
        approved = await service.approve_after_review(r.id)
        assert approved.status == PurchaseRequisitionStatus.APPROVED

    async def test_reject(self, service: PurchaseRequisitionService) -> None:
        r = await service.create_draft(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[_item()],
            required_date=FUTURE,
        )
        await service.submit(r.id)
        rejected = await service.reject(r.id, reason="budget cut")
        assert rejected.status == PurchaseRequisitionStatus.REJECTED

    async def test_cancel(self, service: PurchaseRequisitionService) -> None:
        r = await service.create_draft(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[_item()],
            required_date=FUTURE,
        )
        cancelled = await service.cancel(r.id, reason="no longer needed")
        assert cancelled.status == PurchaseRequisitionStatus.CANCELLED

    async def test_queries(self, service: PurchaseRequisitionService) -> None:
        r = await service.create_draft(
            requestor_id="u1",
            department_id="d1",
            warehouse_id="w1",
            items=[_item()],
            required_date=FUTURE,
        )
        assert (await service.get(r.id)).id == r.id
        assert (await service.get_by_pr_number(r.pr_number)).id == r.id
        assert len(await service.list_all()) == 1
        assert len(await service.list_by_requestor("u1")) == 1
        assert await service.count() == 1

    async def test_get_not_found(self, service: PurchaseRequisitionService) -> None:
        with pytest.raises(PurchaseRequisitionNotFoundError):
            await service.get("does-not-exist")


# ===========================================================================
# 5. Policy rules
# ===========================================================================


class TestDepartmentExistsRule:
    @pytest.fixture
    def repo(self) -> DepartmentRepository:
        repo = DepartmentRepository()
        dept = Department(name="IT")
        repo._repo._entities[dept.id] = dept  # type: ignore[attr-defined]
        self._dept_id = dept.id
        return repo

    def test_name_and_priority(self) -> None:
        assert DepartmentExistsRule().name == "department_exists"
        assert DepartmentExistsRule().priority == 60

    def test_missing_department_fails(self) -> None:
        intent = _make_requisition_intent(department_id="")
        result = DepartmentExistsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL

    def test_no_repo_skips(self) -> None:
        result = DepartmentExistsRule().evaluate(
            PolicyContext(intent=_make_requisition_intent(), configuration={})
        )
        assert result.status == RuleStatus.SKIPPED

    def test_non_requisition_intent_skipped(self) -> None:
        intent = _make_requisition_intent(intent_type="procurement.supplier.create")
        result = DepartmentExistsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED

    def test_missing_department_fails_with_repo(self, repo: DepartmentRepository) -> None:
        intent = _make_requisition_intent(department_id="nope")
        result = DepartmentExistsRule().evaluate(
            PolicyContext(intent=intent, configuration={"department_repo": repo})
        )
        assert result.status == RuleStatus.FAIL

    def test_existing_department_passes(self, repo: DepartmentRepository) -> None:
        intent = _make_requisition_intent(department_id=self._dept_id)
        result = DepartmentExistsRule().evaluate(
            PolicyContext(intent=intent, configuration={"department_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestWarehouseExistsRule:
    @pytest.fixture
    def repo(self) -> WarehouseRepository:
        repo = WarehouseRepository()
        wh = Warehouse(name="Main")
        repo._repo._entities[wh.id] = wh  # type: ignore[attr-defined]
        self._wh_id = wh.id
        return repo

    def test_name_and_priority(self) -> None:
        assert WarehouseExistsRule().name == "warehouse_exists"
        assert WarehouseExistsRule().priority == 61

    def test_missing_warehouse_fails(self) -> None:
        intent = _make_requisition_intent(warehouse_id="")
        result = WarehouseExistsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL

    def test_existing_warehouse_passes(self, repo: WarehouseRepository) -> None:
        intent = _make_requisition_intent(warehouse_id=self._wh_id)
        result = WarehouseExistsRule().evaluate(
            PolicyContext(intent=intent, configuration={"warehouse_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestProductExistsRule:
    class _Repo:
        def __init__(self) -> None:
            from app.core.repositories.base import InMemoryRepository

            self._repo = InMemoryRepository()
            self._repo._entities["prod-1"] = type("P", (), {"id": "prod-1"})()

    def test_name_and_priority(self) -> None:
        assert ProductExistsRule().name == "product_exists"
        assert ProductExistsRule().priority == 62

    def test_missing_product_id_fails(self) -> None:
        intent = _make_requisition_intent(items_payload=[{"quantity": 1, "unit": "ea"}])
        result = ProductExistsRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL

    def test_no_repo_skips(self) -> None:
        result = ProductExistsRule().evaluate(
            PolicyContext(intent=_make_requisition_intent(), configuration={})
        )
        assert result.status == RuleStatus.SKIPPED

    def test_missing_product_fails_with_repo(self) -> None:
        repo = self._Repo()
        intent = _make_requisition_intent(items_payload=[{"product_id": "missing"}])
        result = ProductExistsRule().evaluate(
            PolicyContext(intent=intent, configuration={"product_repo": repo})
        )
        assert result.status == RuleStatus.FAIL

    def test_existing_product_passes(self) -> None:
        repo = self._Repo()
        result = ProductExistsRule().evaluate(
            PolicyContext(intent=_make_requisition_intent(), configuration={"product_repo": repo})
        )
        assert result.status == RuleStatus.PASS


class TestPositiveQuantityRule:
    def test_name_and_priority(self) -> None:
        assert PositiveQuantityRule().name == "positive_quantity"
        assert PositiveQuantityRule().priority == 63

    def test_zero_quantity_fails(self) -> None:
        intent = _make_requisition_intent(items_payload=[{"product_id": "p1", "quantity": 0}])
        result = PositiveQuantityRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL

    def test_positive_quantity_passes(self) -> None:
        result = PositiveQuantityRule().evaluate(PolicyContext(intent=_make_requisition_intent()))
        assert result.status == RuleStatus.PASS

    def test_non_requisition_intent_skipped(self) -> None:
        intent = _make_requisition_intent(intent_type="procurement.supplier.create")
        result = PositiveQuantityRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.SKIPPED


class TestRequiredDateRule:
    def test_name_and_priority(self) -> None:
        assert RequiredDateRule().name == "required_date"
        assert RequiredDateRule().priority == 64

    def test_missing_date_fails(self) -> None:
        intent = _make_requisition_intent(required_date="")
        result = RequiredDateRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL

    def test_past_date_fails(self) -> None:
        past = (date.today() - timedelta(days=1)).isoformat()
        intent = _make_requisition_intent(required_date=past)
        result = RequiredDateRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL

    def test_future_date_passes(self) -> None:
        result = RequiredDateRule().evaluate(PolicyContext(intent=_make_requisition_intent()))
        assert result.status == RuleStatus.PASS


class TestRequisitionApprovalRequiredRule:
    def test_name_and_priority(self) -> None:
        assert RequisitionApprovalRequiredRule().name == "requisition_approval_required"
        assert RequisitionApprovalRequiredRule().priority == 70

    def test_submit_intent_warns(self) -> None:
        intent = _make_requisition_intent(
            intent_type="procurement.requisition.submit",
            items_payload=[{"product_id": "p1", "quantity": 1}],
        )
        intent.action_payload["requisition_id"] = "r-1"
        result = RequisitionApprovalRequiredRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.WARNING

    def test_submit_below_threshold_passes_when_disabled(self) -> None:
        intent = _make_requisition_intent(
            intent_type="procurement.requisition.submit",
            items_payload=[{"product_id": "p1", "quantity": 1}],
        )
        intent.action_payload.update({"requisition_id": "r-1", "total_amount": "10"})
        result = RequisitionApprovalRequiredRule().evaluate(
            PolicyContext(
                intent=intent,
                configuration={"always_require_approval": False, "approval_threshold": 5000.0},
            )
        )
        assert result.status == RuleStatus.PASS

    def test_submit_above_threshold_warns_when_disabled(self) -> None:
        intent = _make_requisition_intent(
            intent_type="procurement.requisition.submit",
            items_payload=[{"product_id": "p1", "quantity": 1}],
        )
        intent.action_payload.update({"requisition_id": "r-1", "total_amount": "10000"})
        result = RequisitionApprovalRequiredRule().evaluate(
            PolicyContext(
                intent=intent,
                configuration={"always_require_approval": False, "approval_threshold": 5000.0},
            )
        )
        assert result.status == RuleStatus.WARNING

    def test_missing_requisition_id_fails(self) -> None:
        intent = _make_requisition_intent(
            intent_type="procurement.requisition.submit",
            items_payload=[{"product_id": "p1", "quantity": 1}],
        )
        result = RequisitionApprovalRequiredRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.FAIL

    def test_non_submit_intent_skipped(self) -> None:
        result = RequisitionApprovalRequiredRule().evaluate(
            PolicyContext(intent=_make_requisition_intent())
        )
        assert result.status == RuleStatus.SKIPPED


# ===========================================================================
# 6. Domain events
# ===========================================================================


class TestRequisitionDomainEvents:
    @pytest.mark.parametrize(
        "event_class,event_type",
        [
            (ProcurementRequisitionCreateRequested, "procurement.requisition.create.requested"),
            (ProcurementRequisitionSubmitRequested, "procurement.requisition.submit.requested"),
            (ProcurementRequisitionCancelRequested, "procurement.requisition.cancel.requested"),
            (ProcurementRequisitionCreated, "procurement.requisition.created"),
            (ProcurementRequisitionUpdated, "procurement.requisition.updated"),
            (ProcurementRequisitionSubmitted, "procurement.requisition.submitted"),
            (ProcurementRequisitionApproved, "procurement.requisition.approved"),
            (ProcurementRequisitionRejected, "procurement.requisition.rejected"),
            (ProcurementRequisitionCancelled, "procurement.requisition.cancelled"),
            (ProcurementRequisitionCreateFailed, "procurement.requisition.create.failed"),
            (ProcurementRequisitionSubmitFailed, "procurement.requisition.submit.failed"),
            (ProcurementRequisitionCancelFailed, "procurement.requisition.cancel.failed"),
        ],
    )
    def test_event_type(self, event_class, event_type) -> None:
        assert issubclass(event_class, DomainEvent)
        assert event_class().event_type == event_type

    def test_created_fields(self) -> None:
        e = ProcurementRequisitionCreated(
            intent_id="i-1",
            requisition_id="r-1",
            pr_number="PR-1",
            requestor_id="u1",
            status="draft",
            total_amount=50.0,
        )
        assert e.pr_number == "PR-1"
        assert e.total_amount == 50.0

    def test_events_frozen(self) -> None:
        e = ProcurementRequisitionCreated()
        with pytest.raises(AttributeError):
            e.requisition_id = "other"  # type: ignore[misc]
