"""Unit tests for the RFQ domain foundation (Sprint 4.1 M3 Phase 1).

Covers:
- RFQ / RFQItem domain entities
- SupplierQuotation / SupplierQuotationItem domain entities
- RFQService (number generation, date/supplier validation, totals, comparison, selection)
- RFQRepository and SupplierQuotationRepository contracts
- RFQ domain events
"""

from __future__ import annotations

import re
from datetime import date, timedelta

import pytest

from app.capabilities.procurement.domain.exceptions import (
    DuplicateSupplierQuotationError,
    RFQValidationError,
    SupplierQuotationValidationError,
)
from app.capabilities.procurement.domain.rfq_entities import (
    RFQ,
    RFQItem,
    RFQStatus,
    SupplierQuotation,
    SupplierQuotationItem,
    SupplierQuotationStatus,
)
from app.capabilities.procurement.events.rfq_events import (
    RFQAwardedEvent,
    RFQClosedEvent,
    RFQCreatedEvent,
    RFQIssuedEvent,
    SupplierQuotationSubmittedEvent,
)
from app.capabilities.procurement.repositories.rfq_repo import RFQRepository
from app.capabilities.procurement.repositories.supplier_quotation_repo import (
    SupplierQuotationRepository,
)
from app.capabilities.procurement.services.rfq_service import RFQService
from app.core.events.domain import DomainEvent

FUTURE = (date.today() + timedelta(days=10)).isoformat()


def _rfq_item(
    product_id: str = "p1",
    quantity: float = 10.0,
    price: float = 5.0,
) -> RFQItem:
    return RFQItem(
        product_id=product_id,
        description="Widget",
        quantity=quantity,
        unit="ea",
        estimated_price=price,
    )


def _rfq(
    status: RFQStatus = RFQStatus.DRAFT,
    items: list[RFQItem] | None = None,
    purchase_requisition_id: str = "pr-1",
    rfq_number: str = "RFQ-20260101-0001",
) -> RFQ:
    return RFQ(
        rfq_number=rfq_number,
        purchase_requisition_id=purchase_requisition_id,
        title="RFQ for widgets",
        status=status,
        items=items if items is not None else [_rfq_item()],
    )


def _qtn_item(
    product_id: str = "p1",
    quoted_price: float = 4.0,
    discount: float = 10.0,
    tax: float = 5.0,
    quantity: float = 10.0,
) -> SupplierQuotationItem:
    return SupplierQuotationItem(
        product_id=product_id,
        quoted_price=quoted_price,
        discount=discount,
        tax=tax,
        quantity=quantity,
    )


def _quotation(
    rfq_id: str = "rfq-1",
    supplier_id: str = "sup-1",
    number: str = "QTN-1",
    items: list[SupplierQuotationItem] | None = None,
) -> SupplierQuotation:
    return SupplierQuotation(
        rfq_id=rfq_id,
        supplier_id=supplier_id,
        quotation_number=number,
        currency="USD",
        items=items if items is not None else [_qtn_item()],
    )


# ===========================================================================
# 1. RFQ domain entities
# ===========================================================================


class TestRFQItem:
    def test_line_total(self) -> None:
        item = _rfq_item(quantity=10.0, price=5.0)
        assert item.line_total == 50.0

    def test_to_dict(self) -> None:
        d = _rfq_item().to_dict()
        assert d["product_id"] == "p1"
        assert d["quantity"] == 10.0
        assert d["estimated_price"] == 5.0
        assert d["line_total"] == 50.0

    def test_from_dict(self) -> None:
        item = RFQItem.from_dict(
            {
                "product_id": "p9",
                "description": "Gadget",
                "quantity": 3,
                "unit": "box",
                "estimated_price": 20.0,
                "remarks": "urgent",
            }
        )
        assert item.product_id == "p9"
        assert item.quantity == 3.0
        assert item.estimated_price == 20.0
        assert item.remarks == "urgent"

    def test_equality_by_id(self) -> None:
        a = _rfq_item()
        b = _rfq_item()
        b.id = a.id
        assert a == b
        assert hash(a) == hash(b)


