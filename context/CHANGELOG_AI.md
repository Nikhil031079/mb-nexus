# MB Nexus AI Changelog

Every completed milestone implemented so far, as recorded in the repository (sprint reports, roadmap, and git history). Tests after completion are listed where known; later milestones have no recorded per-milestone count.

| Sprint | Milestone | Summary | Tests after completion |
|--------|-----------|---------|------------------------|
| Sprint 001 | Engineering Foundation | Repo cleanup, Docker, testing framework, and development scripts; pytest configured. | 7 |
| Sprint 002 | MB Nexus Core (Kernel) | 10 core packages (kernel, config, events, lifecycle, services, logging, health, version, scheduler, capabilities) wired into FastAPI. | 107 |
| Sprint 1.5 | Architecture Blueprint | 11 documentation documents and 11 Architecture Decision Records (ADRs). | 0 |
| Sprint 003 | Platform Runtime | 8 platform packages (runtime, identity, feature flags, storage, secrets, notifications, metrics, workers). | 208 |
| Sprint 004 | Identity & Access Management | Authentication, authorization (RBAC), sessions, audit trail, preferences. | 322 |
| Sprint 005 | Database Foundation & Multi-Tenant System | Database, repositories, transactions, migrations, tenant foundation. | 444 |
| Sprint 006 | Retail Commerce Foundation (Inventory) | First business capability — products, categories, suppliers, stock adjustment through the intent pipeline. | 616 |
| Sprint 12.5 | Frontend Foundation | Next.js frontend — shadcn/ui, core architecture, global state management, theme system, layout framework, authentication foundation, documentation. | Not recorded |
| Sprint 2 M1 | Intent Platform | Core Platform intent engine, processor, state machine, repository, and validation (commit `8d80aad`). | Not recorded |
| Sprint 3 M5 | Core Platform v1.0 | Complete Workflow Engine and MB Nexus Core Platform v1.0 (commit `8c1d7ac`). | Not recorded |
| Sprint 4.1 M1 + M2 | Procurement Capability | Supplier management, vendor qualification, and purchase requisition lifecycle (commits `b853667`, `5d1ad7f`). | Not recorded |
| Sprint 4.1 M3 | RFQ Capability | Request for Quotation — domain foundation, execution handlers, policy rules, workflow and approval chain, API endpoints. Phase 1 committed (`ab9590f`); Phases 2–4 in working tree. | Not recorded |
| Sprint 4.1 M3.5 | Procurement Capability Consolidation | Single capability bootstrap centralizing all Procurement registration; scattered API-layer registration replaced. | 1510 |
| Sprint 4.1 M4 Phase 2 | Purchase Order Platform Integration | PO intents, policy rules (priorities 65–68), execution handlers, `*Failed` events, and bootstrap wiring — Core Platform untouched; Workflow/Approval/API out of scope. | 1673 |
| Sprint 4.1 M4 Phase 3 | Purchase Order Workflow & Approval | PO workflow (`procurement.purchase_order`), PO issue approval chain, registration helpers, and bootstrap wiring — Core Platform untouched; no REST API. | 1716 |
| Sprint 4.1 M4 Phase 4 | Purchase Order REST API | PO create/issue/cancel/close + workflow endpoints routed through the intent pipeline (Intent → Policy → Approval → Execution → Audit), shared workflow engine globals, approval-decide wiring, `procurement.purchase_order:approve` permission, 34 new API tests — Core Platform untouched. | 1750 |
| Sprint 4.1 M5 Phase 1 | Goods Receipt Domain Foundation | GRN domain models (`GoodsReceipt`/`GoodsReceiptItem`), repository, domain service (Lifecycle StateMachine-driven create/receive/complete/cancel), `DomainEvent`-based events, exception hierarchy, 91 new tests — no Intent/Policy/Execution/Workflow/Approval/API; Core Platform untouched. | 1841 |
| Sprint 4.1 M5 Phase 2 | Goods Receipt Platform Integration | GRN intents, policy rules (priorities 69–72), execution handlers with `*Failed` events, registration helpers, and bootstrap wiring — Core Platform untouched; Workflow/Approval/API out of scope. | 1943 |
| Sprint 4.1 M5 Phase 3 | Goods Receipt Workflow & Approval | GRN workflow (`procurement.goods_receipt`), GRN receive approval chain, registration helpers, and bootstrap wiring — Core Platform untouched; no REST API. | 1986 |
| Sprint 4.1 M5 Phase 4 | Goods Receipt REST API | GRN list/get/create/receive/complete/cancel/workflow endpoints routed through the intent pipeline (Intent → Validation → Policy → Approval → Execution → Audit), warehouse-manager approval gate on receive, approval-decide + workflow-advance wiring, `procurement.goods_receipt:approve` permission, 32 new API tests — Core Platform untouched. | 2018 |
