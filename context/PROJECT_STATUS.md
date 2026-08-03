# Project Status

## Project Overview

MB Nexus is an open, AI-powered Business Operating System designed to help any business manage operations through modular services, automation, and local AI.

Core principles: open architecture, self-hosted first, AI-assisted, modular, plugin-based, documentation-first, test-driven, business-first.

Roadmap status: Phase 0 (Foundation) is IN PROGRESS — 6 of ~8 sprints complete per `docs/05-ROADMAP.md`, with additional Core Platform and Procurement sprints completed beyond that plan.

## Core Platform Status

- **Sprint 2 M1 (Intent Platform)** — Intent engine, processor, state machine, repository, and validation implemented.
- **Sprint 3 M5 (Core Platform v1.0)** — Complete Workflow Engine and MB Nexus Core Platform v1.0 (commit `8c1d7ac`).
- The Core Platform is **frozen** — no modifications are permitted without explicit governance approval.

Core packages (under `apps/api/app/core/`): approval, audit, authentication, authorization, capabilities, config, database, events, execution, feature_flags, health, identity, intent, kernel, lifecycle, logging, metrics, migrations, notifications, policy, preferences, repositories, runtime, scheduler, secrets, services, sessions, storage, tenant, transactions, validation, version, workers, workflow.

## Capability Status

| Capability | Status | Notes |
|------------|--------|-------|
| Inventory | Implemented (Sprint 006) | Products, categories, suppliers, stock adjustment through the intent pipeline |
| Procurement | Implemented (Sprint 4.1 M1–M6) | Supplier management, purchase requisitions, RFQ, Purchase Order, Goods Receipt, Vendor Invoice, capability consolidation bootstrap |

### Procurement sub-capabilities

- Supplier management (Sprint 4.1 M1) — CRUD + lifecycle via intent pipeline
- Purchase requisition lifecycle (Sprint 4.1 M2) — create, update, submit, cancel, approval
- RFQ capability (Sprint 4.1 M3) — domain, execution handlers, policy rules, workflow, approval chain, API endpoints
- Procurement Capability Consolidation (Sprint 4.1 M3.5) — single `bootstrap.py` centralizing all registration
- Purchase Order (Sprint 4.1 M4) — domain foundation (Phase 1) + platform integration (Phase 2): intents, policy rules, execution handlers, `*Failed` events, bootstrap wiring + workflow & approval (Phase 3): PO workflow, issue approval chain, registration helpers + REST API & end-to-end pipeline (Phase 4): create/issue/cancel/close + workflow endpoints, approval-decide wiring, audit integration
- Goods Receipt (Sprint 4.1 M5) — domain foundation (Phase 1): `GoodsReceipt`/`GoodsReceiptItem` models, repository, domain service (Lifecycle StateMachine-driven create/receive/complete/cancel), `DomainEvent`-based events, exception hierarchy; platform integration (Phase 2): GRN intents, policy rules (priorities 69–72), execution handlers with `*Failed` events, registration helpers, bootstrap wiring; workflow & approval (Phase 3): GRN workflow (`procurement.goods_receipt`), receive approval chain, registration helpers, bootstrap wiring; REST API (Phase 4): GRN list/get/create/receive/complete/cancel/workflow endpoints through the intent pipeline, warehouse-manager approval gate on receive, approval-decide wiring, audit integration, `procurement.goods_receipt:approve` permission. Milestone committed (`4ba46cb`) and tagged `procurement-m5-complete`.
- Vendor Invoice (Sprint 4.1 M6) — domain foundation (Phase 1): `VendorInvoice`/`VendorInvoiceItem` models (invoice number/date/due date/currency/items/tax/discounts/subtotal/total/status/remarks), repository, domain service (Lifecycle StateMachine-driven create/approve/pay/cancel with PO/supplier/GRN validation), `DomainEvent`-based events, exception hierarchy; platform integration (Phase 2): vendor invoice intents, 5 policy rules (priorities 73–77) enforcing billability (PO ISSUED/ACKNOWLEDGED, GRN RECEIVED/COMPLETED matching PO, DRAFT→APPROVED→PAID lifecycle), execution handlers with `*Failed` events, registration helpers, bootstrap wiring, all delegating to `VendorInvoiceService`; workflow & approval (Phase 3): vendor invoice workflow (`procurement.vendor_invoice`, create → approve → pay [approval] → completed), `finance_manager` approval chain gating the pay intent, registration helpers, bootstrap wiring; REST API (Phase 4): vendor invoice list/get/create/approve/pay/cancel/workflow endpoints through the intent pipeline, finance-manager approval gate on pay, approval-decide wiring, audit integration, `procurement.vendor_invoice:approve` permission

## Current Architecture

Layered, modular, event-driven system (`docs/02-TECHNICAL-ARCHITECTURE.md`):

```
Presentation (React / Next.js / TypeScript)
  → API (FastAPI / REST / WebSocket)
    → Core (Kernel / Events / Config / Intent / Policy / Execution / Approval / Workflow ...)
    → Module Layer (capabilities: inventory, procurement)
    → Infrastructure (PostgreSQL / Redis / Docker — planned in Phase 1)
```

Key patterns:
- **Intent pipeline**: Intent → Validation → Policy → Approval (when required) → Execution → Audit → Events
- **Capability structure**: `capabilities/{name}/` with `api/`, `application/`, `domain/`, `events/`, `policy/`, `repositories/`, `services/`, `validators/`
- **Per-area registration helpers** (`policy/registration.py`, `application/registration.py`, `workflow/registration.py`, `events/handlers.py`) consolidated by a capability `bootstrap.py`
- Data is currently in-memory (Phase 0). PostgreSQL, Redis, and other infrastructure are planned for Phase 1.

## Current Test Count

**2318 passing tests** (full regression, `apps/api` via pytest), including 37 new Vendor Invoice REST API tests. Procurement: 1232 tests across the 26 procurement test modules. Note: the full suite intermittently flakes on 1–3 pre-existing `test_database.py::TestSQLiteProvider` cases (sqlite thread-affinity in the frozen core `app/core/database/provider.py`); `test_database.py` passes 26/26 in isolation.

## Latest Completed Milestone

**Sprint 4.1 M6 Phase 4 — Vendor Invoice REST API** (completed in working tree; commit pending).

Latest committed milestone: **Sprint 4.1 M5 — Goods Receipt capability** (commit `4ba46cb`, annotated tag `procurement-m5-complete`, pushed to origin/develop).

## Current Branch

`develop`

## Known Frozen Platform Modules

The Core Platform (`apps/api/app/core/`) is frozen: approval, audit, authentication, authorization, capabilities, config, database, events, execution, feature_flags, health, identity, intent, kernel, lifecycle, logging, metrics, migrations, notifications, policy, preferences, repositories, runtime, scheduler, secrets, services, sessions, storage, tenant, transactions, validation, version, workers, workflow.

No modifications to frozen modules are permitted.

## Next Planned Capability

**Sprint 4.1 M6 — Vendor Invoice** Phases 1–4 (Domain Foundation, Platform Integration, Workflow & Approval, REST API) are complete; final milestone wrap-up (commit + tag) is pending on request. See `context/NEXT_TASK.md`.
