# Next Task

## Next Sprint

**Sprint 4.1 M6 — Vendor Invoice**

## Phase

**Phase 4 — REST API (COMPLETE)**

## Status

Sprint 4.1 M6 Phase 4 (Vendor Invoice REST API) is complete in the working tree: list/get/create/approve/pay/cancel/workflow endpoints in the single procurement `api/routes.py` router, all routed through the Intent → Validation → Policy → Approval → Execution → Audit pipeline. Paying always routes through the `finance_manager` approval chain (VENDOR_INVOICE_PAY_APPROVAL_CHAIN), the vendor invoice workflow is started on create and advanced through approve/pay-approval/completion, and the approval-decide wiring, audit integration, and a `procurement.vendor_invoice:approve` permission were added — mirroring the Goods Receipt Phase 4 pattern. All new tests pass; full regression is 2318 passing (Procurement: 1232 across 26 modules) with an intermittent pre-existing sqlite thread-affinity flake in the frozen core (`test_database.py::TestSQLiteProvider`).

## Remaining Work

- Final milestone wrap-up for M6 Phases 1–4 is pending: commit + tag on request (currently uncommitted on `develop`).

## Completed Milestones (M6 Phase 4)

- Added vendor invoice REST endpoints to `apps/api/app/capabilities/procurement/api/routes.py`: `GET/POST /vendor-invoices`, `GET /vendor-invoices/{invoice_id}`, `POST /vendor-invoices/{invoice_id}/approve`, `POST /vendor-invoices/{invoice_id}/pay` (finance manager approval gate), `POST /vendor-invoices/{invoice_id}/cancel`, `GET /vendor-invoices/{invoice_id}/workflow`.
- Added pipeline helpers mirroring the GRN pattern: `_VENDOR_INVOICE_INTENT_TYPES`, `_vendor_invoice_configuration()`, `_build_vendor_invoice_*_payload` builders, `_find/_start/_advance_vendor_invoice_workflow`, `_vendor_invoice_pipeline_execute`.
- Wired `submit_approval_decision` for vendor invoice intents (policy configuration resolution + workflow advance-to-completion after pay approval).
- Added `procurement.vendor_invoice:approve` permission (permission count 7→8) and bumped the matching assertion in `tests/test_procurement_api.py`.
- Added 37 tests in `tests/test_vendor_invoice_api.py` covering API CRUD lifecycle, the end-to-end Intent → Policy → Approval → Execution → Workflow pipeline, audit integration, and permissions.

## Completed Milestones (M6 Phase 3)

- Created `workflow/vendor_invoice_workflow.py` — `VENDOR_INVOICE_WORKFLOW` (create → approve → pay [approval] → completed) on the existing Workflow Engine.
- Created `workflow/vendor_invoice_approval.py` — `VENDOR_INVOICE_PAY_APPROVAL_CHAIN` (single `finance_manager` level) gating only the pay intent.
- Added `get/register_vendor_invoice_workflow` and `get/register_vendor_invoice_approval` to `workflow/registration.py`; updated `workflow/__init__.py` exports.
- Wired vendor invoice workflow + approval into `bootstrap.py` (`get/register_workflows`, `get/register_approval_chains`).
- Added 43 tests in `tests/test_vendor_invoice_workflow.py`; bumped bootstrap registry counts (3→4, 5→6) in the PO and GRN workflow tests.
