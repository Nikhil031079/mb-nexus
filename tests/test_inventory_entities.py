"""Tests for Inventory domain entities."""

from __future__ import annotations

import pytest

from app.capabilities.inventory.domain.entities import (
    AdjustmentReason,
    Brand,
    Category,
    InventoryItem,
    OpeningBalance,
    Product,
    ProductStatus,
    ReorderRule,
    StockAdjustment,
    StockMovement,
    StockMovementType,
    Supplier,
    SupplierStatus,
    UnitOfMeasure,
)


class TestBrand:
    def test_create(self) -> None:
        b = Brand(name="Acme")
        assert b.name == "Acme"
        assert b.id

    def test_equality(self) -> None:
        b1 = Brand(name="Acme", id="x")
        b2 = Brand(name="Acme", id="x")
        assert b1 == b2

    def test_hash(self) -> None:
        b1 = Brand(name="Acme")
        b2 = Brand(name="acme")
        assert hash(b1) == hash(b2)

    def test_repr(self) -> None:
        b = Brand(name="Acme")
        assert "Acme" in repr(b)


class TestUnitOfMeasure:
    def test_create(self) -> None:
        u = UnitOfMeasure(name="Kilogram", abbreviation="kg")
        assert u.name == "Kilogram"
        assert u.abbreviation == "kg"

    def test_equality(self) -> None:
        u1 = UnitOfMeasure(name="Kilogram", abbreviation="kg", id="x")
        u2 = UnitOfMeasure(name="Kilogram", abbreviation="kg", id="x")
        assert u1 == u2

    def test_hash(self) -> None:
        u1 = UnitOfMeasure(name="Kilogram", abbreviation="kg")
        u2 = UnitOfMeasure(name="kilogram", abbreviation="kg")
        assert hash(u1) == hash(u2)


class TestCategory:
    def test_create(self) -> None:
        c = Category(name="Beverages")
        assert c.name == "Beverages"
        assert c.parent_id is None
        assert c.is_active is True

    def test_hierarchy(self) -> None:
        Category(name="Food", id="p1")
        child = Category(name="Snacks", parent_id="p1")
        assert child.parent_id == "p1"

    def test_deactivate_activate(self) -> None:
        c = Category(name="Test")
        c.deactivate()
        assert c.is_active is False
        c.activate()
        assert c.is_active is True

    def test_display_order(self) -> None:
        c = Category(name="Test", display_order=5)
        assert c.display_order == 5

    def test_equality(self) -> None:
        c1 = Category(name="Test", id="x")
        c2 = Category(name="Test", id="x")
        assert c1 == c2

    def test_hash(self) -> None:
        c = Category(name="Test", id="x")
        assert hash(c) == hash("x")


class TestSupplier:
    def test_create(self) -> None:
        s = Supplier(company_name="Acme Corp")
        assert s.company_name == "Acme Corp"
        assert s.status == SupplierStatus.ACTIVE

    def test_deactivate(self) -> None:
        s = Supplier(company_name="Acme Corp")
        s.deactivate()
        assert s.status == SupplierStatus.INACTIVE

    def test_activate(self) -> None:
        s = Supplier(company_name="Acme Corp")
        s.deactivate()
        s.activate()
        assert s.status == SupplierStatus.ACTIVE

    def test_equality(self) -> None:
        s1 = Supplier(company_name="Acme", id="x")
        s2 = Supplier(company_name="Acme", id="x")
        assert s1 == s2


class TestProduct:
    def test_create(self) -> None:
        p = Product(sku="WH-001", name="Widget")
        assert p.sku == "WH-001"
        assert p.name == "Widget"
        assert p.status == ProductStatus.DRAFT

    def test_sku_uppercase(self) -> None:
        p = Product(sku="wh-001", name="Widget")
        assert p.sku == "WH-001"

    def test_margin(self) -> None:
        p = Product(sku="WH-001", name="Widget", cost_price=10.0, selling_price=15.0)
        assert p.margin == 50.0

    def test_margin_zero_cost(self) -> None:
        p = Product(sku="WH-001", name="Widget", cost_price=0.0, selling_price=15.0)
        assert p.margin == 0.0

    def test_activate_deactivate(self) -> None:
        p = Product(sku="WH-001", name="Widget")
        p.activate()
        assert p.status == ProductStatus.ACTIVE
        p.deactivate()
        assert p.status == ProductStatus.INACTIVE
        p.discontinue()
        assert p.status == ProductStatus.DISCONTINUED

    def test_tags_and_metadata(self) -> None:
        p = Product(sku="WH-001", name="Widget", tags=["tag1"], metadata={"k": "v"})
        assert p.tags == ["tag1"]
        assert p.metadata == {"k": "v"}

    def test_equality(self) -> None:
        p1 = Product(sku="WH-001", name="Widget", id="x")
        p2 = Product(sku="WH-001", name="Widget", id="x")
        assert p1 == p2


