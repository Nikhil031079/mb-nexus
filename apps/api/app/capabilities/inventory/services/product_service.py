"""Product management service."""

from __future__ import annotations

from app.capabilities.inventory.domain.entities import (
    InventoryItem,
    Product,
    ProductStatus,
)
from app.capabilities.inventory.domain.events import (
    InventoryEvent,
    ProductCreated,
    ProductDeleted,
    ProductUpdated,
)
from app.capabilities.inventory.repositories.product_repo import ProductRepository
from app.capabilities.inventory.repositories.stock_repo import InventoryItemRepository
from app.capabilities.inventory.validators.product_validators import ProductValidator


class ProductService:
    """Manages product CRUD with validation."""

    def __init__(
        self,
        product_repo: ProductRepository,
        stock_repo: InventoryItemRepository,
    ) -> None:
        self._product_repo = product_repo
        self._stock_repo = stock_repo
        self._validator = ProductValidator(product_repo)

    async def create(
        self,
        sku: str,
        name: str,
        category_id: str = "",
        brand_id: str = "",
        supplier_id: str = "",
        unit_id: str = "",
        description: str = "",
        barcode: str = "",
        cost_price: float = 0.0,
        selling_price: float = 0.0,
        image_url: str = "",
        tags: list[str] | None = None,
        metadata: dict[str, str] | None = None,
        initial_stock: float = 0.0,
    ) -> Product:
        await self._validator.validate_product(
            sku, barcode, cost_price, selling_price
        )
        product = Product(
            sku=sku,
            name=name,
            category_id=category_id,
            brand_id=brand_id,
            supplier_id=supplier_id,
            unit_id=unit_id,
            description=description,
            barcode=barcode,
            cost_price=cost_price,
            selling_price=selling_price,
            status=ProductStatus.DRAFT,
            image_url=image_url,
            tags=tags,
            metadata=metadata,
        )
        await self._product_repo.add(product)
        if initial_stock > 0:
            item = InventoryItem(
                product_id=product.id,
                current_quantity=initial_stock,
            )
            await self._stock_repo.add(item)
        return product

    async def get(self, product_id: str) -> Product:
        prod = await self._product_repo.get_by_id(product_id)
        if prod is None:
            from app.core.exceptions import NotFoundError
            raise NotFoundError(f"Product '{product_id}' not found")
        return prod

    async def update(
        self,
        product_id: str,
        name: str | None = None,
        description: str | None = None,
        category_id: str | None = None,
        brand_id: str | None = None,
        supplier_id: str | None = None,
        cost_price: float | None = None,
        selling_price: float | None = None,
        barcode: str | None = None,
        image_url: str | None = None,
        tags: list[str] | None = None,
    ) -> Product:
        product = await self.get(product_id)
        new_barcode = barcode if barcode is not None else product.barcode
        new_cost = cost_price if cost_price is not None else product.cost_price
        new_sell = selling_price if selling_price is not None else product.selling_price
        await self._validator.validate_product(
            product.sku, new_barcode, new_cost, new_sell, exclude_id=product_id
        )
        if name is not None:
            product.name = name
        if description is not None:
            product.description = description
        if category_id is not None:
            product.category_id = category_id
        if brand_id is not None:
            product.brand_id = brand_id
        if supplier_id is not None:
            product.supplier_id = supplier_id
        if cost_price is not None:
            product.cost_price = cost_price
        if selling_price is not None:
            product.selling_price = selling_price
        if barcode is not None:
            product.barcode = barcode
        if image_url is not None:
            product.image_url = image_url
        if tags is not None:
            product.tags = list(tags)
        from datetime import UTC, datetime
        product.updated_at = datetime.now(UTC)
        await self._product_repo.update(product)
        return product

    async def delete(self, product_id: str) -> bool:
        await self.get(product_id)
        return await self._product_repo.delete(product_id)

    async def list_all(self) -> list[Product]:
        page = await self._product_repo.list()
        return list(page.items)

    async def get_active(self) -> list[Product]:
        return await self._product_repo.get_active()

    async def activate(self, product_id: str) -> Product:
        product = await self.get(product_id)
        product.activate()
        await self._product_repo.update(product)
        return product

    async def deactivate(self, product_id: str) -> Product:
        product = await self.get(product_id)
        product.deactivate()
        await self._product_repo.update(product)
        return product

    async def discontinue(self, product_id: str) -> Product:
        product = await self.get(product_id)
        product.discontinue()
        await self._product_repo.update(product)
        return product

    def build_event(
        self, event_type: str, product: Product, data: dict | None = None
    ) -> InventoryEvent:
        cls_map = {
            "inventory.product_created": ProductCreated,
            "inventory.product_updated": ProductUpdated,
            "inventory.product_deleted": ProductDeleted,
        }
        cls = cls_map.get(event_type, ProductCreated)
        return cls(
            entity_type="product",
            entity_id=product.id,
            data=data or {},
        )
