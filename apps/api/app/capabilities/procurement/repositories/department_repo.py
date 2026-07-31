"""Department reference repository.

Stores Department reference data used by the purchase requisition
policy rules. Contains no business logic.
"""

from __future__ import annotations

from app.capabilities.procurement.domain.entities import Department
from app.core.repositories.base import InMemoryRepository, Repository


class DepartmentRepository(Repository[Department]):
    """Repository for Department reference entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[Department] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> Department | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: Department) -> Department:
        return await self._repo.add(entity)

    async def update(self, entity: Department) -> Department:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_code(self, code: str) -> Department | None:
        """Find a department by its code."""
        page = await self._repo.list()
        for dept in page.items:
            if dept.code.lower() == code.lower():
                return dept
        return None

    async def list_all(self) -> list[Department]:
        """List all departments."""
        page = await self._repo.list()
        return list(page.items)
