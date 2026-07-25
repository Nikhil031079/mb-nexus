"""Stock repository for inventory items and movements."""

from __future__ import annotations

from app.capabilities.inventory.domain.entities import (
    InventoryItem,
    StockAdjustment,
    StockMovement,
    StockMovementType,
)
from app.core.repositories.base import InMemoryRepository, Repository


class InventoryItemRepository(Repository[InventoryItem]):
    """Repository for InventoryItem entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[InventoryItem] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> InventoryItem | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: InventoryItem) -> InventoryItem:
        return await self._repo.add(entity)

    async def update(self, entity: InventoryItem) -> InventoryItem:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_product_id(self, product_id: str) -> InventoryItem | None:
        """Get the stock record for a product."""
        page = await self._repo.list()
        for item in page.items:
            if item.product_id == product_id:
                return item
        return None

    async def get_low_stock(self) -> list[InventoryItem]:
        """Get all items below their low stock level."""
        page = await self._repo.list()
        return [i for i in page.items if i.is_low_stock]

    async def get_needing_reorder(self) -> list[InventoryItem]:
        """Get all items at or below reorder level."""
        page = await self._repo.list()
        return [i for i in page.items if i.needs_reorder]


class StockMovementRepository:
    """Repository for StockMovement records."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[StockMovement] = InMemoryRepository()

    async def add(self, movement: StockMovement) -> StockMovement:
        return await self._repo.add(movement)

    async def get_by_id(self, entity_id: str) -> StockMovement | None:
        return await self._repo.get_by_id(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def get_by_product(self, product_id: str) -> list[StockMovement]:
        """Get all movements for a product."""
        page = await self._repo.list()
        return [m for m in page.items if m.product_id == product_id]

    async def get_by_type(self, movement_type: StockMovementType) -> list[StockMovement]:
        """Get all movements of a specific type."""
        page = await self._repo.list()
        return [m for m in page.items if m.movement_type == movement_type]


class StockAdjustmentRepository:
    """Repository for StockAdjustment records."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[StockAdjustment] = InMemoryRepository()

    async def add(self, adjustment: StockAdjustment) -> StockAdjustment:
        return await self._repo.add(adjustment)

    async def get_by_id(self, entity_id: str) -> StockAdjustment | None:
        return await self._repo.get_by_id(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def get_by_product(self, product_id: str) -> list[StockAdjustment]:
        """Get all adjustments for a product."""
        page = await self._repo.list()
        return [a for a in page.items if a.product_id == product_id]
