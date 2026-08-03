# Next Task

## Next Sprint

**Sprint 4.1 M5 — Goods Receipt (GRN)**

## Phase

**Phase 4 — REST API (COMPLETE)**

## Status

Sprint 4.1 M5 Phase 4 (Goods Receipt REST API) is complete in the working tree: GRN endpoints (list/get/create/receive/complete/cancel/workflow) in `api/routes.py` routed through the standard intent pipeline, with receiving gated by the warehouse manager approval chain and the GRN workflow tracking create → receive → complete. All new tests pass; full regression is 2018 passing (Procurement: 932 across 21 modules) with an intermittent pre-existing sqlite thread-affinity flake in the frozen core (`test_database.py::TestSQLiteProvider`).

## Remaining Work

- Final milestone wrap-up for M5 Phase 4 (and the whole Sprint 4.1 M5) is pending: commit + tag on request (currently uncommitted on `develop`).
