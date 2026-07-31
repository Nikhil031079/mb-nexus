"""RFQ repository.

Repository interface for RFQ aggregate roots backed by an in-memory
store. Contains no business logic — only persistence and query
operations. A PostgreSQL implementation replaces the backing store in a
future sprint without changing this contract.
"""

from __future__ import annotations

from app.capabilities.procurement.domain.rfq_entities import RFQ, RFQStatus
from app.core.repositories.base import InMemoryRepository, Repository


class RFQRepository(Repository[RFQ]):
    """Repository for RFQ entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[RFQ] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> RFQ | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: RFQ) -> RFQ:
        return await self._repo.add(entity)

    async def update(self, entity: RFQ) -> RFQ:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_rfq_number(self, rfq_number: str) -> RFQ | None:
        """Find an RFQ by its RFQ number."""
        page = await self._repo.list()
        for rfq in page.items:
            if rfq.rfq_number == rfq_number:
                return rfq
        return None

    async def rfq_number_exists(self, rfq_number: str, exclude_id: str = "") -> bool:
        """Check if an RFQ number already exists (optionally excluding an RFQ)."""
        existing = await self.get_by_rfq_number(rfq_number)
        if existing is None:
            return False
        return existing.id != exclude_id

    async def get_by_status(self, status: RFQStatus) -> list[RFQ]:
        """Get all RFQs with the given status."""
        page = await self._repo.list()
        return [rfq for rfq in page.items if rfq.status == status]

    async def list_open(self) -> list[RFQ]:
        """Get all RFQs currently accepting quotations (issued or open)."""
        page = await self._repo.list()
        return [
            rfq
            for rfq in page.items
            if rfq.status in (RFQStatus.ISSUED, RFQStatus.OPEN)
        ]

    async def get_by_purchase_requisition_id(self, purchase_requisition_id: str) -> list[RFQ]:
        """Get all RFQs raised from a purchase requisition."""
        page = await self._repo.list()
        return [rfq for rfq in page.items if rfq.purchase_requisition_id == purchase_requisition_id]

    async def list_all(self) -> list[RFQ]:
        """List all RFQs."""
        page = await self._repo.list()
        return list(page.items)
