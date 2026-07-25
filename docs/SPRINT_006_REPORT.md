# Sprint 006 Report: Retail Commerce Foundation

**Date:** July 25, 2026
**Status:** Complete
**Tests:** 172 new | 616 total
**Lint:** Ruff clean (0 errors)

---

## Objective

Build the first business capability — **Inventory** — providing the retail commerce foundation that future capabilities (Purchasing, Sales, Pricing, Customers, Reports) will extend.

## Architecture Decisions

### Package Structure
```
capabilities/inventory/
├── api/            FastAPI router with 20+ endpoints
├── application/    Reserved for future use cases (CQRS)
├── domain/         10 entities, 13 events, 10 exceptions, 5 future stubs
├── events/         EventBus handler registration
├── infrastructure/ AI insights stub
├── repositories/   6 repository implementations (in-memory)
├── services/       5 service classes
├── validators/     Product and stock validation
└── README.md
```

### Key Decisions

1. **Plain classes over dataclasses for core entities** — Product, Category, Supplier, InventoryItem use plain `__init__` classes for maximum control over initialization and validation. Value objects (Brand, UnitOfMeasure) are lightweight.

2. **Repository wrapping InMemoryRepository** — Each domain repo wraps `InMemoryRepository[T]` from the core framework, adding domain-specific query methods (get_by_sku, get_by_name, etc.).

3. **Service-per-aggregate** — ProductService, CategoryService, SupplierService, StockService each own one aggregate. InventoryService orchestrates them.

4. **Event-driven audit** — All mutations publish events. A single handler registration writes to AuditService and increments MetricsService counters. No business logic in core.

5. **Stock as separate entity** — InventoryItem is separate from Product. This allows a product to exist without stock, and stock to be managed independently.

6. **Future stubs with real interfaces** — PurchaseOrder, SalesOrder, PriceList, Customer, InventoryInsights are concrete stubs that can be tested, not empty ABCs.

## Entities Created

| Entity | Fields | Purpose |
|--------|--------|---------|
| **Product** | sku, name, barcode, category_id, brand_id, supplier_id, unit_id, description, cost_price, selling_price, status, image_url, tags, metadata | Core product definition |
| **Category** | name, parent_id, description, display_order, is_active | Hierarchical categories |
| **Supplier** | company_name, contact_name, phone, email, gst_number, address, status | Supplier management |
| **InventoryItem** | product_id, current_quantity, reserved_quantity, low_stock_level, reorder_level | Stock tracking |
| **Brand** | name | Product brand (value object) |
| **UnitOfMeasure** | name, abbreviation | Units (value object) |
| **StockMovement** | product_id, movement_type, quantity, reference, notes, user_id | Immutable stock history |
| **StockAdjustment** | product_id, previous_quantity, new_quantity, reason, notes | Stock corrections |
| **OpeningBalance** | product_id, quantity, date, notes | Initial stock |
| **ReorderRule** | product_id, reorder_level, reorder_quantity, preferred_supplier_id, lead_time_days | Reorder automation |

### Future Stubs
- `PurchaseOrder` (Purchasing capability)
- `SalesOrder` (Sales capability)
- `PriceList` (Pricing capability)
- `Customer` (Customers capability)
- `InventoryInsights` (AI capability)

## Services Created

| Service | Methods | Description |
|---------|---------|-------------|
| **InventoryService** | get_dashboard() | Top-level orchestrator |
| **ProductService** | create, get, update, delete, list_all, get_active, activate, deactivate, discontinue | Product CRUD + validation |
| **CategoryService** | create, get, update, delete, list_all, get_children, get_root_categories | Category CRUD + hierarchy |
| **SupplierService** | create, get, update, delete, list_all, get_active, deactivate, activate | Supplier CRUD |
| **StockService** | add_stock, remove_stock, adjust_stock, set_opening_balance, reserve_stock, release_reservation, get_low_stock, get_needing_reorder, get_movements, get_adjustments | Stock operations |

## API Endpoints (20+)

| Group | Endpoints |
|-------|-----------|
| Products | GET/POST /products, GET/PUT/DELETE /products/{id} |
| Categories | GET/POST /categories, GET/PUT/DELETE /categories/{id} |
| Suppliers | GET/POST /suppliers, GET/PUT/DELETE /suppliers/{id} |
| Stock | GET /stock/low, GET/POST /stock/{id}/*, GET /stock/{id}/movements |
| Other | GET /dashboard, GET /permissions |

## Validation Rules

- **DuplicateSKUError** — SKU uniqueness enforced at service and validator level
- **DuplicateBarcodeError** — Barcode uniqueness enforced
- **InvalidPriceError** — Negative cost/selling prices rejected
- **DuplicateCategoryError** — Category names unique within parent scope
- **DuplicateSupplierError** — Company names unique
- **NegativeQuantityError** — Stock quantities must be non-negative
- **InsufficientStockError** — Cannot remove more than available

## Events Published

13 event types covering all CRUD operations and stock movements:
`category_created/updated/deleted`, `product_created/updated/deleted`,
`supplier_created/updated/deleted`, `stock_added/removed/adjusted`, `low_stock_detected`

## Security

4 permissions defined: `Inventory.View`, `Inventory.Create`, `Inventory.Edit`, `Inventory.Delete`

Exposed via `/api/v1/inventory/permissions` endpoint. Integration with PermissionManager deferred to Sprint 007 (JWT middleware).

## Audit & Metrics

Event handlers automatically:
- Record audit entries for all inventory events
- Increment metrics counters (`inventory.events.*`)

## Test Coverage

| Test File | Tests | Coverage Area |
|-----------|-------|---------------|
| test_inventory_entities.py | 33 | All 10 entities + value objects |
| test_inventory_repos.py | 24 | All 6 repositories |
| test_inventory_services.py | 34 | All 5 services + orchestrator |
| test_inventory_validators_events.py | 29 | Validators, events, future stubs, AI insights |
| test_inventory_api.py | 52 | All API endpoints + full lifecycle |
| **Total** | **172** | |

**Total project: 616 tests, 0 failures, Ruff lint clean.**

## Integration with Core

- Wired into `main.py` via `app.include_router(inventory_router)`
- Fixed `/routes` endpoint to handle included routers
- Uses core `EventBus` for event publication
- Uses core `AuditService` for audit logging
- Uses core `MetricsService` for metrics tracking
- Uses core `InMemoryRepository[T]` for data access

## Known Limitations

1. **In-memory storage only** — All data is lost on restart. PostgreSQL integration deferred to Sprint 008.
2. **No JWT authentication** — Endpoints are unprotected. JWT middleware deferred to Sprint 007.
3. **No pagination on list endpoints** — All list endpoints return full results. Pagination support deferred.
4. **No multi-tenant scoping** — Inventory data is not scoped to organizations/workspaces. Tenant integration deferred.
5. **Stub AI insights** — Real ML models not yet implemented.
6. **No image upload** — image_url is stored but images are not uploaded.
7. **No barcode scanning integration** — Barcode is a text field only.

## Recommendations for Sprint 007

1. **JWT Authentication Middleware** — Secure all inventory endpoints with token-based auth
2. **Permission Enforcement** — Wire Inventory.View/Create/Edit/Delete to PermissionManager
3. **Pagination** — Add PageRequest/PageResult to all list endpoints
4. **Product Search** — Full-text search across SKU, name, description, tags
5. **Stock Alerts** — Email/webhook notifications for low stock
6. **Category Tree API** — Return nested category tree structure
7. **Bulk Operations** — Bulk product import/export (CSV/Excel)
8. **Audit Query API** — Query inventory-specific audit history
