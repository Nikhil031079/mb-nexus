"""Tests for Inventory validators and events."""

from __future__ import annotations

import pytest

from app.capabilities.inventory.domain.entities import (
    InventoryItem,
    Product,
)
from app.capabilities.inventory.domain.events import (
    CategoryCreated,
    LowStockDetected,
    ProductCreated,
    StockAdded,
    SupplierCreated,
)
from app.capabilities.inventory.domain.exceptions import (
    DuplicateBarcodeError,
    DuplicateSKUError,
    InsufficientStockError,
    InvalidPriceError,
    NegativeQuantityError,
)
from app.capabilities.inventory.domain.future import (
    Customer,
    PriceList,
    PurchaseOrder,
    SalesOrder,
)
from app.capabilities.inventory.infrastructure.ai_insights import DefaultInventoryInsights
from app.capabilities.inventory.repositories.product_repo import ProductRepository
from app.capabilities.inventory.validators.product_validators import ProductValidator
from app.capabilities.inventory.validators.stock_validators import StockValidator

# =========================================================================
# ProductValidator
# =========================================================================

class TestProductValidator:
    @pytest.mark.asyncio
    async def test_sku_unique(self) -> None:
        repo = ProductRepository()
        validator = ProductValidator(repo)
        await validator.validate_sku_unique("WH-001")

    @pytest.mark.asyncio
    async def test_sku_duplicate(self) -> None:
        repo = ProductRepository()
        await repo.add(Product(sku="WH-001", name="Widget", id="p1"))
        validator = ProductValidator(repo)
        with pytest.raises(DuplicateSKUError):
            await validator.validate_sku_unique("WH-001")

    @pytest.mark.asyncio
    async def test_sku_duplicate_exclude_self(self) -> None:
        repo = ProductRepository()
        await repo.add(Product(sku="WH-001", name="Widget", id="p1"))
        validator = ProductValidator(repo)
        await validator.validate_sku_unique("WH-001", exclude_id="p1")

    @pytest.mark.asyncio
    async def test_barcode_unique(self) -> None:
        repo = ProductRepository()
        validator = ProductValidator(repo)
        await validator.validate_barcode_unique("123456")

    @pytest.mark.asyncio
    async def test_barcode_duplicate(self) -> None:
        repo = ProductRepository()
        await repo.add(Product(sku="A", name="A", barcode="123456", id="p1"))
        validator = ProductValidator(repo)
        with pytest.raises(DuplicateBarcodeError):
            await validator.validate_barcode_unique("123456")

    def test_prices_valid(self) -> None:
        ProductValidator.validate_prices(10.0, 15.0)

    def test_prices_negative_cost(self) -> None:
        with pytest.raises(InvalidPriceError):
            ProductValidator.validate_prices(-5.0, 15.0)

    def test_prices_negative_selling(self) -> None:
        with pytest.raises(InvalidPriceError):
            ProductValidator.validate_prices(10.0, -5.0)


# =========================================================================
# StockValidator
# =========================================================================

class TestStockValidator:
    def test_validate_quantity_positive(self) -> None:
        StockValidator.validate_quantity(10.0)

    def test_validate_quantity_zero(self) -> None:
        with pytest.raises(NegativeQuantityError):
            StockValidator.validate_quantity(0.0)

    def test_validate_quantity_negative(self) -> None:
        with pytest.raises(NegativeQuantityError):
            StockValidator.validate_quantity(-5.0)

    def test_validate_available_stock_ok(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=100.0)
        StockValidator.validate_available_stock(item, 50.0)

    def test_validate_available_stock_insufficient(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=5.0)
        with pytest.raises(InsufficientStockError) as exc_info:
            StockValidator.validate_available_stock(item, 10.0)
        assert exc_info.value.available == 5.0
        assert exc_info.value.requested == 10.0

    def test_validate_not_negative_ok(self) -> None:
        StockValidator.validate_not_negative(0.0)
        StockValidator.validate_not_negative(10.0)

    def test_validate_not_negative(self) -> None:
        with pytest.raises(NegativeQuantityError):
            StockValidator.validate_not_negative(-5.0)


# =========================================================================
# Events
# =========================================================================

class TestInventoryEvents:
    def test_category_created(self) -> None:
        e = CategoryCreated(entity_type="category", entity_id="c1")
        assert e.event_type == "inventory.category_created"

    def test_product_created(self) -> None:
        e = ProductCreated(entity_type="product", entity_id="p1")
        assert e.event_type == "inventory.product_created"

    def test_supplier_created(self) -> None:
        e = SupplierCreated(entity_type="supplier", entity_id="s1")
        assert e.event_type == "inventory.supplier_created"

    def test_stock_added(self) -> None:
        e = StockAdded(entity_type="inventory_item", entity_id="i1", data={"product_id": "p1"})
        assert e.event_type == "inventory.stock_added"

    def test_low_stock_detected(self) -> None:
        e = LowStockDetected(entity_type="inventory_item", entity_id="i1")
        assert e.event_type == "inventory.low_stock_detected"

    def test_events_frozen(self) -> None:
        e = ProductCreated(entity_type="product", entity_id="p1")
        with pytest.raises(AttributeError):
            e.event_type = "other"


# =========================================================================
# Future Interfaces
# =========================================================================

class TestFutureInterfaces:
    def test_purchase_order(self) -> None:
        po = PurchaseOrder(id="po1", supplier_id="s1")
        assert po.supplier_id == "s1"
        assert po.status == "draft"

    def test_sales_order(self) -> None:
        so = SalesOrder(id="so1", customer_id="c1")
        assert so.customer_id == "c1"

    def test_price_list(self) -> None:
        pl = PriceList(name="Default", currency="USD")
        assert pl.is_default is False

    def test_customer(self) -> None:
        c = Customer(name="Test", email="test@example.com")
        assert c.is_active is True


# =========================================================================
# AI Insights
# =========================================================================

class TestInventoryInsights:
    def test_find_low_stock(self) -> None:
        insights = DefaultInventoryInsights()
        low = InventoryItem(product_id="p1", current_quantity=5.0, low_stock_level=10.0)
        ok = InventoryItem(product_id="p2", current_quantity=50.0, low_stock_level=10.0)
        result = insights.find_low_stock([low, ok])
        assert len(result) == 1
        assert result[0].product_id == "p1"

    def test_find_dead_stock(self) -> None:
        insights = DefaultInventoryInsights()
        dead = InventoryItem(product_id="p1", current_quantity=10.0)
        dead.last_movement_at = None
        result = insights.find_dead_stock([dead])
        assert len(result) == 1

    def test_predict_reorder(self) -> None:
        insights = DefaultInventoryInsights()
        item = InventoryItem(
            product_id="p1", current_quantity=5.0,
            reorder_level=20.0,
        )
        result = insights.predict_reorder(item)
        assert result["needs_reorder"] is True
        assert result["model"] == "stub"

    def test_recommend_purchase(self) -> None:
        insights = DefaultInventoryInsights()
        item = InventoryItem(
            product_id="p1", current_quantity=5.0,
            reorder_level=20.0,
        )
        result = insights.recommend_purchase([item])
        assert result["model"] == "stub"
        assert len(result["recommendations"]) == 1
