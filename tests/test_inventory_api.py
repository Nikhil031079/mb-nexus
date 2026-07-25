"""Tests for Inventory API endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.capabilities.inventory.api import routes
from app.capabilities.inventory.services.inventory_service import InventoryService
from app.main import app


@pytest.fixture(autouse=True)
def _reset_service() -> None:
    routes.set_service(InventoryService())
    yield
    routes.set_service(InventoryService())


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


class TestInventoryAPI:
    def test_dashboard(self, client: TestClient) -> None:
        resp = client.get("/api/v1/inventory/dashboard")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True

    # --- Categories ---
    def test_create_category(self, client: TestClient) -> None:
        resp = client.post("/api/v1/inventory/categories", json={"name": "Beverages"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["name"] == "Beverages"

    def test_list_categories(self, client: TestClient) -> None:
        client.post("/api/v1/inventory/categories", json={"name": "Beverages"})
        resp = client.get("/api/v1/inventory/categories")
        assert resp.status_code == 200
        assert len(resp.json()["data"]) >= 1

    def test_get_category(self, client: TestClient) -> None:
        create = client.post("/api/v1/inventory/categories", json={"name": "Beverages"})
        cat_id = create.json()["data"]["id"]
        resp = client.get(f"/api/v1/inventory/categories/{cat_id}")
        assert resp.status_code == 200
        assert resp.json()["data"]["name"] == "Beverages"

    def test_update_category(self, client: TestClient) -> None:
        create = client.post("/api/v1/inventory/categories", json={"name": "Beverages"})
        cat_id = create.json()["data"]["id"]
        resp = client.put(
            f"/api/v1/inventory/categories/{cat_id}",
            json={"name": "Drinks"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["name"] == "Drinks"

    def test_delete_category(self, client: TestClient) -> None:
        create = client.post("/api/v1/inventory/categories", json={"name": "Beverages"})
        cat_id = create.json()["data"]["id"]
        resp = client.delete(f"/api/v1/inventory/categories/{cat_id}")
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    # --- Products ---
    def test_create_product(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/inventory/products",
            json={"sku": "WH-001", "name": "Widget", "selling_price": 9.99},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["sku"] == "WH-001"

    def test_list_products(self, client: TestClient) -> None:
        client.post("/api/v1/inventory/products", json={"sku": "WH-001", "name": "Widget"})
        resp = client.get("/api/v1/inventory/products")
        assert resp.status_code == 200
        assert len(resp.json()["data"]) >= 1

    def test_get_product(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/products",
            json={"sku": "WH-001", "name": "Widget"},
        )
        prod_id = create.json()["data"]["id"]
        resp = client.get(f"/api/v1/inventory/products/{prod_id}")
        assert resp.status_code == 200
        assert resp.json()["data"]["sku"] == "WH-001"

    def test_update_product(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/products",
            json={"sku": "WH-001", "name": "Widget"},
        )
        prod_id = create.json()["data"]["id"]
        resp = client.put(
            f"/api/v1/inventory/products/{prod_id}",
            json={"name": "Super Widget", "selling_price": 19.99},
        )
        assert resp.status_code == 200

    def test_delete_product(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/products",
            json={"sku": "WH-001", "name": "Widget"},
        )
        prod_id = create.json()["data"]["id"]
        resp = client.delete(f"/api/v1/inventory/products/{prod_id}")
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_create_product_missing_sku(self, client: TestClient) -> None:
        resp = client.post("/api/v1/inventory/products", json={"name": "Widget"})
        assert resp.status_code == 200
        assert resp.json()["success"] is False

    # --- Suppliers ---
    def test_create_supplier(self, client: TestClient) -> None:
        resp = client.post(
            "/api/v1/inventory/suppliers",
            json={"company_name": "Acme Corp", "email": "info@acme.com"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["company_name"] == "Acme Corp"

    def test_list_suppliers(self, client: TestClient) -> None:
        client.post("/api/v1/inventory/suppliers", json={"company_name": "Acme"})
        resp = client.get("/api/v1/inventory/suppliers")
        assert resp.status_code == 200

    def test_get_supplier(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/suppliers",
            json={"company_name": "Acme Corp"},
        )
        sup_id = create.json()["data"]["id"]
        resp = client.get(f"/api/v1/inventory/suppliers/{sup_id}")
        assert resp.status_code == 200

    def test_update_supplier(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/suppliers",
            json={"company_name": "Acme Corp"},
        )
        sup_id = create.json()["data"]["id"]
        resp = client.put(
            f"/api/v1/inventory/suppliers/{sup_id}",
            json={"company_name": "Acme Inc"},
        )
        assert resp.status_code == 200

    def test_delete_supplier(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/suppliers",
            json={"company_name": "Acme Corp"},
        )
        sup_id = create.json()["data"]["id"]
        resp = client.delete(f"/api/v1/inventory/suppliers/{sup_id}")
        assert resp.status_code == 200

    # --- Stock ---
    def test_add_stock(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/products",
            json={"sku": "WH-001", "name": "Widget"},
        )
        prod_id = create.json()["data"]["id"]
        resp = client.post(
            f"/api/v1/inventory/stock/{prod_id}/add",
            json={"quantity": 100.0},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["quantity_added"] == 100.0

    def test_remove_stock(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/products",
            json={"sku": "WH-001", "name": "Widget"},
        )
        prod_id = create.json()["data"]["id"]
        client.post(
            f"/api/v1/inventory/stock/{prod_id}/add",
            json={"quantity": 100.0},
        )
        resp = client.post(
            f"/api/v1/inventory/stock/{prod_id}/remove",
            json={"quantity": 30.0},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["quantity_removed"] == 30.0

    def test_adjust_stock(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/products",
            json={"sku": "WH-001", "name": "Widget"},
        )
        prod_id = create.json()["data"]["id"]
        client.post(
            f"/api/v1/inventory/stock/{prod_id}/add",
            json={"quantity": 100.0},
        )
        resp = client.post(
            f"/api/v1/inventory/stock/{prod_id}/adjust",
            json={"new_quantity": 80.0, "reason": "correction"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["new_quantity"] == 80.0

    def test_get_stock_movements(self, client: TestClient) -> None:
        create = client.post(
            "/api/v1/inventory/products",
            json={"sku": "WH-001", "name": "Widget"},
        )
        prod_id = create.json()["data"]["id"]
        client.post(
            f"/api/v1/inventory/stock/{prod_id}/add",
            json={"quantity": 50.0},
        )
        resp = client.get(f"/api/v1/inventory/stock/{prod_id}/movements")
        assert resp.status_code == 200
        assert len(resp.json()["data"]) >= 1

    def test_get_low_stock(self, client: TestClient) -> None:
        resp = client.get("/api/v1/inventory/stock/low")
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_get_stock_nonexistent(self, client: TestClient) -> None:
        resp = client.get("/api/v1/inventory/stock/nonexistent")
        assert resp.status_code == 200
        assert resp.json()["success"] is False

    # --- Permissions ---
    def test_list_permissions(self, client: TestClient) -> None:
        resp = client.get("/api/v1/inventory/permissions")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["data"]) == 4

    # --- Full lifecycle ---
    def test_full_product_lifecycle(self, client: TestClient) -> None:
        # Create category
        cat = client.post(
            "/api/v1/inventory/categories", json={"name": "Electronics"}
        )
        cat_id = cat.json()["data"]["id"]

        # Create supplier
        sup = client.post(
            "/api/v1/inventory/suppliers",
            json={"company_name": "Tech Supply Co"},
        )
        sup_id = sup.json()["data"]["id"]

        # Create product
        prod = client.post(
            "/api/v1/inventory/products",
            json={
                "sku": "ELEC-001",
                "name": "USB Cable",
                "category_id": cat_id,
                "supplier_id": sup_id,
                "cost_price": 2.0,
                "selling_price": 9.99,
            },
        )
        prod_id = prod.json()["data"]["id"]

        # Add stock
        client.post(
            f"/api/v1/inventory/stock/{prod_id}/add",
            json={"quantity": 200.0},
        )

        # Get product with stock
        detail = client.get(f"/api/v1/inventory/products/{prod_id}")
        assert detail.json()["data"]["stock"]["current"] == 200.0

        # Remove stock
        client.post(
            f"/api/v1/inventory/stock/{prod_id}/remove",
            json={"quantity": 50.0},
        )

        # Verify stock
        stock = client.get(f"/api/v1/inventory/stock/{prod_id}")
        assert stock.json()["data"]["current_quantity"] == 150.0

        # Dashboard
        dash = client.get("/api/v1/inventory/dashboard")
        assert dash.json()["data"]["total_products"] >= 1
