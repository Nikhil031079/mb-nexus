"""Inventory orchestration service.

Top-level service that coordinates products, categories, suppliers, and stock.
"""

from __future__ import annotations

from app.capabilities.inventory.infrastructure.ai_insights import DefaultInventoryInsights
from app.capabilities.inventory.repositories.category_repo import CategoryRepository
from app.capabilities.inventory.repositories.product_repo import ProductRepository
from app.capabilities.inventory.repositories.stock_repo import (
    InventoryItemRepository,
    StockAdjustmentRepository,
    StockMovementRepository,
)
from app.capabilities.inventory.repositories.supplier_repo import SupplierRepository
from app.capabilities.inventory.services.category_service import CategoryService
from app.capabilities.inventory.services.product_service import ProductService
from app.capabilities.inventory.services.stock_service import StockService
from app.capabilities.inventory.services.supplier_service import SupplierService


class InventoryService:
    """Orchestrates all inventory sub-services.

    Provides a single entry point for inventory operations.
    """

    def __init__(
        self,
        category_repo: CategoryRepository | None = None,
        product_repo: ProductRepository | None = None,
        supplier_repo: SupplierRepository | None = None,
        stock_item_repo: InventoryItemRepository | None = None,
        stock_movement_repo: StockMovementRepository | None = None,
        stock_adjustment_repo: StockAdjustmentRepository | None = None,
    ) -> None:
        self._category_repo = category_repo or CategoryRepository()
        self._product_repo = product_repo or ProductRepository()
        self._supplier_repo = supplier_repo or SupplierRepository()
        self._stock_item_repo = stock_item_repo or InventoryItemRepository()
        self._stock_movement_repo = stock_movement_repo or StockMovementRepository()
        self._stock_adjustment_repo = stock_adjustment_repo or StockAdjustmentRepository()

        self.categories = CategoryService(self._category_repo)
        self.products = ProductService(self._product_repo, self._stock_item_repo)
        self.suppliers = SupplierService(self._supplier_repo)
        self.stock = StockService(
            self._stock_item_repo,
            self._stock_movement_repo,
            self._stock_adjustment_repo,
        )
        self.insights = DefaultInventoryInsights()

    async def get_dashboard(self) -> dict:
        """Get inventory dashboard summary."""
        all_products = await self.products.list_all()
        all_categories = await self.categories.list_all()
        all_suppliers = await self.suppliers.list_all()
        low_stock = await self.stock.get_low_stock()
        needing_reorder = await self.stock.get_needing_reorder()
        return {
            "total_products": len(all_products),
            "active_products": sum(
                1 for p in all_products if p.status.value == "active"
            ),
            "total_categories": len(all_categories),
            "total_suppliers": len(all_suppliers),
            "low_stock_count": len(low_stock),
            "reorder_needed_count": len(needing_reorder),
        }
