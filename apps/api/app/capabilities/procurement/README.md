# Procurement Capability

Strategic sourcing foundation for MB Nexus.

## Overview

The Procurement capability manages supplier relationships: vendor qualification, commercial terms, and lifecycle states. Sprint 4.1 M1 delivers the supplier management foundation. Purchase order workflows follow in M2+.

## Architecture

```
capabilities/procurement/
├── api/            REST endpoints (/api/v1/procurement/*)
├── application/    Application layer (intent handler)
├── domain/         Domain entities, events, exceptions, future stubs
├── events/         Event handler registration
├── infrastructure/ AI insights (stub)
├── policy/         Policy rules for the intent pipeline
├── repositories/   Data access (in-memory, future PostgreSQL)
├── services/       Business logic
├── validators/     Validation rules
└── tests/          Unit tests
```

## Domain Entities

| Entity | Description |
|--------|-------------|
| `Supplier` | Company details, contact info, commercial terms, lifecycle status |
| `SupplierStatus` | `pending_approval`, `active`, `inactive`, `blacklisted` |
| `SupplierCategory` | `product`, `service`, `raw_material`, `logistics` |

### Future Stubs (Interfaces Only)
| Entity | Milestone |
|--------|-----------|
| `PurchaseOrder` | M2 — PO lifecycle (RFQ → receiving → invoicing) |
| `ProcurementInsights` | AI risk predictions |

## Intent Pipeline

Supplier creation flows through the full platform pipeline:

```
POST /api/v1/procurement/suppliers
  → Create Intent (procurement.supplier.create)
  → Validate (IntentProcessor)
  → Policy (SupplierCompanyNameRule, SupplierApprovalRequiredRule)
  → Approval (when REQUIRES_APPROVAL, e.g. credit_limit ≥ 100,000 or net_90 terms)
  → Execute (SupplierCreateHandler)
  → Audit + Events
```

### Policy Rules

| Rule | Priority | Effect |
|------|----------|--------|
| `supplier_company_name` | 60 | FAIL on missing or duplicate company name |
| `supplier_approval_required` | 70 | WARNING on high credit limit or risky payment terms → approval required |

### Approval Flow

When a creation intent requires approval, the API returns an `approval_request_id`:

```
GET  /api/v1/procurement/approval/{request_id}
POST /api/v1/procurement/approval/{request_id}/decide   {"decision": "approve", "approver_id": "..."}
```

Approving resumes the pipeline and executes supplier creation.

## API Endpoints

### Suppliers
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/procurement/suppliers` | List suppliers (optional `?status=`) |
| POST | `/api/v1/procurement/suppliers` | Create supplier (via intent pipeline) |
| GET | `/api/v1/procurement/suppliers/{id}` | Get supplier |
| PUT | `/api/v1/procurement/suppliers/{id}` | Update supplier |
| DELETE | `/api/v1/procurement/suppliers/{id}` | Delete supplier |

### Supplier lifecycle
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/procurement/suppliers/{id}/activate` | Activate supplier |
| POST | `/api/v1/procurement/suppliers/{id}/deactivate` | Deactivate supplier |
| POST | `/api/v1/procurement/suppliers/{id}/blacklist` | Blacklist supplier |
| POST | `/api/v1/procurement/suppliers/{id}/mark-pending` | Mark pending approval |

### Approval
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/procurement/approval/{request_id}` | Approval status |
| POST | `/api/v1/procurement/approval/{request_id}/decide` | Submit decision + resume execution |

### Other
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/procurement/dashboard` | Dashboard summary |
| GET | `/api/v1/procurement/permissions` | Procurement permissions |

## Services

| Service | Responsibility |
|---------|---------------|
| `ProcurementService` | Orchestrator: coordinates all sub-services |
| `SupplierService` | Supplier CRUD, validation, lifecycle transitions |
| `SupplierCreateHandler` | Execution handler for `procurement.supplier.create` intents |

## Validation

- **Company name required**: Suppliers must have a non-empty company name
- **Unique company name**: No duplicate suppliers (case-insensitive)
- **Email format**: Optional but must be well-formed when provided
- **Payment terms**: `net_30`, `net_60`, `net_90`, `advance`, `cod`
- **Non-negative**: Credit limits and lead times cannot be negative

## Events

State changes publish events via the EventBus:
`SupplierCreated`, `SupplierUpdated`, `SupplierDeleted`,
`SupplierActivated`, `SupplierDeactivated`, `SupplierBlacklisted`

Intent pipeline events (`procurement.supplier.create.requested`, `procurement.supplier.created`, `procurement.supplier.create.failed`) are typed `DomainEvent`s published by the pipeline and execution handler.

Events are automatically logged to the audit trail and tracked in metrics.

## Security

Permissions: `Procurement.View`, `Procurement.Create`, `Procurement.Edit`, `Procurement.Delete`, `Procurement.Supplier.Approve`

## AI Insights

`DefaultProcurementInsights` provides stub implementations:
- `predict_supplier_risk()` - basic credit/status heuristic

Real ML models will replace these in a future sprint.

## Design Principles

1. **Generic**: No business-specific hardcoding.
2. **Intent-driven**: Supplier creation flows through the platform Intent → Policy → Approval → Execution pipeline.
3. **Event-driven**: All mutations publish domain events for audit, metrics, and future integrations.
4. **Repository pattern**: Data access abstracted behind repository interfaces.
5. **Validation first**: Business rules enforced before persistence.
6. **AI-ready**: Interfaces defined, stub implementations provided.
