"""Supplier management service for the Procurement capability."""

from __future__ import annotations

from datetime import UTC, datetime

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
    SupplierNotFoundError,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.validators.supplier_validators import SupplierValidator


class SupplierService:
    """Manages supplier CRUD and lifecycle transitions."""

    def __init__(self, supplier_repo: SupplierRepository | None = None) -> None:
        self._repo = supplier_repo or SupplierRepository()

    @property
    def repository(self) -> SupplierRepository:
        """Access the underlying supplier repository."""
        return self._repo

    async def create(
        self,
        company_name: str,
        legal_name: str = "",
        contact_name: str = "",
        email: str = "",
        phone: str = "",
        website: str = "",
        gst_number: str = "",
        tax_id: str = "",
        address: str = "",
        city: str = "",
        state: str = "",
        country: str = "",
        postal_code: str = "",
        currency: str = "USD",
        payment_terms: str = "net_30",
        credit_limit: float = 0.0,
        lead_time_days: int = 0,
        category: SupplierCategory = SupplierCategory.PRODUCT,
        status: SupplierStatus | None = None,
        is_certified: bool = False,
        notes: str = "",
        tags: list[str] | None = None,
        metadata: dict[str, str] | None = None,
    ) -> Supplier:
        """Create a new supplier.

        Raises:
            DuplicateSupplierError: If a supplier with this company name exists.
            SupplierValidationError: If supplier data fails validation.
        """
        SupplierValidator.validate_supplier_data(
            company_name=company_name,
            email=email,
            payment_terms=payment_terms,
            credit_limit=credit_limit,
            lead_time_days=lead_time_days,
        )
        if await self._repo.company_name_exists(company_name):
            raise DuplicateSupplierError(
                f"Supplier '{company_name}' already exists"
            )
        supplier = Supplier(
            company_name=company_name,
            legal_name=legal_name,
            contact_name=contact_name,
            email=email,
            phone=phone,
            website=website,
            gst_number=gst_number,
            tax_id=tax_id,
            address=address,
            city=city,
            state=state,
            country=country,
            postal_code=postal_code,
            currency=currency,
            payment_terms=payment_terms,
            credit_limit=credit_limit,
            lead_time_days=lead_time_days,
            category=category,
            status=status or SupplierStatus.PENDING_APPROVAL,
            is_certified=is_certified,
            notes=notes,
            tags=tags,
            metadata=metadata,
        )
        await self._repo.add(supplier)
        return supplier

    async def get(self, supplier_id: str) -> Supplier:
        """Get a supplier by ID.

        Raises:
            SupplierNotFoundError: If the supplier does not exist.
        """
        sup = await self._repo.get_by_id(supplier_id)
        if sup is None:
            raise SupplierNotFoundError(f"Supplier '{supplier_id}' not found")
        return sup

    async def get_by_company_name(self, name: str) -> Supplier | None:
        """Find a supplier by company name."""
        return await self._repo.get_by_company_name(name)

    async def update(
        self,
        supplier_id: str,
        *,
        company_name: str | None = None,
        legal_name: str | None = None,
        contact_name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        website: str | None = None,
        gst_number: str | None = None,
        tax_id: str | None = None,
        address: str | None = None,
        city: str | None = None,
        state: str | None = None,
        country: str | None = None,
        postal_code: str | None = None,
        currency: str | None = None,
        payment_terms: str | None = None,
        credit_limit: float | None = None,
        lead_time_days: int | None = None,
        category: SupplierCategory | None = None,
        is_certified: bool | None = None,
        notes: str | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, str] | None = None,
    ) -> Supplier:
        """Update supplier fields. ``None`` fields are left unchanged.

        Raises:
            SupplierNotFoundError: If the supplier does not exist.
            DuplicateSupplierError: If the new company name is already taken.
            SupplierValidationError: If any updated field fails validation.
        """
        supplier = await self.get(supplier_id)
        if company_name is not None:
            SupplierValidator.validate_company_name(company_name)
            if await self._repo.company_name_exists(company_name, supplier_id):
                raise DuplicateSupplierError(
                    f"Supplier '{company_name}' already exists"
                )
            supplier.company_name = company_name.strip()
        if legal_name is not None:
            supplier.legal_name = legal_name.strip()
        if contact_name is not None:
            supplier.contact_name = contact_name
        if email is not None:
            SupplierValidator.validate_email(email)
            supplier.email = email
        if phone is not None:
            supplier.phone = phone
        if website is not None:
            supplier.website = website
        if gst_number is not None:
            supplier.gst_number = gst_number.strip()
        if tax_id is not None:
            supplier.tax_id = tax_id.strip()
        if address is not None:
            supplier.address = address
        if city is not None:
            supplier.city = city
        if state is not None:
            supplier.state = state
        if country is not None:
            supplier.country = country
        if postal_code is not None:
            supplier.postal_code = postal_code
        if currency is not None:
            supplier.currency = currency
        if payment_terms is not None:
            SupplierValidator.validate_payment_terms(payment_terms)
            supplier.payment_terms = payment_terms
        if credit_limit is not None:
            SupplierValidator.validate_credit_limit(credit_limit)
            supplier.credit_limit = credit_limit
        if lead_time_days is not None:
            SupplierValidator.validate_lead_time_days(lead_time_days)
            supplier.lead_time_days = lead_time_days
        if category is not None:
            supplier.category = category
        if is_certified is not None:
            supplier.is_certified = is_certified
        if notes is not None:
            supplier.notes = notes
        if tags is not None:
            supplier.tags = list(tags)
        if metadata is not None:
            supplier.metadata = dict(metadata)
        supplier.updated_at = datetime.now(UTC)
        await self._repo.update(supplier)
        return supplier

    async def delete(self, supplier_id: str) -> bool:
        """Delete a supplier.

        Raises:
            SupplierNotFoundError: If the supplier does not exist.
        """
        await self.get(supplier_id)
        return await self._repo.delete(supplier_id)

    async def list_all(self) -> list[Supplier]:
        """List all suppliers."""
        page = await self._repo.list()
        return list(page.items)

    async def count(self) -> int:
        """Count all suppliers."""
        return await self._repo.count()

    async def get_active(self) -> list[Supplier]:
        """List all active suppliers."""
        return await self._repo.get_active()

    async def list_by_status(self, status: SupplierStatus) -> list[Supplier]:
        """List suppliers with the given status."""
        return await self._repo.get_by_status(status)

    async def activate(self, supplier_id: str) -> Supplier:
        """Activate a supplier."""
        supplier = await self.get(supplier_id)
        supplier.activate()
        await self._repo.update(supplier)
        return supplier

    async def deactivate(self, supplier_id: str) -> Supplier:
        """Deactivate a supplier."""
        supplier = await self.get(supplier_id)
        supplier.deactivate()
        await self._repo.update(supplier)
        return supplier

    async def blacklist(self, supplier_id: str) -> Supplier:
        """Blacklist a supplier."""
        supplier = await self.get(supplier_id)
        supplier.blacklist()
        await self._repo.update(supplier)
        return supplier

    async def mark_pending(self, supplier_id: str) -> Supplier:
        """Mark a supplier as pending approval."""
        supplier = await self.get(supplier_id)
        supplier.mark_pending()
        await self._repo.update(supplier)
        return supplier

    def build_event(
        self, event_type: str, supplier: Supplier, data: dict | None = None
    ) -> ProcurementEvent:
        """Build a procurement domain event for a supplier state change."""
        cls_map = {
            "procurement.supplier_created": SupplierCreated,
            "procurement.supplier_updated": SupplierUpdated,
            "procurement.supplier_deleted": SupplierDeleted,
            "procurement.supplier_activated": SupplierActivated,
            "procurement.supplier_deactivated": SupplierDeactivated,
            "procurement.supplier_blacklisted": SupplierBlacklisted,
        }
        cls = cls_map.get(event_type, SupplierCreated)
        return cls(
            entity_type="supplier",
            entity_id=supplier.id,
            data=data or {},
        )
