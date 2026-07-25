"""Product repository with SKU/barcode uniqueness queries."""

from __future__ import annotations

from app.capabilities.inventory.domain.entities import Product, ProductStatus
from app.core.repositories.base import InMemoryRepository, Repository


class ProductRepository(Repository[Product]):
    """Repository for Product entities."""

    def __init__(self) -> None:
        self._repo: InMemoryRepository[Product] = InMemoryRepository()

    async def get_by_id(self, entity_id: str) -> Product | None:
        return await self._repo.get_by_id(entity_id)

    async def add(self, entity: Product) -> Product:
        return await self._repo.add(entity)

    async def update(self, entity: Product) -> Product:
        return await self._repo.update(entity)

    async def delete(self, entity_id: str) -> bool:
        return await self._repo.delete(entity_id)

    async def list(self, page=None, specification=None):  # type: ignore[override]
        return await self._repo.list(page, specification)

    async def count(self, specification=None) -> int:  # type: ignore[override]
        return await self._repo.count(specification)

    async def exists(self, entity_id: str) -> bool:
        return await self._repo.exists(entity_id)

    async def get_by_sku(self, sku: str) -> Product | None:
        """Find a product by SKU."""
        page = await self._repo.list()
        for prod in page.items:
            if prod.sku.upper() == sku.upper():
                return prod
        return None

    async def get_by_barcode(self, barcode: str) -> Product | None:
        """Find a product by barcode."""
        page = await self._repo.list()
        for prod in page.items:
            if prod.barcode == barcode:
                return prod
        return None

    async def get_by_category(self, category_id: str) -> list[Product]:
        """Get all products in a category."""
        page = await self._repo.list()
        return [p for p in page.items if p.category_id == category_id]

    async def get_by_supplier(self, supplier_id: str) -> list[Product]:
        """Get all products from a supplier."""
        page = await self._repo.list()
        return [p for p in page.items if p.supplier_id == supplier_id]

    async def get_active(self) -> list[Product]:
        """Get all active products."""
        page = await self._repo.list()
        return [p for p in page.items if p.status == ProductStatus.ACTIVE]

    async def sku_exists(self, sku: str, exclude_id: str = "") -> bool:
        """Check if a SKU already exists (optionally excluding a product)."""
        existing = await self.get_by_sku(sku)
        if existing is None:
            return False
        return existing.id != exclude_id

    async def barcode_exists(self, barcode: str, exclude_id: str = "") -> bool:
        """Check if a barcode already exists (optionally excluding a product)."""
        if not barcode:
            return False
        existing = await self.get_by_barcode(barcode)
        if existing is None:
            return False
        return existing.id != exclude_id
