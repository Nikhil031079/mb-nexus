"""Product validation rules."""

from __future__ import annotations

from app.capabilities.inventory.domain.exceptions import (
    DuplicateBarcodeError,
    DuplicateSKUError,
    InvalidPriceError,
)
from app.capabilities.inventory.repositories.product_repo import ProductRepository


class ProductValidator:
    """Validates product data before persistence."""

    def __init__(self, product_repo: ProductRepository) -> None:
        self._product_repo = product_repo

    async def validate_sku_unique(
        self, sku: str, exclude_id: str = ""
    ) -> None:
        """Ensure SKU is unique across all products."""
        if await self._product_repo.sku_exists(sku, exclude_id):
            raise DuplicateSKUError(f"A product with SKU '{sku}' already exists")

    async def validate_barcode_unique(
        self, barcode: str, exclude_id: str = ""
    ) -> None:
        """Ensure barcode is unique across all products."""
        if barcode and await self._product_repo.barcode_exists(barcode, exclude_id):
            raise DuplicateBarcodeError(
                f"A product with barcode '{barcode}' already exists"
            )

    @staticmethod
    def validate_prices(cost_price: float, selling_price: float) -> None:
        """Validate pricing logic."""
        if cost_price < 0:
            raise InvalidPriceError("Cost price cannot be negative")
        if selling_price < 0:
            raise InvalidPriceError("Selling price cannot be negative")

    async def validate_product(
        self,
        sku: str,
        barcode: str,
        cost_price: float,
        selling_price: float,
        exclude_id: str = "",
    ) -> None:
        """Run all product validations."""
        await self.validate_sku_unique(sku, exclude_id)
        await self.validate_barcode_unique(barcode, exclude_id)
        self.validate_prices(cost_price, selling_price)
