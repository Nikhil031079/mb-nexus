"""Supplier management service."""

from __future__ import annotations

from app.capabilities.inventory.domain.entities import Supplier
from app.capabilities.inventory.domain.events import (
    InventoryEvent,
    SupplierCreated,
    SupplierDeleted,
    SupplierUpdated,
)
from app.capabilities.inventory.domain.exceptions import DuplicateSupplierError
from app.capabilities.inventory.repositories.supplier_repo import SupplierRepository


class SupplierService:
    """Manages supplier CRUD."""

    def __init__(self, supplier_repo: SupplierRepository) -> None:
        self._repo = supplier_repo

    async def create(
        self,
        company_name: str,
        contact_name: str = "",
        phone: str = "",
        email: str = "",
        gst_number: str = "",
        address: str = "",
    ) -> Supplier:
        if await self._repo.company_name_exists(company_name):
            raise DuplicateSupplierError(
                f"Supplier '{company_name}' already exists"
            )
        supplier = Supplier(
            company_name=company_name,
            contact_name=contact_name,
            phone=phone,
            email=email,
            gst_number=gst_number,
            address=address,
        )
        await self._repo.add(supplier)
        return supplier

    async def get(self, supplier_id: str) -> Supplier:
        sup = await self._repo.get_by_id(supplier_id)
        if sup is None:
            from app.core.exceptions import NotFoundError
            raise NotFoundError(f"Supplier '{supplier_id}' not found")
        return sup

    async def update(
        self,
        supplier_id: str,
        company_name: str | None = None,
        contact_name: str | None = None,
        phone: str | None = None,
        email: str | None = None,
        gst_number: str | None = None,
        address: str | None = None,
    ) -> Supplier:
        supplier = await self.get(supplier_id)
        if company_name is not None:
            if await self._repo.company_name_exists(company_name, supplier_id):
                raise DuplicateSupplierError(
                    f"Supplier '{company_name}' already exists"
                )
            supplier.company_name = company_name
        if contact_name is not None:
            supplier.contact_name = contact_name
        if phone is not None:
            supplier.phone = phone
        if email is not None:
            supplier.email = email
        if gst_number is not None:
            supplier.gst_number = gst_number
        if address is not None:
            supplier.address = address
        from datetime import UTC, datetime
        supplier.updated_at = datetime.now(UTC)
        await self._repo.update(supplier)
        return supplier

    async def delete(self, supplier_id: str) -> bool:
        await self.get(supplier_id)
        return await self._repo.delete(supplier_id)

    async def list_all(self) -> list[Supplier]:
        page = await self._repo.list()
        return list(page.items)

    async def get_active(self) -> list[Supplier]:
        return await self._repo.get_active()

    async def deactivate(self, supplier_id: str) -> Supplier:
        supplier = await self.get(supplier_id)
        supplier.deactivate()
        await self._repo.update(supplier)
        return supplier

    async def activate(self, supplier_id: str) -> Supplier:
        supplier = await self.get(supplier_id)
        supplier.activate()
        await self._repo.update(supplier)
        return supplier

    def build_event(
        self, event_type: str, supplier: Supplier, data: dict | None = None
    ) -> InventoryEvent:
        cls_map = {
            "inventory.supplier_created": SupplierCreated,
            "inventory.supplier_updated": SupplierUpdated,
            "inventory.supplier_deleted": SupplierDeleted,
        }
        cls = cls_map.get(event_type, SupplierCreated)
        return cls(
            entity_type="supplier",
            entity_id=supplier.id,
            data=data or {},
        )
