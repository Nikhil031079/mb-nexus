"""Tests for Inventory repositories."""

from __future__ import annotations

import pytest

from app.capabilities.inventory.domain.entities import (
    Category,
    InventoryItem,
    Product,
    StockAdjustment,
    StockMovement,
    StockMovementType,
    Supplier,
)
from app.capabilities.inventory.repositories.category_repo import CategoryRepository
from app.capabilities.inventory.repositories.product_repo import ProductRepository
from app.capabilities.inventory.repositories.stock_repo import (
    InventoryItemRepository,
    StockAdjustmentRepository,
    StockMovementRepository,
)
from app.capabilities.inventory.repositories.supplier_repo import SupplierRepository

# =========================================================================
# CategoryRepository
# =========================================================================

class TestCategoryRepository:
    @pytest.mark.asyncio
    async def test_add_and_get(self) -> None:
        repo = CategoryRepository()
        cat = Category(name="Beverages", id="c1")
        await repo.add(cat)
        result = await repo.get_by_id("c1")
        assert result is not None
        assert result.name == "Beverages"

    @pytest.mark.asyncio
    async def test_get_nonexistent(self) -> None:
        repo = CategoryRepository()
        assert await repo.get_by_id("none") is None

    @pytest.mark.asyncio
    async def test_list(self) -> None:
        repo = CategoryRepository()
        await repo.add(Category(name="A", id="a"))
        await repo.add(Category(name="B", id="b"))
        page = await repo.list()
        assert page.total_count == 2

    @pytest.mark.asyncio
    async def test_exists(self) -> None:
        repo = CategoryRepository()
        await repo.add(Category(name="Test", id="t"))
        assert await repo.exists("t") is True
        assert await repo.exists("no") is False

    @pytest.mark.asyncio
    async def test_delete(self) -> None:
        repo = CategoryRepository()
        await repo.add(Category(name="Test", id="t"))
        assert await repo.delete("t") is True
        assert await repo.exists("t") is False

    @pytest.mark.asyncio
    async def test_delete_nonexistent(self) -> None:
        repo = CategoryRepository()
        assert await repo.delete("no") is False

    @pytest.mark.asyncio
    async def test_update(self) -> None:
        repo = CategoryRepository()
        cat = Category(name="Old", id="c1")
        await repo.add(cat)
        cat.name = "New"
        await repo.update(cat)
        result = await repo.get_by_id("c1")
        assert result is not None
        assert result.name == "New"

    @pytest.mark.asyncio
    async def test_get_by_name(self) -> None:
        repo = CategoryRepository()
        await repo.add(Category(name="Beverages", id="c1"))
        result = await repo.get_by_name("beverages")
        assert result is not None

    @pytest.mark.asyncio
    async def test_get_children(self) -> None:
        repo = CategoryRepository()
        await repo.add(Category(name="Food", id="p1"))
        await repo.add(Category(name="Snacks", parent_id="p1", id="c1"))
        await repo.add(Category(name="Drinks", parent_id="p1", id="c2"))
        children = await repo.get_children("p1")
        assert len(children) == 2

    @pytest.mark.asyncio
    async def test_get_active(self) -> None:
        repo = CategoryRepository()
        cat = Category(name="Test", id="c1")
        cat.is_active = False
        await repo.add(cat)
        active = await repo.get_active()
        assert len(active) == 0


# =========================================================================
# ProductRepository
# =========================================================================

class TestProductRepository:
    @pytest.mark.asyncio
    async def test_add_and_get(self) -> None:
        repo = ProductRepository()
        p = Product(sku="WH-001", name="Widget", id="p1")
        await repo.add(p)
        result = await repo.get_by_id("p1")
        assert result is not None
        assert result.sku == "WH-001"

    @pytest.mark.asyncio
    async def test_get_by_sku(self) -> None:
        repo = ProductRepository()
        await repo.add(Product(sku="WH-001", name="Widget", id="p1"))
        result = await repo.get_by_sku("wh-001")
        assert result is not None
        assert result.id == "p1"

    @pytest.mark.asyncio
    async def test_get_by_barcode(self) -> None:
        repo = ProductRepository()
        await repo.add(Product(sku="WH-001", name="Widget", barcode="123456", id="p1"))
        result = await repo.get_by_barcode("123456")
        assert result is not None

    @pytest.mark.asyncio
    async def test_get_by_category(self) -> None:
        repo = ProductRepository()
        await repo.add(Product(sku="A", name="A", category_id="cat1", id="a"))
        await repo.add(Product(sku="B", name="B", category_id="cat2", id="b"))
        results = await repo.get_by_category("cat1")
        assert len(results) == 1

    @pytest.mark.asyncio
    async def test_get_by_supplier(self) -> None:
        repo = ProductRepository()
        await repo.add(Product(sku="A", name="A", supplier_id="s1", id="a"))
        await repo.add(Product(sku="B", name="B", supplier_id="s2", id="b"))
        results = await repo.get_by_supplier("s1")
        assert len(results) == 1

    @pytest.mark.asyncio
    async def test_sku_exists(self) -> None:
        repo = ProductRepository()
        await repo.add(Product(sku="WH-001", name="Widget", id="p1"))
        assert await repo.sku_exists("WH-001") is True
        assert await repo.sku_exists("WH-001", exclude_id="p1") is False
        assert await repo.sku_exists("WH-999") is False

    @pytest.mark.asyncio
    async def test_barcode_exists(self) -> None:
        repo = ProductRepository()
        await repo.add(Product(sku="A", name="A", barcode="123", id="p1"))
        assert await repo.barcode_exists("123") is True
        assert await repo.barcode_exists("") is False
        assert await repo.barcode_exists("123", exclude_id="p1") is False


