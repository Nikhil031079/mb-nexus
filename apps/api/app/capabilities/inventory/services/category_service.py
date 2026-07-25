"""Category management service."""

from __future__ import annotations

from app.capabilities.inventory.domain.entities import Category
from app.capabilities.inventory.domain.events import (
    CategoryCreated,
    CategoryDeleted,
    CategoryUpdated,
    InventoryEvent,
)
from app.capabilities.inventory.domain.exceptions import (
    CategoryHasChildrenError,
    DuplicateCategoryError,
)
from app.capabilities.inventory.repositories.category_repo import CategoryRepository


class CategoryService:
    """Manages category CRUD and hierarchy."""

    def __init__(self, category_repo: CategoryRepository) -> None:
        self._repo = category_repo

    async def create(
        self,
        name: str,
        parent_id: str | None = None,
        description: str = "",
        display_order: int = 0,
    ) -> Category:
        existing = await self._repo.get_by_name(name, parent_id)
        if existing is not None:
            raise DuplicateCategoryError(
                f"Category '{name}' already exists in this scope"
            )
        if parent_id is not None:
            parent = await self._repo.get_by_id(parent_id)
            if parent is None:
                from app.core.exceptions import NotFoundError
                raise NotFoundError(f"Parent category '{parent_id}' not found")
        category = Category(
            name=name,
            parent_id=parent_id,
            description=description,
            display_order=display_order,
        )
        await self._repo.add(category)
        return category

    async def get(self, category_id: str) -> Category:
        cat = await self._repo.get_by_id(category_id)
        if cat is None:
            from app.core.exceptions import NotFoundError
            raise NotFoundError(f"Category '{category_id}' not found")
        return cat

    async def update(
        self,
        category_id: str,
        name: str | None = None,
        description: str | None = None,
        display_order: int | None = None,
    ) -> Category:
        category = await self.get(category_id)
        if name is not None:
            existing = await self._repo.get_by_name(name, category.parent_id)
            if existing is not None and existing.id != category_id:
                raise DuplicateCategoryError(
                    f"Category '{name}' already exists in this scope"
                )
            category.name = name
        if description is not None:
            category.description = description
        if display_order is not None:
            category.display_order = display_order
        from datetime import UTC, datetime
        category.updated_at = datetime.now(UTC)
        await self._repo.update(category)
        return category

    async def delete(self, category_id: str) -> bool:
        await self.get(category_id)
        children = await self._repo.get_children(category_id)
        if children:
            raise CategoryHasChildrenError(
                f"Cannot delete category '{category_id}': has {len(children)} child categories"
            )
        from app.capabilities.inventory.repositories.product_repo import ProductRepository
        product_repo = ProductRepository()
        products = await product_repo.get_by_category(category_id)
        if products:
            raise CategoryHasChildrenError(
                f"Cannot delete category '{category_id}': has {len(products)} products"
            )
        return await self._repo.delete(category_id)

    async def list_all(self) -> list[Category]:
        page = await self._repo.list()
        return list(page.items)

    async def get_children(self, parent_id: str) -> list[Category]:
        return await self._repo.get_children(parent_id)

    async def get_root_categories(self) -> list[Category]:
        all_cats = await self.list_all()
        return [c for c in all_cats if c.parent_id is None]

    def build_event(
        self, event_type: str, category: Category, data: dict | None = None
    ) -> InventoryEvent:
        cls_map = {
            "inventory.category_created": CategoryCreated,
            "inventory.category_updated": CategoryUpdated,
            "inventory.category_deleted": CategoryDeleted,
        }
        cls = cls_map.get(event_type, CategoryCreated)
        return cls(
            entity_type="category",
            entity_id=category.id,
            data=data or {},
        )
