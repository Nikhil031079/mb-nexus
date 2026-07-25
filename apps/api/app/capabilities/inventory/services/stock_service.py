"""Stock management service."""

from __future__ import annotations

from app.capabilities.inventory.domain.entities import (
    AdjustmentReason,
    InventoryItem,
    OpeningBalance,
    StockAdjustment,
    StockMovement,
    StockMovementType,
)
from app.capabilities.inventory.domain.events import (
    InventoryEvent,
    LowStockDetected,
    StockAdded,
    StockAdjusted,
    StockRemoved,
)
from app.capabilities.inventory.repositories.stock_repo import (
    InventoryItemRepository,
    StockAdjustmentRepository,
    StockMovementRepository,
)
from app.capabilities.inventory.validators.stock_validators import StockValidator


class StockService:
    """Manages stock levels, movements, and adjustments."""

    def __init__(
        self,
        item_repo: InventoryItemRepository,
        movement_repo: StockMovementRepository,
        adjustment_repo: StockAdjustmentRepository,
    ) -> None:
        self._item_repo = item_repo
        self._movement_repo = movement_repo
        self._adjustment_repo = adjustment_repo
        self._validator = StockValidator()

    async def get_item(self, product_id: str) -> InventoryItem | None:
        return await self._item_repo.get_by_product_id(product_id)

    async def get_or_create_item(
        self,
        product_id: str,
        low_stock_level: float = 10.0,
        reorder_level: float = 20.0,
    ) -> InventoryItem:
        item = await self._item_repo.get_by_product_id(product_id)
        if item is None:
            item = InventoryItem(
                product_id=product_id,
                low_stock_level=low_stock_level,
                reorder_level=reorder_level,
            )
            await self._item_repo.add(item)
        return item

    async def add_stock(
        self,
        product_id: str,
        quantity: float,
        reference: str = "",
        notes: str = "",
        user_id: str = "",
    ) -> tuple[InventoryItem, StockMovement]:
        self._validator.validate_quantity(quantity, "add quantity")
        item = await self.get_or_create_item(product_id)
        item.add_stock(quantity)
        await self._item_repo.update(item)
        movement = StockMovement(
            product_id=product_id,
            movement_type=StockMovementType.PURCHASE,
            quantity=quantity,
            reference=reference,
            notes=notes,
            user_id=user_id,
        )
        await self._movement_repo.add(movement)
        return item, movement

    async def remove_stock(
        self,
        product_id: str,
        quantity: float,
        reference: str = "",
        notes: str = "",
        user_id: str = "",
    ) -> tuple[InventoryItem, StockMovement]:
        self._validator.validate_quantity(quantity, "remove quantity")
        item = await self.get_or_create_item(product_id)
        self._validator.validate_available_stock(item, quantity)
        item.remove_stock(quantity)
        await self._item_repo.update(item)
        movement = StockMovement(
            product_id=product_id,
            movement_type=StockMovementType.SALE,
            quantity=quantity,
            reference=reference,
            notes=notes,
            user_id=user_id,
        )
        await self._movement_repo.add(movement)
        return item, movement

    async def adjust_stock(
        self,
        product_id: str,
        new_quantity: float,
        reason: AdjustmentReason,
        notes: str = "",
        user_id: str = "",
    ) -> tuple[InventoryItem, StockAdjustment]:
        self._validator.validate_not_negative(new_quantity, "adjusted quantity")
        item = await self.get_or_create_item(product_id)
        previous = item.current_quantity
        item.adjust(new_quantity)
        await self._item_repo.update(item)
        adjustment = StockAdjustment(
            product_id=product_id,
            previous_quantity=previous,
            new_quantity=new_quantity,
            reason=reason,
            notes=notes,
            user_id=user_id,
        )
        await self._adjustment_repo.add(adjustment)
        return item, adjustment

    async def set_opening_balance(
        self,
        product_id: str,
        quantity: float,
        notes: str = "",
        user_id: str = "",
    ) -> OpeningBalance:
        self._validator.validate_not_negative(quantity, "opening balance")
        item = await self.get_or_create_item(product_id)
        item.adjust(quantity)
        await self._item_repo.update(item)
        balance = OpeningBalance(
            product_id=product_id,
            quantity=quantity,
            notes=notes,
            user_id=user_id,
        )
        movement = StockMovement(
            product_id=product_id,
            movement_type=StockMovementType.OPENING,
            quantity=quantity,
            notes=notes,
            user_id=user_id,
        )
        await self._movement_repo.add(movement)
        return balance

    async def reserve_stock(
        self, product_id: str, quantity: float
    ) -> InventoryItem:
        self._validator.validate_quantity(quantity, "reserve quantity")
        item = await self.get_or_create_item(product_id)
        item.reserve(quantity)
        await self._item_repo.update(item)
        return item

    async def release_reservation(
        self, product_id: str, quantity: float
    ) -> InventoryItem:
        self._validator.validate_quantity(quantity, "release quantity")
        item = await self.get_or_create_item(product_id)
        item.release_reservation(quantity)
        await self._item_repo.update(item)
        return item

    async def get_low_stock(self) -> list[InventoryItem]:
        return await self._item_repo.get_low_stock()

    async def get_needing_reorder(self) -> list[InventoryItem]:
        return await self._item_repo.get_needing_reorder()

    async def get_movements(self, product_id: str) -> list[StockMovement]:
        return await self._movement_repo.get_by_product(product_id)

    async def get_adjustments(self, product_id: str) -> list[StockAdjustment]:
        return await self._adjustment_repo.get_by_product(product_id)

    def build_event(
        self, event_type: str, item: InventoryItem, data: dict | None = None
    ) -> InventoryEvent:
        cls_map = {
            "inventory.stock_added": StockAdded,
            "inventory.stock_removed": StockRemoved,
            "inventory.stock_adjusted": StockAdjusted,
            "inventory.low_stock_detected": LowStockDetected,
        }
        cls = cls_map.get(event_type, StockAdded)
        return cls(
            entity_type="inventory_item",
            entity_id=item.id,
            data=data or {"product_id": item.product_id},
        )