# =========================================================================
# SupplierRepository
# =========================================================================

class TestSupplierRepository:
    @pytest.mark.asyncio
    async def test_add_and_get(self) -> None:
        repo = SupplierRepository()
        s = Supplier(company_name="Acme Corp", id="s1")
        await repo.add(s)
        result = await repo.get_by_id("s1")
        assert result is not None
        assert result.company_name == "Acme Corp"

    @pytest.mark.asyncio
    async def test_get_by_company_name(self) -> None:
        repo = SupplierRepository()
        await repo.add(Supplier(company_name="Acme Corp", id="s1"))
        result = await repo.get_by_company_name("acme corp")
        assert result is not None

    @pytest.mark.asyncio
    async def test_company_name_exists(self) -> None:
        repo = SupplierRepository()
        await repo.add(Supplier(company_name="Acme Corp", id="s1"))
        assert await repo.company_name_exists("Acme Corp") is True
        assert await repo.company_name_exists("Acme Corp", exclude_id="s1") is False

    @pytest.mark.asyncio
    async def test_get_active(self) -> None:
        repo = SupplierRepository()
        s = Supplier(company_name="Acme", id="s1")
        s.status = s.status.__class__.INACTIVE
        await repo.add(s)
        active = await repo.get_active()
        assert len(active) == 0


# =========================================================================
# Stock Repositories
# =========================================================================

class TestInventoryItemRepository:
    @pytest.mark.asyncio
    async def test_add_and_get(self) -> None:
        repo = InventoryItemRepository()
        item = InventoryItem(product_id="p1", id="i1")
        await repo.add(item)
        result = await repo.get_by_id("i1")
        assert result is not None
        assert result.product_id == "p1"

    @pytest.mark.asyncio
    async def test_get_by_product_id(self) -> None:
        repo = InventoryItemRepository()
        await repo.add(InventoryItem(product_id="p1", id="i1"))
        result = await repo.get_by_product_id("p1")
        assert result is not None

    @pytest.mark.asyncio
    async def test_get_low_stock(self) -> None:
        repo = InventoryItemRepository()
        item = InventoryItem(product_id="p1", id="i1", current_quantity=3.0, low_stock_level=10.0)
        await repo.add(item)
        low = await repo.get_low_stock()
        assert len(low) == 1


class TestStockMovementRepository:
    @pytest.mark.asyncio
    async def test_add_and_get(self) -> None:
        repo = StockMovementRepository()
        m = StockMovement(product_id="p1", movement_type=StockMovementType.PURCHASE, quantity=10.0)
        await repo.add(m)
        result = await repo.get_by_id(m.id)
        assert result is not None

    @pytest.mark.asyncio
    async def test_get_by_product(self) -> None:
        repo = StockMovementRepository()
        m = StockMovement(product_id="p1", movement_type=StockMovementType.PURCHASE, quantity=10.0)
        await repo.add(m)
        results = await repo.get_by_product("p1")
        assert len(results) == 1


class TestStockAdjustmentRepository:
    @pytest.mark.asyncio
    async def test_add_and_get(self) -> None:
        from app.capabilities.inventory.domain.entities import AdjustmentReason
        repo = StockAdjustmentRepository()
        a = StockAdjustment(
            product_id="p1", previous_quantity=10.0, new_quantity=15.0,
            reason=AdjustmentReason.CORRECTION,
        )
        await repo.add(a)
        result = await repo.get_by_id(a.id)
        assert result is not None
