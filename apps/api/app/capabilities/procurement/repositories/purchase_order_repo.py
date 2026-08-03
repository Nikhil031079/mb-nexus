"""Purchase order repository.

Repository interface for PurchaseOrder aggregate roots backed by an
in-memory store. Contains no business logic — only persistence and query
operations. A PostgreSQL implementation replaces the backing store in a
future sprint without changing this contract.
"""

from __future__ import annotations

from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderStatus,
)
from app.core.repositories.base import InMemoryRepository, Repository


class PurchaseOrderRepository(Repository[PurchaseOrder]):
    """Repository for PurchaseOrder entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[PurchaseOrder] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> PurchaseOrder | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: PurchaseOrder) -> PurchaseOrder:
        return await self._repo.add(entity)

    async def update(self, entity: PurchaseOrder) -> PurchaseOrder:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_po_number(self, po_number: str) -> PurchaseOrder | None:
        """Find a purchase order by its PO number."""
        page = await self._repo.list()
        for po in page.items:
            if po.po_number == po_number:
                return po
        return None

    async def po_number_exists(self, po_number: str, exclude_id: str = "") -> bool:
        """Check if a PO number already exists (optionally excluding a purchase order)."""
        existing = await self.get_by_po_number(po_number)
        if existing is None:
            return False
        return existing.id != exclude_id

    async def by_supplier(self, supplier_id: str) -> list[PurchaseOrder]:
        """Get all purchase orders raised for a supplier."""
        page = await self._repo.list()
        return [po for po in page.items if po.supplier_id == supplier_id]

    async def by_status(self, status: PurchaseOrderStatus) -> list[PurchaseOrder]:
        """Get all purchase orders with the given status."""
        page = await self._repo.list()
        return [po for po in page.items if po.status == status]

    async def search(self, query: str) -> list[PurchaseOrder]:
        """Search purchase orders by free-text query.

        Matches the PO number, supplier ID, purchase requisition ID, RFQ
        ID, quotation ID, and line item descriptions (case-insensitive).
        """
        term = query.strip().lower()
        if not term:
            return await self.list_all()
        page = await self._repo.list()
        return [
            po
            for po in page.items
            if term in po.po_number.lower()
            or term in po.supplier_id.lower()
            or term in po.purchase_requisition_id.lower()
            or term in po.rfq_id.lower()
            or term in po.quotation_id.lower()
            or any(term in item.description.lower() for item in po.items)
        ]

    async def list_all(self) -> list[PurchaseOrder]:
        """List all purchase orders."""
        page = await self._repo.list()
        return list(page.items)
