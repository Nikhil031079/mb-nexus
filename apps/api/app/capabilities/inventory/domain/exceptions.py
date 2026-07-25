"""Inventory domain exceptions.

Exception hierarchy for the Inventory capability.
All inventory exceptions inherit from InventoryError.
"""

from __future__ import annotations

from app.core.exceptions import MBNexusError


class InventoryError(MBNexusError):
    """Base exception for all inventory domain errors."""


class ProductError(InventoryError):
    """Product-related errors (CRUD, validation)."""


class CategoryError(InventoryError):
    """Category-related errors (CRUD, hierarchy)."""


class SupplierError(InventoryError):
    """Supplier-related errors (CRUD, validation)."""


class StockError(InventoryError):
    """Stock operation errors (movement, adjustment, insufficient stock)."""


class DuplicateSKUError(ProductError):
    """A product with this SKU already exists."""


class DuplicateBarcodeError(ProductError):
    """A product with this barcode already exists."""


class InsufficientStockError(StockError):
    """Not enough stock for the requested operation."""

    def __init__(self, available: float, requested: float, product_id: str = "") -> None:
        self.available = available
        self.requested = requested
        self.product_id = product_id
        super().__init__(
            f"Insufficient stock for product '{product_id}': "
            f"available={available}, requested={requested}"
        )


class InvalidPriceError(ProductError):
    """Price is invalid (negative, or selling < cost)."""


class DuplicateCategoryError(CategoryError):
    """A category with this name already exists in the same parent scope."""


class CategoryHasChildrenError(CategoryError):
    """Cannot delete a category that has child categories."""


class CategoryHasProductsError(CategoryError):
    """Cannot delete a category that has products assigned."""


class DuplicateSupplierError(SupplierError):
    """A supplier with this name already exists."""


class NegativeQuantityError(StockError):
    """Stock quantity cannot be negative."""