class TestRFQ:
    def test_default_status_is_draft(self) -> None:
        assert _rfq().status == RFQStatus.DRAFT
        assert _rfq().is_draft

    def test_status_helpers(self) -> None:
        assert _rfq(status=RFQStatus.ISSUED).is_issued
        assert _rfq(status=RFQStatus.OPEN).is_open
        assert _rfq(status=RFQStatus.CLOSED).is_closed
        assert _rfq(status=RFQStatus.UNDER_EVALUATION).is_under_evaluation
        assert _rfq(status=RFQStatus.AWARDED).is_awarded
        assert _rfq(status=RFQStatus.CANCELLED).is_cancelled

    def test_is_terminal(self) -> None:
        assert _rfq(status=RFQStatus.CLOSED).is_terminal
        assert _rfq(status=RFQStatus.AWARDED).is_terminal
        assert _rfq(status=RFQStatus.CANCELLED).is_terminal
        assert not _rfq().is_terminal

    def test_totals_and_item_count(self) -> None:
        r = _rfq(
            items=[
                _rfq_item(product_id="p1", quantity=2, price=10.0),
                _rfq_item(product_id="p2", quantity=1, price=100.0),
            ]
        )
        assert r.total_estimated_amount == 120.0
        assert r.item_count == 2

    def test_add_remove_set_items(self) -> None:
        r = _rfq(items=[_rfq_item()])
        added = _rfq_item(product_id="p2")
        r.add_item(added)
        assert r.item_count == 2
        assert r.remove_item(added.id)
        assert r.item_count == 1
        r.set_items([_rfq_item(product_id="p9")])
        assert r.item_count == 1
        assert r.items[0].product_id == "p9"

    def test_to_dict(self) -> None:
        r = _rfq()
        d = r.to_dict()
        assert d["rfq_number"] == "RFQ-20260101-0001"
        assert d["purchase_requisition_id"] == "pr-1"
        assert d["status"] == "draft"
        assert d["issue_date"] is None
        assert len(d["items"]) == 1
        assert d["total_estimated_amount"] == 50.0

    def test_equality_by_id(self) -> None:
        a = _rfq()
        b = _rfq()
        b.id = a.id
        assert a == b


# ===========================================================================
# 2. Supplier quotation domain entities
# ===========================================================================


class TestSupplierQuotationItem:
    def test_line_total(self) -> None:
        item = _qtn_item(quoted_price=4.0, quantity=10.0)
        assert item.line_total == 40.0

    def test_discount_tax_and_net_total(self) -> None:
        item = _qtn_item(quoted_price=4.0, discount=10.0, tax=5.0, quantity=10.0)
        assert item.line_total == 40.0
        assert item.discount_amount == 4.0
        assert item.tax_amount == 1.8
        assert item.net_total == 37.8

    def test_no_discount_no_tax(self) -> None:
        item = _qtn_item(quoted_price=4.0, discount=0.0, tax=0.0, quantity=10.0)
        assert item.discount_amount == 0.0
        assert item.tax_amount == 0.0
        assert item.net_total == 40.0

    def test_to_dict(self) -> None:
        d = _qtn_item().to_dict()
        assert d["quoted_price"] == 4.0
        assert d["discount"] == 10.0
        assert d["tax"] == 5.0
        assert d["net_total"] == 37.8

    def test_from_dict(self) -> None:
        item = SupplierQuotationItem.from_dict(
            {
                "product_id": "p7",
                "quoted_price": 8.0,
                "discount": 5.0,
                "tax": 2.0,
                "quantity": 5,
                "remarks": "bulk",
            }
        )
        assert item.product_id == "p7"
        assert item.quoted_price == 8.0
        assert item.quantity == 5.0


class TestSupplierQuotation:
    def test_default_status_is_submitted(self) -> None:
        assert _quotation().status == SupplierQuotationStatus.SUBMITTED
        assert _quotation().is_submitted

    def test_status_helpers(self) -> None:
        q = _quotation()
        q.status = SupplierQuotationStatus.UNDER_EVALUATION
        assert q.is_under_evaluation
        q.status = SupplierQuotationStatus.ACCEPTED
        assert q.is_accepted and q.is_terminal
        q.status = SupplierQuotationStatus.REJECTED
        assert q.is_rejected and q.is_terminal

    def test_subtotal_and_item_count(self) -> None:
        q = _quotation(
            items=[
                _qtn_item(product_id="p1", quoted_price=4.0, quantity=10.0),
                _qtn_item(product_id="p2", quoted_price=8.0, quantity=5.0),
            ]
        )
        assert q.subtotal == 80.0
        assert q.item_count == 2

    def test_add_remove_set_items(self) -> None:
        q = _quotation(items=[_qtn_item()])
        added = _qtn_item(product_id="p2")
        q.add_item(added)
        assert q.item_count == 2
        assert q.remove_item(added.id)
        assert q.item_count == 1
        q.set_items([_qtn_item(product_id="p9")])
        assert q.items[0].product_id == "p9"

    def test_to_dict(self) -> None:
        q = _quotation(number="QTN-20260101-0001", supplier_id="sup-1")
        d = q.to_dict()
        assert d["quotation_number"] == "QTN-20260101-0001"
        assert d["supplier_id"] == "sup-1"
        assert d["rfq_id"] == "rfq-1"
        assert d["status"] == "submitted"
        assert d["total_amount"] == 0.0
        assert d["item_count"] == 1

    def test_equality_by_id(self) -> None:
        a = _quotation()
        b = _quotation()
        b.id = a.id
        assert a == b


