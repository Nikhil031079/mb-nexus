"""Tests for Inventory services."""

from __future__ import annotations

import pytest

from app.capabilities.inventory.domain.entities import AdjustmentReason, ProductStatus
from app.capabilities.inventory.domain.exceptions import (
    DuplicateBarcodeError,
    DuplicateCategoryError,
    DuplicateSKUError,
    DuplicateSupplierError,
    InsufficientStockError,
    InvalidPriceError,
    NegativeQuantityError,
)
from app.capabilities.inventory.repositories.category_repo import CategoryRepository
from app.capabilities.inventory.repositories.product_repo import ProductRepository
from app.capabilities.inventory.repositories.stock_repo import (
    InventoryItemRepository,
    StockAdjustmentRepository,
    StockMovementRepository,
)
from app.capabilities.inventory.repositories.supplier_repo import SupplierRepository
from app.capabilities.inventory.services.category_service import CategoryService
from app.capabilities.inventory.services.inventory_service import InventoryService
from app.capabilities.inventory.services.product_service import ProductService
from app.capabilities.inventory.services.stock_service import StockService
from app.capabilities.inventory.services.supplier_service import SupplierService
from app.core.exceptions import NotFoundError

# =========================================================================
# CategoryService
# =========================================================================

class TestCategoryService:
    @pytest.fixture
    def svc(self) -> CategoryService:
        return CategoryService(CategoryRepository())

    @pytest.mark.asyncio
    async def test_create(self, svc: CategoryService) -> None:
        cat = await svc.create("Beverages")
        assert cat.name == "Beverages"
        assert cat.id

    @pytest.mark.asyncio
    async def test_create_duplicate(self, svc: CategoryService) -> None:
        await svc.create("Beverages")
        with pytest.raises(DuplicateCategoryError):
            await svc.create("Beverages")

    @pytest.mark.asyncio
    async def test_get(self, svc: CategoryService) -> None:
        cat = await svc.create("Beverages")
        result = await svc.get(cat.id)
        assert result.name == "Beverages"

    @pytest.mark.asyncio
    async def test_get_not_found(self, svc: CategoryService) -> None:
        with pytest.raises(NotFoundError):
            await svc.get("nonexistent")

    @pytest.mark.asyncio
    async def test_update(self, svc: CategoryService) -> None:
        cat = await svc.create("Beverages")
        updated = await svc.update(cat.id, name="Drinks")
        assert updated.name == "Drinks"

    @pytest.mark.asyncio
    async def test_update_duplicate_name(self, svc: CategoryService) -> None:
        await svc.create("Beverages")
        c2 = await svc.create("Food")
        with pytest.raises(DuplicateCategoryError):
            await svc.update(c2.id, name="Beverages")

    @pytest.mark.asyncio
    async def test_delete(self, svc: CategoryService) -> None:
        cat = await svc.create("Beverages")
        assert await svc.delete(cat.id) is True
        with pytest.raises(NotFoundError):
            await svc.get(cat.id)

    @pytest.mark.asyncio
    async def test_list_all(self, svc: CategoryService) -> None:
        await svc.create("Beverages")
        await svc.create("Food")
        all_cats = await svc.list_all()
        assert len(all_cats) == 2

    @pytest.mark.asyncio
    async def test_parent_not_found(self, svc: CategoryService) -> None:
        with pytest.raises(NotFoundError):
            await svc.create("Snacks", parent_id="nonexistent")

    @pytest.mark.asyncio
    async def test_get_children(self, svc: CategoryService) -> None:
        parent = await svc.create("Food")
        await svc.create("Snacks", parent_id=parent.id)
        children = await svc.get_children(parent.id)
        assert len(children) == 1

    @pytest.mark.asyncio
    async def test_get_root_categories(self, svc: CategoryService) -> None:
        await svc.create("Food")
        parent = await svc.create("Drinks")
        await svc.create("Soda", parent_id=parent.id)
        roots = await svc.get_root_categories()
        assert len(roots) == 2


# =========================================================================
# SupplierService
# =========================================================================

