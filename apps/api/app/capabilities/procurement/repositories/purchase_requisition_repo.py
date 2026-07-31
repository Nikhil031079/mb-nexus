"""Purchase requisition repository.

Stores PurchaseRequisition aggregate roots in memory. Contains no
business logic — only persistence and query operations.
"""

from __future__ import annotations

from app.capabilities.procurement.domain.entities import (
    PurchaseRequisition,
    PurchaseRequisitionStatus,
)
from app.core.repositories.base import InMemoryRepository, Repository


class PurchaseRequisitionRepository(Repository[PurchaseRequisition]):
    """Repository for PurchaseRequisition entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[PurchaseRequisition] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> PurchaseRequisition | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: PurchaseRequisition) -> PurchaseRequisition:
        return await self._repo.add(entity)

    async def update(self, entity: PurchaseRequisition) -> PurchaseRequisition:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_pr_number(self, pr_number: str) -> PurchaseRequisition | None:
        """Find a requisition by its PR number."""
        page = await self._repo.list()
        for req in page.items:
            if req.pr_number == pr_number:
                return req
        return None

    async def pr_number_exists(self, pr_number: str, exclude_id: str = "") -> bool:
        """Check if a PR number already exists (optionally excluding a requisition)."""
        existing = await self.get_by_pr_number(pr_number)
        if existing is None:
            return False
        return existing.id != exclude_id

    async def get_by_status(self, status: PurchaseRequisitionStatus) -> list[PurchaseRequisition]:
        """Get all requisitions with the given status."""
        page = await self._repo.list()
        return [req for req in page.items if req.status == status]

    async def list_by_requestor(self, requestor_id: str) -> list[PurchaseRequisition]:
        """Get all requisitions raised by a requestor."""
        page = await self._repo.list()
        return [req for req in page.items if req.requestor_id == requestor_id]

    async def list_all(self) -> list[PurchaseRequisition]:
        """List all requisitions."""
        page = await self._repo.list()
        return list(page.items)