# ===========================================================================
# 3. RFQService
# ===========================================================================


@pytest.mark.asyncio
class TestRFQServiceNumbers:
    @pytest.fixture
    def service(self) -> RFQService:
        return RFQService()

    async def test_generate_rfq_number_format(self, service: RFQService) -> None:
        number = await service.generate_rfq_number()
        assert re.fullmatch(r"RFQ-\d{8}-\d{4}", number)

    async def test_generate_rfq_number_increments(self, service: RFQService) -> None:
        first = await service.generate_rfq_number()
        rfq = RFQ(rfq_number=first, title="t")
        await service.rfq_repo.add(rfq)
        second = await service.generate_rfq_number()
        assert second != first
        assert re.fullmatch(r"RFQ-\d{8}-\d{4}", second)

    async def test_generate_quotation_number_format(self, service: RFQService) -> None:
        number = await service.generate_quotation_number()
        assert re.fullmatch(r"QTN-\d{8}-\d{4}", number)

    async def test_generate_quotation_number_increments(self, service: RFQService) -> None:
        first = await service.generate_quotation_number()
        q = SupplierQuotation(rfq_id="rfq-1", quotation_number=first)
        await service.quotation_repo.add(q)
        second = await service.generate_quotation_number()
        assert second != first
        assert re.fullmatch(r"QTN-\d{8}-\d{4}", second)


class TestRFQServiceDates:
    def test_missing_issue_date_fails(self) -> None:
        with pytest.raises(RFQValidationError):
            RFQService().validate_rfq_dates(None, FUTURE)

    def test_missing_closing_date_fails(self) -> None:
        with pytest.raises(RFQValidationError):
            RFQService().validate_rfq_dates(FUTURE, None)

    def test_closing_before_issue_fails(self) -> None:
        issue = (date.today() + timedelta(days=10)).isoformat()
        closing = (date.today() + timedelta(days=5)).isoformat()
        with pytest.raises(RFQValidationError):
            RFQService().validate_rfq_dates(issue, closing)

    def test_invalid_date_format_fails(self) -> None:
        with pytest.raises(RFQValidationError):
            RFQService().validate_rfq_dates("not-a-date", FUTURE)

    def test_valid_dates_pass(self) -> None:
        issue = date.today() + timedelta(days=1)
        closing = date.today() + timedelta(days=10)
        RFQService().validate_rfq_dates(issue, closing)

    def test_same_day_issue_and_close_pass(self) -> None:
        day = date.today() + timedelta(days=1)
        RFQService().validate_rfq_dates(day, day)


@pytest.mark.asyncio
class TestRFQServiceSupplierUniqueness:
    @pytest.fixture
    def service(self) -> RFQService:
        return RFQService()

    async def test_duplicate_supplier_fails(self, service: RFQService) -> None:
        await service.quotation_repo.add(_quotation(rfq_id="rfq-1", supplier_id="sup-1"))
        with pytest.raises(DuplicateSupplierQuotationError):
            await service.validate_supplier_uniqueness("rfq-1", "sup-1")

    async def test_unique_supplier_passes(self, service: RFQService) -> None:
        await service.quotation_repo.add(_quotation(rfq_id="rfq-1", supplier_id="sup-1"))
        await service.validate_supplier_uniqueness("rfq-1", "sup-2")
        await service.validate_supplier_uniqueness("rfq-2", "sup-1")

    async def test_missing_ids_fail(self, service: RFQService) -> None:
        with pytest.raises(SupplierQuotationValidationError):
            await service.validate_supplier_uniqueness("", "sup-1")
        with pytest.raises(SupplierQuotationValidationError):
            await service.validate_supplier_uniqueness("rfq-1", "  ")