class TestSupplierService:
    @pytest.fixture
    def svc(self) -> SupplierService:
        return SupplierService(SupplierRepository())

    @pytest.mark.asyncio
    async def test_create(self, svc: SupplierService) -> None:
        s = await svc.create("Acme Corp", contact_name="John")
        assert s.company_name == "Acme Corp"
        assert s.contact_name == "John"

    @pytest.mark.asyncio
    async def test_create_duplicate(self, svc: SupplierService) -> None:
        await svc.create("Acme Corp")
        with pytest.raises(DuplicateSupplierError):
            await svc.create("Acme Corp")

    @pytest.mark.asyncio
    async def test_get(self, svc: SupplierService) -> None:
        s = await svc.create("Acme Corp")
        result = await svc.get(s.id)
        assert result.company_name == "Acme Corp"

    @pytest.mark.asyncio
    async def test_get_not_found(self, svc: SupplierService) -> None:
        with pytest.raises(NotFoundError):
            await svc.get("nonexistent")

    @pytest.mark.asyncio
    async def test_update(self, svc: SupplierService) -> None:
        s = await svc.create("Acme Corp")
        updated = await svc.update(s.id, company_name="Acme Inc")
        assert updated.company_name == "Acme Inc"

    @pytest.mark.asyncio
    async def test_update_duplicate_name(self, svc: SupplierService) -> None:
        await svc.create("Acme Corp")
        s2 = await svc.create("Beta Inc")
        with pytest.raises(DuplicateSupplierError):
            await svc.update(s2.id, company_name="Acme Corp")

    @pytest.mark.asyncio
    async def test_delete(self, svc: SupplierService) -> None:
        s = await svc.create("Acme Corp")
        assert await svc.delete(s.id) is True

    @pytest.mark.asyncio
    async def test_list_all(self, svc: SupplierService) -> None:
        await svc.create("Acme Corp")
        await svc.create("Beta Inc")
        all_s = await svc.list_all()
        assert len(all_s) == 2

    @pytest.mark.asyncio
    async def test_activate_deactivate(self, svc: SupplierService) -> None:
        s = await svc.create("Acme Corp")
        await svc.deactivate(s.id)
        result = await svc.get(s.id)
        assert result.status.value == "inactive"
        await svc.activate(s.id)
        result = await svc.get(s.id)
        assert result.status.value == "active"


# =========================================================================
# ProductService
# =========================================================================

class TestProductService:
    @pytest.fixture
    def svc(self) -> ProductService:
        return ProductService(ProductRepository(), InventoryItemRepository())

    @pytest.mark.asyncio
    async def test_create(self, svc: ProductService) -> None:
        p = await svc.create(sku="WH-001", name="Widget")
        assert p.sku == "WH-001"
        assert p.name == "Widget"
        assert p.status == ProductStatus.DRAFT

    @pytest.mark.asyncio
    async def test_create_duplicate_sku(self, svc: ProductService) -> None:
        await svc.create(sku="WH-001", name="Widget")
        with pytest.raises(DuplicateSKUError):
            await svc.create(sku="WH-001", name="Widget 2")

    @pytest.mark.asyncio
    async def test_create_duplicate_barcode(self, svc: ProductService) -> None:
        await svc.create(sku="WH-001", name="Widget", barcode="123456")
        with pytest.raises(DuplicateBarcodeError):
            await svc.create(sku="WH-002", name="Widget 2", barcode="123456")

    @pytest.mark.asyncio
    async def test_create_negative_cost(self, svc: ProductService) -> None:
        with pytest.raises(InvalidPriceError):
            await svc.create(sku="WH-001", name="Widget", cost_price=-5.0)

    @pytest.mark.asyncio
    async def test_create_negative_selling(self, svc: ProductService) -> None:
        with pytest.raises(InvalidPriceError):
            await svc.create(sku="WH-001", name="Widget", selling_price=-5.0)

    @pytest.mark.asyncio
    async def test_create_with_stock(self) -> None:
        stock_repo = InventoryItemRepository()
        product_repo = ProductRepository()
        svc = ProductService(product_repo, stock_repo)
        p = await svc.create(sku="WH-001", name="Widget", initial_stock=50.0)
        item = await stock_repo.get_by_product_id(p.id)
        assert item is not None
        assert item.current_quantity == 50.0

    @pytest.mark.asyncio
    async def test_get(self, svc: ProductService) -> None:
        p = await svc.create(sku="WH-001", name="Widget")
        result = await svc.get(p.id)
        assert result.name == "Widget"

    @pytest.mark.asyncio
    async def test_get_not_found(self, svc: ProductService) -> None:
        with pytest.raises(NotFoundError):
            await svc.get("nonexistent")

    @pytest.mark.asyncio
    async def test_update(self, svc: ProductService) -> None:
        p = await svc.create(sku="WH-001", name="Widget")
        updated = await svc.update(p.id, name="Super Widget", selling_price=19.99)
        assert updated.name == "Super Widget"
        assert updated.selling_price == 19.99

    @pytest.mark.asyncio
    async def test_delete(self, svc: ProductService) -> None:
        p = await svc.create(sku="WH-001", name="Widget")
        assert await svc.delete(p.id) is True

    @pytest.mark.asyncio
    async def test_list_all(self, svc: ProductService) -> None:
        await svc.create(sku="WH-001", name="Widget")
        await svc.create(sku="WH-002", name="Gadget")
        all_p = await svc.list_all()
        assert len(all_p) == 2

    @pytest.mark.asyncio
    async def test_activate_deactivate(self, svc: ProductService) -> None:
        p = await svc.create(sku="WH-001", name="Widget")
        await svc.activate(p.id)
        result = await svc.get(p.id)
        assert result.status == ProductStatus.ACTIVE
        await svc.deactivate(p.id)
        result = await svc.get(p.id)
        assert result.status == ProductStatus.INACTIVE

    @pytest.mark.asyncio
    async def test_discontinue(self, svc: ProductService) -> None:
        p = await svc.create(sku="WH-001", name="Widget")
        await svc.discontinue(p.id)
        result = await svc.get(p.id)
        assert result.status == ProductStatus.DISCONTINUED


