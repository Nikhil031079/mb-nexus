"""Category repository with name uniqueness queries."""

from __future__ import annotations

from app.capabilities.inventory.domain.entities import Category
from app.core.repositories.base import InMemoryRepository, Repository


class CategoryRepository(Repository[Category]):
    """Repository for Category entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[Category] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> Category | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: Category) -> Category:
        return await self._repo.add(entity)

    async def update(self, entity: Category) -> Category:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_name(self, name: str, parent_id: str | None = None) -> Category | None:
        """Find a category by name under a specific parent."""
        page = await self._repo.list()
        for cat in page.items:
            if cat.name.lower() == name.lower() and cat.parent_id == parent_id:
                return cat
        return None

    async def get_children(self, parent_id: str) -> list[Category]:
        """Get all child categories of a parent."""
        page = await self._repo.list()
        return [cat for cat in page.items if cat.parent_id == parent_id]

    async def get_active(self) -> list[Category]:
        """Get all active categories."""
        page = await self._repo.list()
        return [cat for cat in page.items if cat.is_active]