class TestRFQServiceCalculations:
    def test_calculate_quotation_totals(self) -> None:
        q = _quotation(items=[_qtn_item(quoted_price=4.0, discount=10.0, tax=5.0, quantity=10.0)])
        totals = RFQService.calculate_quotation_totals(q)
        assert totals == {
            "subtotal": 40.0,
            "total_discount": 4.0,
            "total_tax": 1.8,
            "total_amount": 37.8,
        }

    def test_calculate_empty_quotation(self) -> None:
        totals = RFQService.calculate_quotation_totals(_quotation(items=[]))
        assert totals["subtotal"] == 0.0
        assert totals["total_amount"] == 0.0

    def test_compare_quotations_sorted_with_ranks(self) -> None:
        q1 = _quotation(number="QTN-1", supplier_id="s1", items=[_qtn_item(quoted_price=4.0)])
        q2 = _quotation(number="QTN-2", supplier_id="s2", items=[_qtn_item(quoted_price=3.0)])
        q3 = _quotation(number="QTN-3", supplier_id="s3", items=[_qtn_item(quoted_price=5.0)])
        rows = RFQService().compare_quotations([q1, q2, q3])
        assert [row["supplier_id"] for row in rows] == ["s2", "s1", "s3"]
        assert [row["rank"] for row in rows] == [1, 2, 3]
        assert rows[0]["quotation_number"] == "QTN-2"
        assert rows[2]["total_amount"] == 47.25

    def test_compare_empty(self) -> None:
        assert RFQService().compare_quotations([]) == []

    def test_select_best_quotation(self) -> None:
        q1 = _quotation(number="QTN-1", supplier_id="s1", items=[_qtn_item(quoted_price=4.0)])
        q2 = _quotation(number="QTN-2", supplier_id="s2", items=[_qtn_item(quoted_price=3.0)])
        best = RFQService().select_best_quotation([q1, q2])
        assert best is q2

    def test_select_best_empty_returns_none(self) -> None:
        assert RFQService().select_best_quotation([]) is None

    def test_select_best_tie_breaks_by_delivery_days(self) -> None:
        q1 = _quotation(number="QTN-1", supplier_id="s1", items=[_qtn_item(quoted_price=3.0)])
        q1.delivery_days = 30
        q2 = _quotation(number="QTN-2", supplier_id="s2", items=[_qtn_item(quoted_price=3.0)])
        q2.delivery_days = 15
        best = RFQService().select_best_quotation([q1, q2])
        assert best is q2


# ===========================================================================
# 4. Repository contracts
# ===========================================================================


@pytest.mark.asyncio
class TestRFQRepository:
    @pytest.fixture
    def repo(self) -> RFQRepository:
        return RFQRepository()

    async def test_crud(self, repo: RFQRepository) -> None:
        rfq = _rfq()
        await repo.add(rfq)
        assert (await repo.get_by_id(rfq.id)).id == rfq.id
        assert await repo.exists(rfq.id)
        rfq.title = "Updated"
        await repo.update(rfq)
        assert (await repo.get_by_id(rfq.id)).title == "Updated"
        assert await repo.delete(rfq.id)
        assert not await repo.exists(rfq.id)

    async def test_get_by_rfq_number_and_exists(self, repo: RFQRepository) -> None:
        rfq = _rfq(rfq_number="RFQ-00000001-0001")
        await repo.add(rfq)
        assert (await repo.get_by_rfq_number("RFQ-00000001-0001")).id == rfq.id
        assert await repo.rfq_number_exists("RFQ-00000001-0001")
        assert await repo.rfq_number_exists("RFQ-00000001-0001", exclude_id=rfq.id) is False

    async def test_get_by_status_and_list_open(self, repo: RFQRepository) -> None:
        await repo.add(_rfq(status=RFQStatus.DRAFT))
        await repo.add(_rfq(status=RFQStatus.ISSUED))
        await repo.add(_rfq(status=RFQStatus.OPEN))
        await repo.add(_rfq(status=RFQStatus.CLOSED))
        assert len(await repo.get_by_status(RFQStatus.ISSUED)) == 1
        assert len(await repo.list_open()) == 2

    async def test_get_by_purchase_requisition_id(self, repo: RFQRepository) -> None:
        await repo.add(_rfq(purchase_requisition_id="pr-1"))
        await repo.add(_rfq(purchase_requisition_id="pr-2"))
        assert len(await repo.get_by_purchase_requisition_id("pr-1")) == 1
        assert len(await repo.list_all()) == 2
        assert await repo.count() == 2

    async def test_get_by_id_missing_returns_none(self, repo: RFQRepository) -> None:
        assert await repo.get_by_id("missing") is None