# =========================================================================
# StockService
# =========================================================================

class TestStockService:
    @pytest.fixture
    def svc(self) -> StockService:
        return StockService(
            InventoryItemRepository(),
            StockMovementRepository(),
            StockAdjustmentRepository(),
        )

    @pytest.mark.asyncio
    async def test_add_stock(self, svc: StockService) -> None:
        item, movement = await svc.add_stock("p1", 100.0)
        assert item.current_quantity == 100.0
        assert movement.quantity == 100.0

    @pytest.mark.asyncio
    async def test_remove_stock(self, svc: StockService) -> None:
        await svc.add_stock("p1", 100.0)
        item, movement = await svc.remove_stock("p1", 30.0)
        assert item.current_quantity == 70.0

    @pytest.mark.asyncio
    async def test_remove_insufficient(self, svc: StockService) -> None:
        await svc.add_stock("p1", 10.0)
        with pytest.raises(InsufficientStockError):
            await svc.remove_stock("p1", 20.0)

    @pytest.mark.asyncio
    async def test_add_stock_negative(self, svc: StockService) -> None:
        with pytest.raises(NegativeQuantityError):
            await svc.add_stock("p1", -5.0)

    @pytest.mark.asyncio
    async def test_adjust_stock(self, svc: StockService) -> None:
        await svc.add_stock("p1", 100.0)
        item, adj = await svc.adjust_stock(
            "p1", 80.0, AdjustmentReason.CORRECTION
        )
        assert item.current_quantity == 80.0
        assert adj.adjustment_quantity == -20.0

    @pytest.mark.asyncio
    async def test_adjust_negative(self, svc: StockService) -> None:
        with pytest.raises(NegativeQuantityError):
            await svc.adjust_stock("p1", -5.0, AdjustmentReason.CORRECTION)

    @pytest.mark.asyncio
    async def test_set_opening_balance(self, svc: StockService) -> None:
        balance = await svc.set_opening_balance("p1", 200.0)
        assert balance.quantity == 200.0
        item = await svc.get_item("p1")
        assert item is not None
        assert item.current_quantity == 200.0

    @pytest.mark.asyncio
    async def test_reserve_stock(self, svc: StockService) -> None:
        await svc.add_stock("p1", 100.0)
        item = await svc.reserve_stock("p1", 20.0)
        assert item.reserved_quantity == 20.0
        assert item.available_quantity == 80.0

    @pytest.mark.asyncio
    async def test_release_reservation(self, svc: StockService) -> None:
        await svc.add_stock("p1", 100.0)
        await svc.reserve_stock("p1", 20.0)
        item = await svc.release_reservation("p1", 10.0)
        assert item.reserved_quantity == 10.0

    @pytest.mark.asyncio
    async def test_get_movements(self, svc: StockService) -> None:
        await svc.add_stock("p1", 50.0)
        await svc.remove_stock("p1", 10.0)
        movements = await svc.get_movements("p1")
        assert len(movements) == 2

    @pytest.mark.asyncio
    async def test_get_low_stock(self, svc: StockService) -> None:
        await svc.get_or_create_item("p1", low_stock_level=10.0)
        await svc.add_stock("p1", 5.0)
        low = await svc.get_low_stock()
        assert len(low) == 1


# =========================================================================
# InventoryService (Orchestrator)
# =========================================================================

class TestInventoryService:
    @pytest.mark.asyncio
    async def test_get_dashboard(self) -> None:
        svc = InventoryService()
        await svc.categories.create("Beverages")
        await svc.suppliers.create("Acme Corp")
        await svc.products.create(sku="WH-001", name="Widget")
        dash = await svc.get_dashboard()
        assert dash["total_products"] == 1
        assert dash["total_categories"] == 1
        assert dash["total_suppliers"] == 1