class TestInventoryItem:
    def test_create(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=100.0)
        assert item.product_id == "p1"
        assert item.current_quantity == 100.0

    def test_available_quantity(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=50.0, reserved_quantity=10.0)
        assert item.available_quantity == 40.0

    def test_available_never_negative(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=0.0, reserved_quantity=10.0)
        assert item.available_quantity == 0.0

    def test_is_low_stock(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=5.0, low_stock_level=10.0)
        assert item.is_low_stock is True

    def test_not_low_stock(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=15.0, low_stock_level=10.0)
        assert item.is_low_stock is False

    def test_needs_reorder(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0, reorder_level=20.0)
        assert item.needs_reorder is True

    def test_add_stock(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0)
        item.add_stock(5.0)
        assert item.current_quantity == 15.0
        assert item.last_movement_at is not None

    def test_add_stock_negative_raises(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0)
        with pytest.raises(ValueError):
            item.add_stock(-5.0)

    def test_remove_stock(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0)
        item.remove_stock(3.0)
        assert item.current_quantity == 7.0

    def test_remove_stock_insufficient(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=5.0)
        with pytest.raises(ValueError, match="Insufficient"):
            item.remove_stock(10.0)

    def test_remove_stock_negative_raises(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0)
        with pytest.raises(ValueError):
            item.remove_stock(-3.0)

    def test_reserve(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0)
        item.reserve(3.0)
        assert item.reserved_quantity == 3.0
        assert item.available_quantity == 7.0

    def test_reserve_insufficient(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=2.0)
        with pytest.raises(ValueError, match="Insufficient"):
            item.reserve(5.0)

    def test_release_reservation(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0, reserved_quantity=5.0)
        item.release_reservation(3.0)
        assert item.reserved_quantity == 2.0

    def test_release_reservation_never_negative(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0, reserved_quantity=2.0)
        item.release_reservation(5.0)
        assert item.reserved_quantity == 0.0

    def test_adjust(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0)
        item.adjust(50.0)
        assert item.current_quantity == 50.0

    def test_adjust_negative_raises(self) -> None:
        item = InventoryItem(product_id="p1", current_quantity=10.0)
        with pytest.raises(ValueError):
            item.adjust(-5.0)


class TestStockMovement:
    def test_create(self) -> None:
        m = StockMovement(product_id="p1", movement_type=StockMovementType.PURCHASE, quantity=10.0)
        assert m.product_id == "p1"
        assert m.movement_type == StockMovementType.PURCHASE
        assert m.quantity == 10.0


class TestStockAdjustment:
    def test_create(self) -> None:
        a = StockAdjustment(
            product_id="p1",
            previous_quantity=10.0,
            new_quantity=15.0,
            reason=AdjustmentReason.CORRECTION,
        )
        assert a.adjustment_quantity == 5.0


class TestOpeningBalance:
    def test_create(self) -> None:
        b = OpeningBalance(product_id="p1", quantity=100.0)
        assert b.product_id == "p1"
        assert b.quantity == 100.0


class TestReorderRule:
    def test_create(self) -> None:
        r = ReorderRule(product_id="p1", reorder_level=10.0, reorder_quantity=50.0)
        assert r.product_id == "p1"
        assert r.is_active is True

    def test_deactivate_activate(self) -> None:
        r = ReorderRule(product_id="p1", reorder_level=10.0, reorder_quantity=50.0)
        r.deactivate()
        assert r.is_active is False
        r.activate()
        assert r.is_active is True
