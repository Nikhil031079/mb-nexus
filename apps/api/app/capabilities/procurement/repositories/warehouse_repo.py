"""Warehouse reference repository.

Stores Warehouse reference data used by the purchase requisition
policy rules. Contains no business logic.
"""

from __future__ import annotations

from app.capabilities.procurement.domain.entities import Warehouse
from app.core.repositories.base import InMemoryRepository, Repository


class WarehouseRepository(Repository[Warehouse]):
    """Repository for Warehouse reference entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[Warehouse] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> Warehouse | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: Warehouse) -> Warehouse:
        return await self._repo.add(entity)

    async def update(self, entity: Warehouse) -> Warehouse:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_code(self, code: str) -> Warehouse | None:
        """Find a warehouse by its code."""
        page = await self._repo.list()
        for wh in page.items:
            if wh.code.lower() == code.lower():
                return wh
        return None

    async def list_all(self) -> list[Warehouse]:
        """List all warehouses."""
        page = await self._repo.list()
        return list(page.items)
