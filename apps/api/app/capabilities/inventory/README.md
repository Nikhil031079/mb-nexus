# Inventory Capability

Retail commerce foundation for MB Nexus.

## Overview

The Inventory capability provides product management, category hierarchy, supplier tracking, and stock control. It is the first business capability built on the MB Nexus platform.

## Architecture

```
capabilities/inventory/
├── api/            REST endpoints (/api/v1/inventory/*)
├── application/    Application layer (future use cases)
├── domain/         Domain entities, events, exceptions, future stubs
├── events/         Event handler registration
├── infrastructure/ AI insights (stub)
├── repositories/   Data access (in-memory, future PostgreSQL)
├── services/       Business logic
├── validators/     Validation rules
└── tests/          Unit tests
```

## Domain Entities

### Core Entities
| Entity | Description |
|--------|-------------|
| `Product` | SKU, name, barcode, pricing, status, tags, metadata |
| `Category` | Hierarchical categories with parent/child support |
| `Supplier` | Company details, contact info, GST, address |
| `InventoryItem` | Stock record: current, reserved, available quantities |
| `Brand` | Product brand (value object) |
| `UnitOfMeasure` | Units: kg, pcs, ltr, etc. (value object) |

### Stock Entities
| Entity | Description |
|--------|-------------|
| `StockMovement` | Immutable record of stock in/out |
| `StockAdjustment` | Stock correction with reason |
| `OpeningBalance` | Initial stock at a point in time |
| `ReorderRule` | Reorder level, quantity, lead time |

### Future Stubs (Interfaces Only)
| Entity | Capability |
|--------|-----------|
| `PurchaseOrder` | Purchasing |
| `SalesOrder` | Sales |
| `PriceList` | Pricing |
| `Customer` | Customers |

## API Endpoints

### Products
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/inventory/products` | List all products |
| POST | `/api/v1/inventory/products` | Create product |
| GET | `/api/v1/inventory/products/{id}` | Get product with stock |
| PUT | `/api/v1/inventory/products/{id}` | Update product |
| DELETE | `/api/v1/inventory/products/{id}` | Delete product |

### Categories
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/inventory/categories` | List categories |
| POST | `/api/v1/inventory/categories` | Create category |
| GET | `/api/v1/inventory/categories/{id}` | Get category |
| PUT | `/api/v1/inventory/categories/{id}` | Update category |
| DELETE | `/api/v1/inventory/categories/{id}` | Delete category |

### Suppliers
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/inventory/suppliers` | List suppliers |
| POST | `/api/v1/inventory/suppliers` | Create supplier |
| GET | `/api/v1/inventory/suppliers/{id}` | Get supplier |
| PUT | `/api/v1/inventory/suppliers/{id}` | Update supplier |
| DELETE | `/api/v1/inventory/suppliers/{id}` | Delete supplier |

### Stock
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/inventory/stock/low` | Low stock alerts |
| GET | `/api/v1/inventory/stock/{product_id}` | Get stock level |
| POST | `/api/v1/inventory/stock/{product_id}/add` | Add stock |
| POST | `/api/v1/inventory/stock/{product_id}/remove` | Remove stock |
| POST | `/api/v1/inventory/stock/{product_id}/adjust` | Adjust stock |
| GET | `/api/v1/inventory/stock/{product_id}/movements` | Stock history |

### Other
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/inventory/dashboard` | Dashboard summary |
| GET | `/api/v1/inventory/permissions` | Inventory permissions |

## Services

| Service | Responsibility |
|---------|---------------|
| `InventoryService` | Orchestrator: coordinates all sub-services |
| `ProductService` | Product CRUD with validation |
| `CategoryService` | Category CRUD with hierarchy |
| `SupplierService` | Supplier CRUD with activation |
| `StockService` | Stock movements, adjustments, reservations |

## Validation

- **Unique SKU**: No duplicate SKUs across products
- **Unique Barcode**: No duplicate barcodes
- **Valid Prices**: Cost and selling price must be non-negative
- **Positive Quantities**: Stock quantities must be positive
- **Category Exists**: Parent category must exist
- **Supplier Exists**: Supplier must exist (when referenced)

## Events

All state changes publish events via the EventBus:
`CategoryCreated`, `CategoryUpdated`, `CategoryDeleted`,
`ProductCreated`, `ProductUpdated`, `ProductDeleted`,
`SupplierCreated`, `SupplierUpdated`, `SupplierDeleted`,
`StockAdded`, `StockRemoved`, `StockAdjusted`, `LowStockDetected`

Events are automatically logged to the audit trail and tracked in metrics.

## Security

Permissions: `Inventory.View`, `Inventory.Create`, `Inventory.Edit`, `Inventory.Delete`

## AI Insights

`DefaultInventoryInsights` provides stub implementations:
- `find_low_stock()` - items below low stock level
- `find_dead_stock()` - items with no recent movement
- `predict_reorder()` - basic reorder heuristics
- `recommend_purchase()` - purchase quantity recommendations

Real ML models will replace these in a future sprint.

## Design Principles

1. **Generic**: No business-specific hardcoding. MB Crunchy is the first customer, not the only customer.
2. **Event-driven**: All mutations publish domain events for audit, metrics, and future integrations.
3. **Repository pattern**: Data access abstracted behind repository interfaces.
4. **Validation first**: Business rules enforced before persistence.
5. **AI-ready**: Interfaces defined, stub implementations provided.