@pytest.mark.asyncio
class TestSupplierQuotationRepository:
    @pytest.fixture
    def repo(self) -> SupplierQuotationRepository:
        return SupplierQuotationRepository()

    async def test_crud(self, repo: SupplierQuotationRepository) -> None:
        q = _quotation()
        await repo.add(q)
        assert (await repo.get_by_id(q.id)).id == q.id
        assert await repo.exists(q.id)
        q.payment_terms = "net_30"
        await repo.update(q)
        assert (await repo.get_by_id(q.id)).payment_terms == "net_30"
        assert await repo.delete(q.id)
        assert not await repo.exists(q.id)

    async def test_get_by_quotation_number_and_exists(self, repo: SupplierQuotationRepository) -> None:
        q = _quotation(number="QTN-00000001-0001")
        await repo.add(q)
        assert (await repo.get_by_quotation_number("QTN-00000001-0001")).id == q.id
        assert await repo.quotation_number_exists("QTN-00000001-0001")
        assert await repo.quotation_number_exists("QTN-00000001-0001", exclude_id=q.id) is False

    async def test_get_by_rfq_and_supplier(self, repo: SupplierQuotationRepository) -> None:
        await repo.add(_quotation(rfq_id="rfq-1", supplier_id="s1", number="QTN-1"))
        await repo.add(_quotation(rfq_id="rfq-1", supplier_id="s2", number="QTN-2"))
        await repo.add(_quotation(rfq_id="rfq-2", supplier_id="s1", number="QTN-3"))
        assert len(await repo.get_by_rfq("rfq-1")) == 2
        assert len(await repo.get_by_supplier("s1")) == 2
        assert (await repo.get_by_rfq_and_supplier("rfq-1", "s1")).quotation_number == "QTN-1"
        assert await repo.get_by_rfq_and_supplier("rfq-1", "s9") is None

    async def test_get_by_status_and_list_all(self, repo: SupplierQuotationRepository) -> None:
        await repo.add(_quotation(number="QTN-1"))
        accepted = _quotation(number="QTN-2")
        accepted.status = SupplierQuotationStatus.ACCEPTED
        await repo.add(accepted)
        assert len(await repo.get_by_status(SupplierQuotationStatus.SUBMITTED)) == 1
        assert len(await repo.list_all()) == 2
        assert await repo.count() == 2


# ===========================================================================
# 5. Domain events
# ===========================================================================


class TestRFQDomainEvents:
    @pytest.mark.parametrize(
        "event_class,event_type",
        [
            (RFQCreatedEvent, "procurement.rfq.created"),
            (RFQIssuedEvent, "procurement.rfq.issued"),
            (SupplierQuotationSubmittedEvent, "procurement.supplier_quotation.submitted"),
            (RFQClosedEvent, "procurement.rfq.closed"),
            (RFQAwardedEvent, "procurement.rfq.awarded"),
        ],
    )
    def test_event_type(self, event_class, event_type) -> None:
        assert issubclass(event_class, DomainEvent)
        assert event_class().event_type == event_type

    def test_created_event_fields(self) -> None:
        e = RFQCreatedEvent(
            rfq_id="rfq-1",
            rfq_number="RFQ-1",
            title="Widgets",
            purchase_requisition_id="pr-1",
            status="draft",
        )
        assert e.rfq_number == "RFQ-1"
        assert e.title == "Widgets"
        assert e.purchase_requisition_id == "pr-1"

    def test_awarded_event_fields(self) -> None:
        e = RFQAwardedEvent(
            rfq_id="rfq-1",
            rfq_number="RFQ-1",
            quotation_id="qtn-1",
            supplier_id="s1",
            total_amount=37.8,
            status="awarded",
        )
        assert e.quotation_id == "qtn-1"
        assert e.supplier_id == "s1"
        assert e.total_amount == 37.8

    def test_events_frozen(self) -> None:
        e = RFQCreatedEvent()
        with pytest.raises(AttributeError):
            e.rfq_id = "other"  # type: ignore[misc]
