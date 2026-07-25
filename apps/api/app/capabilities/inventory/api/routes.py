"""API v1 Inventory endpoints.

RESTful endpoints for products, categories, suppliers, and stock.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.capabilities.inventory.domain.entities import AdjustmentReason
from app.capabilities.inventory.domain.exceptions import InventoryError
from app.capabilities.inventory.services.inventory_service import InventoryService

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])

_service: InventoryService | None = None


def get_service() -> InventoryService:
    global _service
    if _service is None:
        _service = InventoryService()
    return _service


def set_service(svc: InventoryService) -> None:
    global _service
    _service = svc


# =========================================================================
# Dashboard
# =========================================================================

@router.get("/dashboard")
async def get_dashboard() -> dict:
    svc = get_service()
    try:
        data = await svc.get_dashboard()
        return {"success": True, "data": data}
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Categories
# =========================================================================

@router.get("/categories")
async def list_categories() -> dict:
    svc = get_service()
    try:
        cats = await svc.categories.list_all()
        return {
            "success": True,
            "data": [
                {
                    "id": c.id,
                    "name": c.name,
                    "parent_id": c.parent_id,
                    "description": c.description,
                    "display_order": c.display_order,
                    "is_active": c.is_active,
                }
                for c in cats
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/categories")
async def create_category(request: dict) -> dict:
    svc = get_service()
    try:
        cat = await svc.categories.create(
            name=request["name"],
            parent_id=request.get("parent_id"),
            description=request.get("description", ""),
            display_order=request.get("display_order", 0),
        )
        return {
            "success": True,
            "data": {
                "id": cat.id,
                "name": cat.name,
                "parent_id": cat.parent_id,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except KeyError as exc:
        return {"success": False, "error": f"Missing required field: {exc}"}


@router.get("/categories/{category_id}")
async def get_category(category_id: str) -> dict:
    svc = get_service()
    try:
        cat = await svc.categories.get(category_id)
        return {
            "success": True,
            "data": {
                "id": cat.id,
                "name": cat.name,
                "parent_id": cat.parent_id,
                "description": cat.description,
                "display_order": cat.display_order,
                "is_active": cat.is_active,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.put("/categories/{category_id}")
async def update_category(category_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        cat = await svc.categories.update(
            category_id,
            name=request.get("name"),
            description=request.get("description"),
            display_order=request.get("display_order"),
        )
        return {
            "success": True,
            "data": {"id": cat.id, "name": cat.name},
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.delete("/categories/{category_id}")
async def delete_category(category_id: str) -> dict:
    svc = get_service()
    try:
        deleted = await svc.categories.delete(category_id)
        return {"success": deleted}
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Products
# =========================================================================

@router.get("/products")
async def list_products() -> dict:
    svc = get_service()
    try:
        prods = await svc.products.list_all()
        return {
            "success": True,
            "data": [
                {
                    "id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "barcode": p.barcode,
                    "cost_price": p.cost_price,
                    "selling_price": p.selling_price,
                    "status": p.status.value,
                    "category_id": p.category_id,
                    "supplier_id": p.supplier_id,
                }
                for p in prods
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/products")
async def create_product(request: dict) -> dict:
    svc = get_service()
    try:
        product = await svc.products.create(
            sku=request["sku"],
            name=request["name"],
            category_id=request.get("category_id", ""),
            brand_id=request.get("brand_id", ""),
            supplier_id=request.get("supplier_id", ""),
            unit_id=request.get("unit_id", ""),
            description=request.get("description", ""),
            barcode=request.get("barcode", ""),
            cost_price=request.get("cost_price", 0.0),
            selling_price=request.get("selling_price", 0.0),
            image_url=request.get("image_url", ""),
            tags=request.get("tags"),
            metadata=request.get("metadata"),
            initial_stock=request.get("initial_stock", 0.0),
        )
        return {
            "success": True,
            "data": {
                "id": product.id,
                "sku": product.sku,
                "name": product.name,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except KeyError as exc:
        return {"success": False, "error": f"Missing required field: {exc}"}


@router.get("/products/{product_id}")
async def get_product(product_id: str) -> dict:
    svc = get_service()
    try:
        p = await svc.products.get(product_id)
        stock = await svc.stock.get_item(product_id)
        return {
            "success": True,
            "data": {
                "id": p.id,
                "sku": p.sku,
                "name": p.name,
                "barcode": p.barcode,
                "description": p.description,
                "cost_price": p.cost_price,
                "selling_price": p.selling_price,
                "status": p.status.value,
                "category_id": p.category_id,
                "supplier_id": p.supplier_id,
                "image_url": p.image_url,
                "tags": p.tags,
                "stock": {
                    "current": stock.current_quantity if stock else 0,
                    "reserved": stock.reserved_quantity if stock else 0,
                    "available": stock.available_quantity if stock else 0,
                } if stock else None,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.put("/products/{product_id}")
async def update_product(product_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        product = await svc.products.update(
            product_id,
            name=request.get("name"),
            description=request.get("description"),
            category_id=request.get("category_id"),
            brand_id=request.get("brand_id"),
            supplier_id=request.get("supplier_id"),
            cost_price=request.get("cost_price"),
            selling_price=request.get("selling_price"),
            barcode=request.get("barcode"),
            image_url=request.get("image_url"),
            tags=request.get("tags"),
        )
        return {
            "success": True,
            "data": {"id": product.id, "sku": product.sku, "name": product.name},
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.delete("/products/{product_id}")
async def delete_product(product_id: str) -> dict:
    svc = get_service()
    try:
        deleted = await svc.products.delete(product_id)
        return {"success": deleted}
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Suppliers
# =========================================================================

@router.get("/suppliers")
async def list_suppliers() -> dict:
    svc = get_service()
    try:
        sups = await svc.suppliers.list_all()
        return {
            "success": True,
            "data": [
                {
                    "id": s.id,
                    "company_name": s.company_name,
                    "contact_name": s.contact_name,
                    "email": s.email,
                    "phone": s.phone,
                    "status": s.status.value,
                }
                for s in sups
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/suppliers")
async def create_supplier(request: dict) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.create(
            company_name=request["company_name"],
            contact_name=request.get("contact_name", ""),
            phone=request.get("phone", ""),
            email=request.get("email", ""),
            gst_number=request.get("gst_number", ""),
            address=request.get("address", ""),
        )
        return {
            "success": True,
            "data": {"id": supplier.id, "company_name": supplier.company_name},
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except KeyError as exc:
        return {"success": False, "error": f"Missing required field: {exc}"}


@router.get("/suppliers/{supplier_id}")
async def get_supplier(supplier_id: str) -> dict:
    svc = get_service()
    try:
        s = await svc.suppliers.get(supplier_id)
        return {
            "success": True,
            "data": {
                "id": s.id,
                "company_name": s.company_name,
                "contact_name": s.contact_name,
                "phone": s.phone,
                "email": s.email,
                "gst_number": s.gst_number,
                "address": s.address,
                "status": s.status.value,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.put("/suppliers/{supplier_id}")
async def update_supplier(supplier_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.update(
            supplier_id,
            company_name=request.get("company_name"),
            contact_name=request.get("contact_name"),
            phone=request.get("phone"),
            email=request.get("email"),
            gst_number=request.get("gst_number"),
            address=request.get("address"),
        )
        return {
            "success": True,
            "data": {"id": supplier.id, "company_name": supplier.company_name},
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.delete("/suppliers/{supplier_id}")
async def delete_supplier(supplier_id: str) -> dict:
    svc = get_service()
    try:
        deleted = await svc.suppliers.delete(supplier_id)
        return {"success": deleted}
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Stock
# =========================================================================

@router.get("/stock/low")
async def get_low_stock() -> dict:
    svc = get_service()
    try:
        items = await svc.stock.get_low_stock()
        return {
            "success": True,
            "data": [
                {
                    "id": i.id,
                    "product_id": i.product_id,
                    "current_quantity": i.current_quantity,
                    "low_stock_level": i.low_stock_level,
                }
                for i in items
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.get("/stock/{product_id}")
async def get_stock(product_id: str) -> dict:
    svc = get_service()
    try:
        item = await svc.stock.get_item(product_id)
        if item is None:
            return {"success": False, "error": "No stock record for this product"}
        return {
            "success": True,
            "data": {
                "id": item.id,
                "product_id": item.product_id,
                "current_quantity": item.current_quantity,
                "reserved_quantity": item.reserved_quantity,
                "available_quantity": item.available_quantity,
                "low_stock_level": item.low_stock_level,
                "reorder_level": item.reorder_level,
                "is_low_stock": item.is_low_stock,
                "needs_reorder": item.needs_reorder,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/stock/{product_id}/add")
async def add_stock(product_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        item, movement = await svc.stock.add_stock(
            product_id=product_id,
            quantity=request["quantity"],
            reference=request.get("reference", ""),
            notes=request.get("notes", ""),
            user_id=request.get("user_id", ""),
        )
        return {
            "success": True,
            "data": {
                "product_id": product_id,
                "quantity_added": request["quantity"],
                "new_quantity": item.current_quantity,
                "available": item.available_quantity,
                "movement_id": movement.id,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except (KeyError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


@router.post("/stock/{product_id}/remove")
async def remove_stock(product_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        item, movement = await svc.stock.remove_stock(
            product_id=product_id,
            quantity=request["quantity"],
            reference=request.get("reference", ""),
            notes=request.get("notes", ""),
            user_id=request.get("user_id", ""),
        )
        return {
            "success": True,
            "data": {
                "product_id": product_id,
                "quantity_removed": request["quantity"],
                "new_quantity": item.current_quantity,
                "available": item.available_quantity,
                "movement_id": movement.id,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except (KeyError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


@router.post("/stock/{product_id}/adjust")
async def adjust_stock(product_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        item, adjustment = await svc.stock.adjust_stock(
            product_id=product_id,
            new_quantity=request["new_quantity"],
            reason=AdjustmentReason(request.get("reason", "correction")),
            notes=request.get("notes", ""),
            user_id=request.get("user_id", ""),
        )
        return {
            "success": True,
            "data": {
                "product_id": product_id,
                "previous_quantity": adjustment.previous_quantity,
                "new_quantity": item.current_quantity,
                "adjustment": adjustment.adjustment_quantity,
                "reason": adjustment.reason.value,
                "adjustment_id": adjustment.id,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except (KeyError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


@router.get("/stock/{product_id}/movements")
async def get_stock_movements(product_id: str) -> dict:
    svc = get_service()
    try:
        movements = await svc.stock.get_movements(product_id)
        return {
            "success": True,
            "data": [
                {
                    "id": m.id,
                    "product_id": m.product_id,
                    "type": m.movement_type.value,
                    "quantity": m.quantity,
                    "reference": m.reference,
                    "notes": m.notes,
                    "created_at": m.created_at.isoformat(),
                }
                for m in movements
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}



# =========================================================================
# Security: Permissions
# =========================================================================

INVENTORY_PERMISSIONS = [
    {"resource": "inventory", "action": "view"},
    {"resource": "inventory", "action": "create"},
    {"resource": "inventory", "action": "edit"},
    {"resource": "inventory", "action": "delete"},
]


@router.get("/permissions")
async def list_inventory_permissions() -> dict:
    return {"success": True, "data": INVENTORY_PERMISSIONS}
