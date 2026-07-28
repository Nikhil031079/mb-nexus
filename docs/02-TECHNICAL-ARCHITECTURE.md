# Technical Architecture

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-28

---

## Overview

MB Nexus is a layered, modular, event-driven system. Each layer has a clear responsibility and communicates with adjacent layers through well-defined interfaces. No layer bypasses another. No layer reaches into another layer's internals.

The architecture supports two deployment modes sharing 95% of the same code:

1. **Self-hosted** - Single tenant, runs on business infrastructure
2. **Commercial SaaS** - Multi-tenant, managed hosting

The difference between these modes is infrastructure configuration, not application code.

---

## Architecture Layers

```
+-----------------------------------------------+
|              Presentation Layer                |
|          React / Next.js / TypeScript          |
+-----------------------------------------------+
|                API Layer                       |
|          FastAPI / REST / WebSocket            |
+-----------------------------------------------+
|               Core Layer                       |
|     Kernel / Events / Config / Logging         |
+-----------------------------------------------+
|                AI Layer                        |
|      Ollama / Prompts / Memory / Agents        |
+-----------------------------------------------+
|              Module Layer                      |
|   Crunchy / Constructions / ERP / Custom       |
+-----------------------------------------------+
|           Infrastructure Layer                 |
|        PostgreSQL / Redis / Docker             |
+-----------------------------------------------+
```

---

## Layer 1: Presentation Layer

**Responsibility:** User interface. The only layer that humans interact with directly.

### Components

- **Web Application** - React 19 + Next.js 16 + TypeScript
- **Mobile Application** - Future (React Native)
- **Admin Dashboard** - System administration and tenant management

### Tech Stack

| Component | Technology |
|-----------|-----------|
| Framework | Next.js 16 (App Router) |
| UI Library | React 19 + TypeScript 5 |
| Styling | Tailwind CSS v4 |
| Components | shadcn/ui (Base UI React) |
| State Management | Zustand |
| Data Fetching | TanStack React Query + Axios |
| Theming | next-themes |

### Design Principles

- The presentation layer is a pure consumer of the API layer
- No business logic exists in the frontend
- The frontend can be replaced entirely without affecting any other layer
- All data flows through the API layer; no direct database access from the frontend

### Communication

- HTTP REST for standard CRUD operations
- WebSocket for real-time updates (AI responses, live data, notifications)
- Server-side rendering (SSR) for performance and SEO where applicable

---

## Layer 2: API Layer

**Responsibility:** Protocol translation, request validation, authentication, rate limiting, and response formatting.

### Components

- **FastAPI Application** - HTTP server, request routing, validation
- **WebSocket Handler** - Real-time bidirectional communication
- **Authentication Middleware** - Token validation, session management
- **Rate Limiter** - Request throttling per tenant, per user
- **Schema Validator** - Request/response contract enforcement

### Tech Stack

| Component | Technology |
|-----------|-----------|
| Language | Python 3.11+ |
| Framework | FastAPI + Uvicorn |
| Validation | Pydantic v2 |
| Documentation | Auto-generated OpenAPI/Swagger |

### Design Principles

- The API layer contains zero business logic
- Request validation happens here; business validation happens in the Core or Module layer
- The API layer is stateless; all state lives in the Core or Infrastructure layer
- Every endpoint maps to exactly one service operation
- API versioning through URL path prefixing (`/api/v1/`, `/api/v2/`)

### Communication

- Receives from: Presentation Layer
- Sends to: Core Layer
- Never reaches: Module Layer or Infrastructure Layer directly

---

## Layer 3: Core Layer

**Responsibility:** The operating system of MB Nexus. Provides infrastructure services that all modules depend on. Domain-agnostic by design.

### Components

| Package | Purpose |
|---------|---------|
| Kernel | Application lifecycle, boot sequence, shutdown coordination |
| Event Bus | Publish/subscribe messaging between components |
| Config | Environment variables, per-tenant settings, feature flags |
| Logging | Structured logging, correlation IDs, audit trails |
| Services | Dependency injection container |
| Scheduler | Background job scheduling |
| Health | Health monitoring and reporting |
| Version | Build metadata |
| Runtime | Runtime lifecycle management |
| Identity | Domain models (User, Role, Permission, Organization, Workspace) |
| Feature Flags | Feature flag management |
| Storage | Storage abstraction (Local provider) |
| Secrets | Secrets management (Environment provider) |
| Notifications | Notification framework (Console provider) |
| Metrics | In-memory metrics collection |
| Workers | Background worker framework |
| Authentication | Password hashing, login/logout, lockout, policy |
| Authorization | RBAC: permissions, roles, policies |
| Sessions | Session lifecycle, device tracking |
| Audit | Immutable audit trail |
| Preferences | User preference store |
| Database | Database provider (InMemory, SQLite, PostgreSQL planned) |
| Tenant | Tenant foundation (single/multi-tenant) |
| Repositories | DDD repository framework (Entity, AggregateRoot, Repository[T]) |
| Transactions | Unit of Work + transaction management |
| Migrations | Schema migration framework |
| Validation | Reusable validation rules |
| Exceptions | Exception hierarchy (25+ exception types) |

