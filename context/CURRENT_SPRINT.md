# Current Sprint

## Current Sprint

**Sprint 4.1 M5 Phase 1 — Goods Receipt Domain Foundation**

## Status

**Completed**

## Summary

Added the Goods Receipt (GRN) domain foundation to the Procurement capability: domain models, repository, domain service, and typed domain events, mirroring the Purchase Order Phase 1 pattern. Lifecycle transitions (draft → received → completed, cancellable) are driven by the generic Lifecycle StateMachine from `app/core/lifecycle`. No Intent, Policy, Execution, Workflow, Approval, or REST API was added, and the Core Platform was left untouched.

## What Was Implemented

- Created `domain/goods_receipt.py` — `GoodsReceiptStatus` (draft/received/completed/cancelled), `GoodsReceiptItem` (references `po_item_id`, tracks ordered/received/accepted/rejected quantities, rejection rate, fully/partially received flags), and `GoodsReceipt` aggregate (GRN number, PO/supplier/warehouse references, received date, line items, totals, lifecycle helpers, serialization).
- Created `repositories/goods_receipt_repo.py` — CRUD plus `get_by_grn_number`, `grn_number_exists`, `by_po`, `by_supplier`, `by_status`, `search`, `list_all`.
- Created `services/goods_receipt_service.py` — `GRN-YYYYMMDD-XXXX` number generation, date/PO/supplier/warehouse/item validation, and lifecycle operations (create, receive, complete, cancel). Lifecycle transitions reuse the generic Lifecycle `StateMachine` via `build_goods_receipt_lifecycle()` (draft → received → completed; cancel from draft or received). Business rules: receiving requires an ISSUED/ACKNOWLEDGED PO, an active supplier matching the PO, an active warehouse, positive received quantities, and no over-receipt against PO line quantities.
- Created `events/goods_receipt_events.py` — `GoodsReceiptCreatedEvent`, `GoodsReceiptReceivedEvent`, `GoodsReceiptCompletedEvent`, `GoodsReceiptCancelledEvent`, all inheriting the platform `DomainEvent` base (`app.core.events.domain`).
- Extended `domain/exceptions.py` with the `GoodsReceiptError` hierarchy (NotFound, Validation, InvalidState, DuplicateNumber).
- Added `A002` per-file ignore for `domain/goods_receipt.py` in `apps/api/pyproject.toml`.
- Added 91 tests in `tests/test_goods_receipt_unit.py` (entities, service numbers/validation/lifecycle/create/receive/complete/cancel, repository contract, domain events).

## Current Test Count

**1841 passing tests** (full regression, `apps/api` via pytest), including 91 new Goods Receipt unit tests. Procurement: 755 tests across the 17 procurement test modules. Note: the full suite intermittently flakes on 1–3 pre-existing `test_database.py::TestSQLiteProvider` cases due to a sqlite thread-affinity issue in the frozen core `app/core/database/provider.py`; `test_database.py` passes 26/26 in isolation. All new GRN tests pass consistently.

## Latest Commit Placeholder

`aa53128 — Sprint 4.1 M4: Purchase Order capability complete` (HEAD on `develop`, tagged `procurement-m4-complete`). The M5 Phase 1 changes are uncommitted in the working tree; update this field once committed.
