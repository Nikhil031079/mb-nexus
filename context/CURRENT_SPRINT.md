# Current Sprint

## Current Sprint

**Sprint 4.1 M6 Phase 4 — Vendor Invoice REST API**

## Status

**Completed**

## Summary

Implemented the Vendor Invoice REST API for the Procurement capability, mirroring the Goods Receipt Phase 4 pattern: list/get/create/approve/pay/cancel/workflow endpoints in the single procurement `api/routes.py` router, all routed through the standard Intent → Validation → Policy → Approval → Execution → Audit pipeline. Paying always routes through the `finance_manager` approval chain (VENDOR_INVOICE_PAY_APPROVAL_CHAIN), and the vendor invoice workflow (`procurement.vendor_invoice`) is started on create and advanced on approve, pay-approval, and completion. Approval-decide wiring, audit integration, and a new `procurement.vendor_invoice:approve` permission were added. No Core Platform changes.

## What Was Implemented

- `api/routes.py` — vendor invoice endpoints on the shared procurement router: `GET /vendor-invoices`, `GET /vendor-invoices/{invoice_id}`, `POST /vendor-invoices` (starts the vendor invoice workflow), `POST /vendor-invoices/{invoice_id}/approve` (advances the workflow to the pay approval step), `POST /vendor-invoices/{invoice_id}/pay` (always routes through the `finance_manager` approval chain), `POST /vendor-invoices/{invoice_id}/cancel`, `GET /vendor-invoices/{invoice_id}/workflow`.
- Pipeline helpers mirroring the GRN pattern: `_VENDOR_INVOICE_INTENT_TYPES`, `_parse_vendor_invoice_status`, `_vendor_invoice_configuration()` (exposes `po_repo`/`supplier_repo`/`grn_repo`/`invoice_repo`), `_build_vendor_invoice_*_payload` builders, `_find/_start/_advance_vendor_invoice_workflow`, and `_vendor_invoice_pipeline_execute`.
- `submit_approval_decision` — vendor invoice intents now resolve their policy configuration, and after a pay approval executes the tracking workflow is advanced to completion.
- `PROCUREMENT_PERMISSIONS` — added `{"resource": "procurement.vendor_invoice", "action": "approve"}` (permission count 7→8).
- Added 37 tests in `tests/test_vendor_invoice_api.py` covering create/approve/pay/cancel endpoints, list/get, the end-to-end Intent → Policy → Approval (`finance_manager`) → Execution → Workflow lifecycle, audit integration, and permissions. Bumped the procurement permission count assertion (7→8) in `tests/test_procurement_api.py`.

## Current Test Count

**2318 passing tests** (full regression, `apps/api` via pytest), including 37 new Vendor Invoice REST API tests. Procurement: 1232 tests across the 26 procurement test modules. Note: the full suite intermittently flakes on 1–3 pre-existing `test_database.py::TestSQLiteProvider` cases due to a sqlite thread-affinity issue in the frozen core `app/core/database/provider.py`; `test_database.py` passes 26/26 in isolation. All new Vendor Invoice tests pass consistently.

## Latest Commit

`4ba46cb — Sprint 4.1 M5 Goods Receipt capability complete (tag `procurement-m5-complete`, pushed to origin/develop)`. The Sprint 4.1 M6 Phase 1–4 changes are uncommitted in the working tree; update this field once committed.