### Design Principles

- The Core Layer is domain-agnostic; it never contains business logic
- Modules register with the Core Layer; the Core Layer never reaches into modules
- The Core Layer provides hooks; modules provide implementations
- The Core Layer is the only layer that can access the Infrastructure Layer directly
- All cross-cutting concerns (logging, caching, events) are handled here

### Communication

- Receives from: API Layer
- Sends to: Module Layer, Infrastructure Layer
- Modules register callbacks and event handlers with the Core Layer

---

## Layer 4: AI Layer

**Responsibility:** All artificial intelligence operations. Peer to the Core Layer, not a sublayer.

### Components

- **Model Manager** - Model loading, switching, health monitoring
- **Prompt Engine** - Prompt template management, versioning, selection
- **Memory System** - Conversation history, context persistence, knowledge retrieval
- **Agent Orchestrator** - Multi-agent coordination, task delegation
- **Response Pipeline** - Input processing, model inference, output formatting, safety checks

### AI Roles

| Role | Purpose | When It Runs |
|------|---------|--------------|
| Architect AI | System design and planning decisions | Sprint planning, architecture reviews |
| Builder AI | Code generation and implementation assistance | During development |
| Reviewer AI | Code review, security analysis, quality checks | Pre-commit, pre-merge |
| Support AI | Customer-facing assistance and troubleshooting | User requests |
| Marketing AI | Content generation, campaign management | On-demand |
| Business Analyst AI | Data analysis, reporting, insights | Scheduled and on-demand |

### Design Principles

- The AI Layer is optional; the system functions without it (degraded mode)
- AI responses are always suggestions, never automatic actions (unless explicitly configured)
- Every AI interaction is logged and auditable
- Model inference can be local (Ollama) or remote (API) based on configuration
- The AI Layer never directly modifies business data; it proposes changes that the Module Layer approves

### Communication

- Receives from: Core Layer, Module Layer
- Sends to: Core Layer (events), Module Layer (suggestions)
- Uses Infrastructure Layer for model storage and caching

---

## Layer 5: Module Layer

**Responsibility:** Business domain logic. Each module encapsulates a specific business function.

### Existing Modules

| Module | Status | Purpose |
|--------|--------|---------|
| Inventory | Implemented (Sprint 006) | Product, category, supplier, stock management |
| MB Crunchy | Planned (Phase 2) | Operations specific to MB Crunchy |
| Divija Constructions | Planned (Phase 3) | Construction business operations |
| Finance | Planned (Phase 4) | Invoicing, payments, accounting |
| CRM | Planned (Phase 4) | Customer relationship management |
| HR | Planned (Phase 4) | Employee management, payroll |

### Module Structure

```
capabilities/
  {module_name}/
    api/routes.py          # FastAPI route handlers
    domain/                # Entities, events, exceptions
    services/              # Business logic
    repositories/          # Data access (wrapping base repositories)
    validators/            # Business validation rules
    events/handlers.py     # Event handlers
    infrastructure/        # External integrations (AI, etc.)
```

### Design Principles

- Modules never depend on each other; they communicate through the Event Bus
- Modules register their routes, schemas, models, and services with the Core Layer
- Modules own their database tables exclusively; no cross-module table access
- Modules can be enabled/disabled per tenant without affecting others
- Modules are developed, tested, and deployed independently

### Communication

- Receives from: Core Layer
- Sends to: Core Layer (events), Infrastructure Layer (data persistence)
- Never reaches: API Layer or Presentation Layer directly

---

## Layer 6: Infrastructure Layer

**Responsibility:** Data persistence, caching, message queuing, and external system integration.

### Components

| Component | Technology | Status |
|-----------|-----------|--------|
| Primary Database | PostgreSQL | Planned (Phase 1) |
| Cache / Sessions | Redis | Planned (Phase 1) |
| Local AI Runtime | Ollama | Planned (Phase 5) |
| Remote AI | Claude, GPT-4 APIs | Planned (Phase 5) |
| File Storage | Local filesystem | Implemented |
| Message Queue | Celery/RQ | Future |

### Current State

