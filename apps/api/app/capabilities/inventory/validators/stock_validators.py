"""Stock validation rules."""

from __future__ import annotations

from app.capabilities.inventory.domain.entities import InventoryItem
from app.capabilities.inventory.domain.exceptions import (
    InsufficientStockError,
    NegativeQuantityError,
)


class StockValidator:
    """Validates stock operations."""

    @staticmethod
    def validate_quantity(quantity: float, label: str = "quantity") -> None:
        """Ensure a quantity is positive."""
        if quantity <= 0:
            raise NegativeQuantityError(f"{label} must be positive, got {quantity}")

    @staticmethod
    def validate_available_stock(
        item: InventoryItem, requested: float
    ) -> None:
        """Ensure sufficient available stock exists."""
        if requested > item.available_quantity:
            raise InsufficientStockError(
                available=item.available_quantity,
                requested=requested,
                product_id=item.product_id,
            )

    @staticmethod
    def validate_not_negative(quantity: float, label: str = "quantity") -> None:
        """Ensure a quantity is not negative."""
        if quantity < 0:
            raise NegativeQuantityError(f"{label} cannot be negative, got {quantity}")
