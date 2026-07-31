"""Supplier repository with company name uniqueness queries."""

from __future__ import annotations

from app.capabilities.procurement.domain.entities import Supplier, SupplierStatus
from app.core.repositories.base import InMemoryRepository, Repository


class SupplierRepository(Repository[Supplier]):
    """Repository for Procurement Supplier entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[Supplier] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> Supplier | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: Supplier) -> Supplier:
        return await self._repo.add(entity)

    async def update(self, entity: Supplier) -> Supplier:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_company_name(self, name: str) -> Supplier | None:
        """Find a supplier by company name (case-insensitive)."""
        page = await self._repo.list()
        for sup in page.items:
            if sup.company_name.lower() == name.lower():
                return sup
        return None

    async def company_name_exists(self, name: str, exclude_id: str = "") -> bool:
        """Check if a company name already exists (optionally excluding a supplier)."""
        existing = await self.get_by_company_name(name)
        if existing is None:
            return False
        return existing.id != exclude_id

    async def get_active(self) -> list[Supplier]:
        """Get all active suppliers."""
        return await self.get_by_status(SupplierStatus.ACTIVE)

    async def get_by_status(self, status: SupplierStatus) -> list[Supplier]:
        """Get all suppliers with the given status."""
        page = await self._repo.list()
        return [s for s in page.items if s.status == status]