During Phase 0, all data is in-memory. PostgreSQL, Redis, and other infrastructure components will be introduced in Phase 1.

### Design Principles

- The Infrastructure Layer is accessed only through the Core Layer
- Module-specific database access goes through the Core Layer's data access patterns
- Database schemas are versioned and migrated through the Core Layer
- Backups are automated and tested
- Infrastructure can be swapped without affecting the Module Layer

---

## Data Flow

### Standard Request

```
User -> Presentation -> API -> Core -> Module -> Infrastructure
                                                      |
User <- Presentation <- API <- Core <- Module <- Infrastructure
```

### AI-Assisted Request

```
User -> Presentation -> API -> Core -> AI Layer
                                        |
                                   Model Inference
                                        |
User <- Presentation <- API <- Core <- Module (applies AI suggestion)
```

### Event-Driven Flow

```
Module A -> Core (Event Bus) -> Module B
                                    |
                               Processes Event
                                    |
                               Core (Event Bus) -> Module C
```

---

## Deployment Architecture

### Self-Hosted

```
+-----------------------------------+
|         Docker Compose             |
|                                    |
|  +----------+  +----------+      |
|  |   API    |  |   Web    |      |
|  | (FastAPI)|  | (Next.js)|      |
|  +----+-----+  +----+-----+      |
|       |              |            |
|  +----+--------------+----+      |
|  |    Core + Modules       |      |
|  +------------+------------+      |
|               |                   |
|  +------------+------------+      |
|  |  PostgreSQL + Redis     |      |
|  +-------------------------+      |
|                                    |
|  +-------------------------+      |
|  |  Ollama (Local AI)      |      |
|  +-------------------------+      |
+-----------------------------------+
```

### Commercial SaaS

```
+-----------------------------------+
|       Kubernetes Cluster           |
|                                    |
|  +----------------------------+  |
|  | Load Balancer / Ingress    |  |
|  +------------+---------------+  |
|               |                   |
|  +------------+---------------+  |
|  |   API Pods (N instances)   |  |
|  +------------+---------------+  |
|               |                   |
|  +------------+---------------+  |
|  |  Core + Modules Pods       |  |
|  +------------+---------------+  |
|               |                   |
|  +------------+---------------+  |
|  | PostgreSQL (per-tenant)    |  |
|  +----------------------------+  |
|                                    |
|  +----------------------------+  |
|  |  Redis Cluster              |  |
|  +----------------------------+  |
|                                    |
|  +----------------------------+  |
|  |  GPU Nodes (AI Inference)  |  |
|  +----------------------------+  |
+-----------------------------------+
```

---

## Cross-Cutting Concerns

### Security

- Authentication at the API Layer
- Authorization checked at the Core Layer before module operations
- Encryption at rest (Infrastructure Layer) and in transit (API Layer)
- Audit logging for all data modifications

### Observability

- Structured logging from all layers, aggregated by the Core Layer
- Metrics collection (request latency, error rates, AI performance)
- Distributed tracing across layers

### Configuration

- Environment variables for infrastructure settings
- Per-tenant configuration stored in the database
- Feature flags managed by the Core Layer
- AI model configuration per tenant

### Error Handling

- Each layer catches and wraps errors before passing to the layer above
- No layer exposes internal implementation details in error messages
- All errors are logged with full context
- Critical errors trigger alerts; non-critical errors are logged and continue

---

## Architectural Decisions

All significant architectural decisions are recorded in `.ai/DECISIONS.md` as Architecture Decision Records (ADRs). Key decisions:

| ADR | Decision | Rationale |
|-----|----------|-----------|
| ADR-001 | Python 3.11+ | Rapid development, strong AI/ML ecosystem |
| ADR-002 | FastAPI | Async support, auto-documentation, Pydantic integration |
| ADR-003 | Modular Architecture | Per-tenant module activation, independent deployment |
| ADR-004 | PostgreSQL | Multi-tenant isolation, JSONB, mature tooling |
| ADR-005 | Shared Schema Multi-Tenancy | Default isolation; upgradeable to schema/database isolation |
| ADR-006 | Ollama for Local AI | Self-hosted, offline-capable, data sovereignty |
| ADR-007 | Event-Driven Communication | Module independence, loose coupling |
| ADR-008 | Documentation Before Implementation | Architecture clarity, reduced rework |
| ADR-009 | PowerShell Scripts | Windows-native development environment |
| ADR-010 | Hatchling Build Backend | Modern Python build system |
| ADR-011 | MIT License | Maximum adoption, commercial SaaS compatibility |

---

*The architecture must serve the product, not the other way around. If a layer adds complexity without value, simplify it. If a pattern does not solve a real problem, do not implement it.*
