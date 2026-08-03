# Current Sprint

## Current Sprint

**Sprint 4.1 M5 Phase 4 — Goods Receipt REST API**

## Status

**Completed**

## Summary

Added the Goods Receipt (GRN) REST API to the Procurement capability: GRN endpoints (list/get/create/receive/complete/cancel/workflow) routed through the standard intent pipeline (Intent → Validation → Policy → Approval → Execution → Audit), mirroring the Purchase Order Phase 4 pattern. Receiving always routes through the warehouse manager approval chain, and the GRN workflow tracks the full create → receive → complete lifecycle. The Core Platform was left untouched.

## What Was Implemented

- Extended `api/routes.py` with GRN REST endpoints: `GET/POST /goods-receipts`, `GET /goods-receipts/{id}`, `POST /goods-receipts/{id}/receive`, `POST /goods-receipts/{id}/complete`, `POST /goods-receipts/{id}/cancel`, `GET /goods-receipts/{id}/workflow`.
- Added GRN pipeline helpers mirroring the PO Phase 4 pattern: `_grn_configuration()` (policy config: `po_repo`/`supplier_repo`/`grn_repo`), payload builders (`_build_grn_create_payload` serializes line items to JSON, `_build_grn_receive_payload`, `_build_grn_complete_payload`, `_build_grn_cancel_payload`), workflow helpers (`_find_grn_workflow`, `_start_grn_workflow` advances to the receive approval step, `_advance_grn_workflow`), and `_grn_pipeline_execute` (create → submit → validate → policy → approval → execute → audit, with `force_approval` for receive and `start_workflow` for create).
- Wired GRN intents into `submit_approval_decision` (GRN policy configuration on resume, and workflow advance after a receive approval executes) and added the `procurement.goods_receipt:approve` permission (6 → 7 permissions).
- Added 32 tests in `tests/test_goods_receipt_api.py` (create draft + full pipeline, list/get by status/id, receive approval gate with warehouse manager approve/reject, complete, cancel, workflow lifecycle waiting → running → completed, audit integration, permissions, full end-to-end lifecycle). Updated the stale permissions-count assertion in `test_procurement_api.py` (6 → 7).

## Current Test Count

**2018 passing tests** (full regression, `apps/api` via pytest), including 32 new Goods Receipt REST API tests. Procurement: 932 tests across the 21 procurement test modules. Note: the full suite intermittently flakes on 1–3 pre-existing `test_database.py::TestSQLiteProvider` cases due to a sqlite thread-affinity issue in the frozen core `app/core/database/provider.py`; `test_database.py` passes 26/26 in isolation. All new GRN tests pass consistently.

## Latest Commit Placeholder

`24f6186 — Sprint 4.1 M5 Phase 1: Goods Receipt domain foundation complete` (HEAD on `develop`). The M5 Phase 2, Phase 3, and Phase 4 changes are uncommitted in the working tree; update this field once committed.
