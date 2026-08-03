# Current Sprint

## Current Sprint

**Sprint 4.1 M4 Phase 4 — Purchase Order REST API & End-to-End Pipeline**

## Status

**Completed**

## Summary

Added the Purchase Order REST API to the Procurement capability, exposing create/issue/cancel/close endpoints and the tracking workflow, all routed through the standard intent pipeline (Intent → Validation → Policy → Approval → Execution → Audit). Issuance always routes through the procurement manager approval chain, and the `procurement.purchase_order` workflow mirrors the full create → issue → close lifecycle. The Core Platform was left untouched.

## What Was Implemented

- Extended `api/routes.py` with PO endpoints: `GET/POST /purchase-orders`, `GET /purchase-orders/{po_id}`, `POST /purchase-orders/{po_id}/issue` (force-approval), `POST .../cancel`, `POST .../close`, and `GET /purchase-orders/{po_id}/workflow`.
- Added PO pipeline helpers: `_po_configuration()` (supplier/quotation/po repos), payload builders, `_po_pipeline_execute()` (mirrors the RFQ pipeline), and `_parse_po_status()`.
- Wired the Workflow Engine into the API pipeline as shared globals (`_workflow_registry`, `_workflow_repository`, `_workflow_engine`); `_get_intent_pipeline()` now creates and registers them alongside the other pipeline components.
- PO create starts a `procurement.purchase_order` workflow instance and advances it to the issue approval step (WAITING at `issue_po`); issuing after approval resumes/advances the workflow to `close_po`; closing advances it to completion.
- Approval `decide` resume now selects PO configuration for PO intents and advances the PO workflow after a successful issue execution.
- Added `_audit_service` shared global so handlers' audit entries are inspectable; added `{"resource": "procurement.purchase_order", "action": "approve"}` to `PROCUREMENT_PERMISSIONS`.
- Added 34 tests in `tests/test_purchase_order_api.py` (create/list/get, issue-approval flow + reject, cancel, close, workflow tracking, audit entries, full E2E lifecycle) mirroring `test_rfq_api.py`; updated `test_procurement_api.py::test_list_permissions` for the 6th permission.

## Current Test Count

**1750 passing tests** (full regression, `apps/api` via pytest), including 34 new Purchase Order API tests. Procurement: 664 tests across the 16 procurement test modules. Note: the full suite intermittently flakes on 1–3 pre-existing `test_database.py::TestSQLiteProvider` cases due to a sqlite thread-affinity issue in the frozen core `app/core/database/provider.py`; `test_database.py` passes 26/26 in isolation. All new PO tests pass consistently.

## Latest Commit Placeholder

`ab9590f — Sprint 4.1 M3 Phase 1: RFQ Domain Foundation` (HEAD on `develop`). The M4 Phase 4 changes are uncommitted in the working tree; update this field once committed.

## Latest Tag Placeholder

`procurement-m3-phase1` (points to `ab9590f`). A tag for the M4 Phase 4 milestone is pending; update this field once tagged.
