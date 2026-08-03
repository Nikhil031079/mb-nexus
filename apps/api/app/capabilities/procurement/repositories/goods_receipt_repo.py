"""Goods receipt repository.

Repository interface for GoodsReceipt aggregate roots backed by an
in-memory store. Contains no business logic — only persistence and query
operations. A PostgreSQL implementation replaces the backing store in a
future sprint without changing this contract.
"""

from __future__ import annotations

from app.capabilities.procurement.domain.goods_receipt import (
    GoodsReceipt,
    GoodsReceiptStatus,
)
from app.core.repositories.base import InMemoryRepository, Repository


class GoodsReceiptRepository(Repository[GoodsReceipt]):
    """Repository for GoodsReceipt entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[GoodsReceipt] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> GoodsReceipt | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: GoodsReceipt) -> GoodsReceipt:
        return await self._repo.add(entity)

    async def update(self, entity: GoodsReceipt) -> GoodsReceipt:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_grn_number(self, grn_number: str) -> GoodsReceipt | None:
        """Find a goods receipt by its GRN number."""
        page = await self._repo.list()
        for grn in page.items:
            if grn.grn_number == grn_number:
                return grn
        return None

    async def grn_number_exists(self, grn_number: str, exclude_id: str = "") -> bool:
        """Check if a GRN number already exists (optionally excluding a goods receipt)."""
        existing = await self.get_by_grn_number(grn_number)
        if existing is None:
            return False
        return existing.id != exclude_id

    async def by_po(self, po_id: str) -> list[GoodsReceipt]:
        """Get all goods receipts raised against a purchase order."""
        page = await self._repo.list()
        return [grn for grn in page.items if grn.po_id == po_id]

    async def by_supplier(self, supplier_id: str) -> list[GoodsReceipt]:
        """Get all goods receipts received from a supplier."""
        page = await self._repo.list()
        return [grn for grn in page.items if grn.supplier_id == supplier_id]

    async def by_status(self, status: GoodsReceiptStatus) -> list[GoodsReceipt]:
        """Get all goods receipts with the given status."""
        page = await self._repo.list()
        return [grn for grn in page.items if grn.status == status]

    async def search(self, query: str) -> list[GoodsReceipt]:
        """Search goods receipts by free-text query.

        Matches the GRN number, purchase order ID, supplier ID, warehouse
        ID, and line item descriptions (case-insensitive).
        """
        term = query.strip().lower()
        if not term:
            return await self.list_all()
        page = await self._repo.list()
        return [
            grn
            for grn in page.items
            if term in grn.grn_number.lower()
            or term in grn.po_id.lower()
            or term in grn.supplier_id.lower()
            or term in grn.warehouse_id.lower()
            or any(term in item.description.lower() for item in grn.items)
        ]

    async def list_all(self) -> list[GoodsReceipt]:
        """List all goods receipts."""
        page = await self._repo.list()
        return list(page.items)
