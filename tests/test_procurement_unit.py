"""Unit tests for the Procurement capability (Sprint 4.1 M1).

Covers domain entities, exceptions, validators, repository, and service.
"""

from __future__ import annotations

import pytest

from app.capabilities.procurement.domain.entities import (
    Supplier,
    SupplierCategory,
    SupplierStatus,
)
from app.capabilities.procurement.domain.events import (
    ProcurementEvent,
    SupplierActivated,
    SupplierBlacklisted,
    SupplierCreated,
    SupplierDeactivated,
    SupplierDeleted,
    SupplierUpdated,
)
from app.capabilities.procurement.domain.exceptions import (
    DuplicateSupplierError,
    ProcurementError,
    SupplierError,
    SupplierNotFoundError,
    SupplierValidationError,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.services.supplier_service import SupplierService
from app.capabilities.procurement.validators.supplier_validators import SupplierValidator
from app.core.exceptions import MBNexusError

# ===========================================================================
# 1. Entities
# ===========================================================================


class TestSupplierEntity:
    def test_defaults(self):
        supplier = Supplier(company_name="  Acme Corp  ")
        assert supplier.company_name == "Acme Corp"
        assert supplier.legal_name == "Acme Corp"
        assert supplier.status == SupplierStatus.PENDING_APPROVAL
        assert supplier.category == SupplierCategory.PRODUCT
        assert supplier.currency == "USD"
        assert supplier.payment_terms == "net_30"
        assert supplier.credit_limit == 0.0
        assert supplier.tags == []
        assert supplier.metadata == {}
        assert supplier.id != ""
        assert supplier.is_active is False

    def test_full_constructor(self):
        supplier = Supplier(
            company_name="Acme",
            legal_name="Acme Legal",
            contact_name="Jane",
            email="jane@acme.com",
            tags=["premium"],
            metadata={"region": "north"},
            status=SupplierStatus.ACTIVE,
            category=SupplierCategory.RAW_MATERIAL,
        )
        assert supplier.legal_name == "Acme Legal"
        assert supplier.tags == ["premium"]
        assert supplier.metadata == {"region": "north"}
        assert supplier.is_active is True

    def test_lifecycle_transitions(self):
        supplier = Supplier(company_name="Acme")
        supplier.mark_pending()
        assert supplier.status == SupplierStatus.PENDING_APPROVAL
        supplier.activate()
        assert supplier.status == SupplierStatus.ACTIVE
        supplier.deactivate()
        assert supplier.status == SupplierStatus.INACTIVE
        supplier.blacklist()
        assert supplier.status == SupplierStatus.BLACKLISTED

    def test_equality_and_hash(self):
        a = Supplier(company_name="Acme", id="s1")
        b = Supplier(company_name="Other", id="s1")
        assert a == b
        assert hash(a) == hash(b)
        c = Supplier(company_name="Acme")
        assert a != c

    def test_repr(self):
        supplier = Supplier(company_name="Acme", id="s1")
        assert "Acme" in repr(supplier)


# ===========================================================================
# 2. Exceptions
# ===========================================================================


class TestProcurementExceptions:
    def test_hierarchy(self):
        assert issubclass(ProcurementError, MBNexusError)
        assert issubclass(SupplierError, ProcurementError)
        assert issubclass(DuplicateSupplierError, SupplierError)
        assert issubclass(SupplierNotFoundError, SupplierError)
        assert issubclass(SupplierValidationError, SupplierError)


# ===========================================================================
# 3. Validators
# ===========================================================================


class TestSupplierValidator:
    def test_company_name_required(self):
        with pytest.raises(SupplierValidationError):
            SupplierValidator.validate_company_name("")
        with pytest.raises(SupplierValidationError):
            SupplierValidator.validate_company_name("   ")

    def test_email_validation(self):
        SupplierValidator.validate_email("")
        SupplierValidator.validate_email("jane@acme.com")
        with pytest.raises(SupplierValidationError):
            SupplierValidator.validate_email("not-an-email")

    def test_payment_terms_validation(self):
        SupplierValidator.validate_payment_terms("")
        SupplierValidator.validate_payment_terms("net_90")
        with pytest.raises(SupplierValidationError):
            SupplierValidator.validate_payment_terms("cash_only")

    def test_credit_limit_validation(self):
        SupplierValidator.validate_credit_limit(0.0)
        SupplierValidator.validate_credit_limit(1000.0)
        with pytest.raises(SupplierValidationError):
            SupplierValidator.validate_credit_limit(-1.0)

    def test_lead_time_validation(self):
        SupplierValidator.validate_lead_time_days(0)
        with pytest.raises(SupplierValidationError):
            SupplierValidator.validate_lead_time_days(-5)

    def test_validate_supplier_data(self):
        SupplierValidator.validate_supplier_data(
            company_name="Acme",
            email="jane@acme.com",
            payment_terms="net_30",
            credit_limit=100.0,
            lead_time_days=7,
        )
        with pytest.raises(SupplierValidationError):
            SupplierValidator.validate_supplier_data(company_name="")


# ===========================================================================
# 4. Repository
# ===========================================================================


class TestSupplierRepository:
    @pytest.mark.asyncio
    async def test_crud(self):
        repo = SupplierRepository()
        supplier = Supplier(company_name="Acme")
        await repo.add(supplier)

        fetched = await repo.get_by_id(supplier.id)
        assert fetched == supplier
        assert await repo.exists(supplier.id) is True
        assert await repo.count() == 1

        assert await repo.delete(supplier.id) is True
        assert await repo.delete(supplier.id) is False
        assert await repo.get_by_id(supplier.id) is None

    @pytest.mark.asyncio
    async def test_get_by_company_name_case_insensitive(self):
        repo = SupplierRepository()
        await repo.add(Supplier(company_name="Acme Corp"))
        found = await repo.get_by_company_name("acme corp")
        assert found is not None
        assert found.company_name == "Acme Corp"

    @pytest.mark.asyncio
    async def test_company_name_exists_with_exclude(self):
        repo = SupplierRepository()
        existing = await repo.add(Supplier(company_name="Acme"))
        assert await repo.company_name_exists("acme") is True
        assert await repo.company_name_exists("acme", existing.id) is False
        assert await repo.company_name_exists("Other") is False

    @pytest.mark.asyncio
    async def test_get_by_status_and_active(self):
        repo = SupplierRepository()
        active = await repo.add(
            Supplier(company_name="Active Co", status=SupplierStatus.ACTIVE)
        )
        await repo.add(Supplier(company_name="Pending Co"))
        await repo.add(
            Supplier(company_name="Black Co", status=SupplierStatus.BLACKLISTED)
        )

        actives = await repo.get_active()
        assert [s.id for s in actives] == [active.id]

        pending = await repo.get_by_status(SupplierStatus.PENDING_APPROVAL)
        assert [s.company_name for s in pending] == ["Pending Co"]


# ===========================================================================
# 5. SupplierService
# ===========================================================================


class TestSupplierService:
    @pytest.mark.asyncio
    async def test_create_supplier(self):
        svc = SupplierService()
        supplier = await svc.create(
            company_name="Acme Corp",
            email="info@acme.com",
            payment_terms="net_60",
            credit_limit=5000.0,
        )
        assert supplier.id != ""
        assert supplier.company_name == "Acme Corp"
        assert supplier.email == "info@acme.com"
        assert supplier.payment_terms == "net_60"
        assert supplier.credit_limit == 5000.0
        assert supplier.status == SupplierStatus.PENDING_APPROVAL
        assert await svc.count() == 1

    @pytest.mark.asyncio
    async def test_create_duplicate_raises(self):
        svc = SupplierService()
        await svc.create(company_name="Acme Corp")
        with pytest.raises(DuplicateSupplierError):
            await svc.create(company_name="acme corp")

    @pytest.mark.asyncio
    async def test_create_invalid_data_raises(self):
        svc = SupplierService()
        with pytest.raises(SupplierValidationError):
            await svc.create(company_name="Bad Email", email="nope")
        with pytest.raises(SupplierValidationError):
            await svc.create(company_name="Neg Credit", credit_limit=-1.0)

    @pytest.mark.asyncio
    async def test_get_missing_raises(self):
        svc = SupplierService()
        with pytest.raises(SupplierNotFoundError):
            await svc.get("nonexistent")

    @pytest.mark.asyncio
    async def test_update_supplier(self):
        svc = SupplierService()
        supplier = await svc.create(company_name="Acme", email="a@acme.com")
        updated = await svc.update(
            supplier.id,
            company_name="Acme Inc",
            email="b@acme.com",
            credit_limit=10000.0,
        )
        assert updated.company_name == "Acme Inc"
        assert updated.email == "b@acme.com"
        assert updated.credit_limit == 10000.0

    @pytest.mark.asyncio
    async def test_update_to_duplicate_raises(self):
        svc = SupplierService()
        a = await svc.create(company_name="Acme")
        await svc.create(company_name="Beta")
        with pytest.raises(DuplicateSupplierError):
            await svc.update(a.id, company_name="beta")

    @pytest.mark.asyncio
    async def test_update_invalid_email_raises(self):
        svc = SupplierService()
        supplier = await svc.create(company_name="Acme")
        with pytest.raises(SupplierValidationError):
            await svc.update(supplier.id, email="bad")

    @pytest.mark.asyncio
    async def test_delete(self):
        svc = SupplierService()
        supplier = await svc.create(company_name="Acme")
        assert await svc.delete(supplier.id) is True
        with pytest.raises(SupplierNotFoundError):
            await svc.delete(supplier.id)

    @pytest.mark.asyncio
    async def test_lifecycle_methods(self):
        svc = SupplierService()
        supplier = await svc.create(company_name="Acme")
        assert (await svc.activate(supplier.id)).status == SupplierStatus.ACTIVE
        assert (await svc.deactivate(supplier.id)).status == SupplierStatus.INACTIVE
        assert (await svc.blacklist(supplier.id)).status == SupplierStatus.BLACKLISTED
        assert (await svc.mark_pending(supplier.id)).status == SupplierStatus.PENDING_APPROVAL

    @pytest.mark.asyncio
    async def test_list_and_filters(self):
        svc = SupplierService()
        await svc.create(company_name="Acme")
        active = await svc.create(company_name="Beta", status=SupplierStatus.ACTIVE)
        assert len(await svc.list_all()) == 2
        assert [s.id for s in await svc.get_active()] == [active.id]
        assert len(await svc.list_by_status(SupplierStatus.PENDING_APPROVAL)) == 1

    @pytest.mark.asyncio
    async def test_build_event(self):
        svc = SupplierService()
        supplier = Supplier(company_name="Acme")
        event = svc.build_event(
            "procurement.supplier_created", supplier, data={"company_name": "Acme"}
        )
        assert isinstance(event, SupplierCreated)
        assert isinstance(event, ProcurementEvent)
        assert event.event_type == "procurement.supplier_created"
        assert event.entity_type == "supplier"
        assert event.entity_id == supplier.id

        assert isinstance(
            svc.build_event("procurement.supplier_updated", supplier), SupplierUpdated
        )
        assert isinstance(
            svc.build_event("procurement.supplier_deleted", supplier), SupplierDeleted
        )
        assert isinstance(
            svc.build_event("procurement.supplier_activated", supplier), SupplierActivated
        )
        assert isinstance(
            svc.build_event("procurement.supplier_deactivated", supplier),
            SupplierDeactivated,
        )
        assert isinstance(
            svc.build_event("procurement.supplier_blacklisted", supplier),
            SupplierBlacklisted,
        )
