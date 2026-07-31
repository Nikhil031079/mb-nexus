"""Supplier quotation repository.

Repository interface for SupplierQuotation aggregate roots backed by an
in-memory store. Contains no business logic — only persistence and query
operations. A PostgreSQL implementation replaces the backing store in a
future sprint without changing this contract.
"""

from __future__ import annotations

from app.capabilities.procurement.domain.rfq_entities import (
    SupplierQuotation,
    SupplierQuotationStatus,
)
from app.core.repositories.base import InMemoryRepository, Repository


class SupplierQuotationRepository(Repository[SupplierQuotation]):
    """Repository for SupplierQuotation entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[SupplierQuotation] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> SupplierQuotation | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: SupplierQuotation) -> SupplierQuotation:
        return await self._repo.add(entity)

    async def update(self, entity: SupplierQuotation) -> SupplierQuotation:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_quotation_number(self, quotation_number: str) -> SupplierQuotation | None:
        """Find a quotation by its quotation number."""
        page = await self._repo.list()
        for quotation in page.items:
            if quotation.quotation_number == quotation_number:
                return quotation
        return None

    async def quotation_number_exists(self, quotation_number: str, exclude_id: str = "") -> bool:
        """Check if a quotation number already exists (optionally excluding a quotation)."""
        existing = await self.get_by_quotation_number(quotation_number)
        if existing is None:
            return False
        return existing.id != exclude_id

    async def get_by_rfq(self, rfq_id: str) -> list[SupplierQuotation]:
        """Get all quotations submitted for an RFQ."""
        page = await self._repo.list()
        return [q for q in page.items if q.rfq_id == rfq_id]

    async def get_by_supplier(self, supplier_id: str) -> list[SupplierQuotation]:
        """Get all quotations submitted by a supplier."""
        page = await self._repo.list()
        return [q for q in page.items if q.supplier_id == supplier_id]

    async def get_by_status(
        self,
        status: SupplierQuotationStatus,
    ) -> list[SupplierQuotation]:
        """Get all quotations with the given status."""
        page = await self._repo.list()
        return [q for q in page.items if q.status == status]

    async def get_by_rfq_and_supplier(
        self,
        rfq_id: str,
        supplier_id: str,
    ) -> SupplierQuotation | None:
        """Find a quotation for an RFQ from a specific supplier."""
        page = await self._repo.list()
        for q in page.items:
            if q.rfq_id == rfq_id and q.supplier_id == supplier_id:
                return q
        return None

    async def list_all(self) -> list[SupplierQuotation]:
        """List all quotations."""
        page = await self._repo.list()
        return list(page.items)
