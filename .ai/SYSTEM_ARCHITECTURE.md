# System Architecture

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-25

---

## Overview

MB Nexus is a layered, modular, event-driven system. Each layer has a clear responsibility and communicates with adjacent layers through well-defined interfaces. No layer bypasses another. No layer reaches into another layer's internals.

The architecture is designed for two deployment modes that share 95% of the same code:

1. **Self-hosted** - Single tenant, runs on business infrastructure
2. **Commercial SaaS** - Multi-tenant, managed hosting

The difference between these modes is infrastructure configuration, not application code.

---

## Architecture Layers

```
┌─────────────────────────────────────────────┐
│              Presentation Layer              │
│         React / Next.js / TypeScript         │
├─────────────────────────────────────────────┤
│               API Layer                      │
│            FastAPI / REST / WebSocket         │
├─────────────────────────────────────────────┤
│               Core Layer                     │
│     Kernel / Events / Config / Logging       │
├─────────────────────────────────────────────┤
│                AI Layer                      │
│      Ollama / Prompts / Memory / Agents      │
├─────────────────────────────────────────────┤
│              Module Layer                    │
│   Crunchy / Constructions / ERP / Custom     │
├─────────────────────────────────────────────┤
│           Infrastructure Layer               │
│        PostgreSQL / Redis / Docker            │
└─────────────────────────────────────────────┘
```

---

## Layer 1: Presentation Layer

### Responsibility

User interface. The only layer that humans interact with directly.

### Components

- **Web Application** - React + Next.js + TypeScript
- **Mobile Application** - Future, React Native
- **Admin Dashboard** - System administration and tenant management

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

### Responsibility

Protocol translation, request validation, authentication, rate limiting, and response formatting. The API layer translates external requests into internal operations and internal results into external responses.

### Components

- **FastAPI Application** - HTTP server, request routing, validation
- **WebSocket Handler** - Real-time bidirectional communication
- **Authentication Middleware** - Token validation, session management
- **Rate Limiter** - Request throttling per tenant, per user
- **Schema Validator** - Request/response contract enforcement

### Design Principles

- The API layer contains zero business logic
- Request validation happens here; business validation happens in the Core or Module layer
- The API layer is stateless; all state lives in the Core or Infrastructure layer
- Every endpoint maps to exactly one service operation
- API versioning is handled through URL path prefixing (`/api/v1/`, `/api/v2/`)

### Communication

- Receives from: Presentation Layer
- Sends to: Core Layer
- Never reaches: Module Layer or Infrastructure Layer directly

---

## Layer 3: Core Layer

### Responsibility

The operating system of MB Nexus. The Core Layer provides the services that all modules depend on. It knows nothing about specific business domains; it provides the infrastructure that business modules use to implement their domain logic.

### Components

- **Kernel** - Application lifecycle, boot sequence, shutdown coordination
- **Event Bus** - Publish/subscribe messaging between components
- **Configuration Manager** - Environment variables, per-tenant settings, feature flags
- **Logging Service** - Structured logging, audit trails, log aggregation
- **Service Registry** - Module discovery, health monitoring, dependency resolution
- **Scheduler** - Background tasks, cron jobs, deferred operations
- **Cache Manager** - Cache invalidation, TTL management, distributed caching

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

### Responsibility

All artificial intelligence operations. This layer is a peer to the Core Layer, not a sublayer of it. It provides AI capabilities that modules and the Core Layer can use.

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
| Support AI | Customer-facing assistance and troubleshooting | When users ask for help |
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

### Responsibility

Business domain logic. Each module encapsulates a specific business function. Modules are independent, interchangeable, and self-contained.

### Components

Each module follows the structure defined in `.ai/MODULE_SPECIFICATION.md`. Examples:

- **MB Crunchy Module** - Operations specific to MB Crunchy
- **Divija Constructions Module** - Construction business operations
- **Finance Module** - Accounting, invoicing, payments
- **Inventory Module** - Stock management, procurement
- **CRM Module** - Customer relationship management
- **HR Module** - Human resources, payroll

### Design Principles

- Modules never depend on each other; they communicate through the Event Bus
- Modules register their routes, schemas, models, and services with the Core Layer
- Modules own their database tables exclusively; no cross-module table access
- Modules can be enabled/disabled per tenant without affecting others
- Modules are developed, tested, and deployed independently

### Communication

- Receives from: Core Layer
- Sends to: Core Layer (events), Infrastructure Layer (data persistence)
- Never reaches: API Layer or Presentation Layer directly (always through the Core)

---

## Layer 6: Infrastructure Layer

### Responsibility

Data persistence, caching, message queuing, and external system integration. The Infrastructure Layer is the foundation that all other layers ultimately depend on.

### Components

- **PostgreSQL** - Primary data store
- **Redis** - Caching, session storage, real-time messaging
- **File Storage** - Document uploads, generated reports, exports
- **Message Queue** - Background job processing (future: Celery/RQ)
- **External APIs** - Third-party integrations (payment gateways, email, SMS)

### Design Principles

- The Infrastructure Layer is accessed only through the Core Layer
- Module-specific database access goes through the Core Layer's data access patterns
- Database schemas are versioned and migrated through the Core Layer
- Backups are automated and tested
- Infrastructure can be swapped (e.g., PostgreSQL to MySQL) without affecting the Module Layer

### Communication

- Receives from: Core Layer
- Sends to: Core Layer (data, status)
- Never reaches: API Layer or Presentation Layer

---

## Cross-Cutting Concerns

These concerns span multiple layers and are handled by specific mechanisms:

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

## Data Flow

### Standard Request

```
User -> Presentation Layer -> API Layer -> Core Layer -> Module Layer -> Infrastructure Layer
                                                                                    |
User <- Presentation Layer <- API Layer <- Core Layer <- Module Layer <- Infrastructure Layer
```

### AI-Assisted Request

```
User -> Presentation Layer -> API Layer -> Core Layer -> AI Layer
                                                              |
                                                         Model Inference
                                                              |
User <- Presentation Layer <- API Layer <- Core Layer <- Module Layer (applies AI suggestion)
```

### Event-Driven Flow

```
Module A -> Core Layer (Event Bus) -> Module B
                                          |
                                     Processes Event
                                          |
                                     Core Layer (Event Bus) -> Module C
```

---

## Deployment Architecture

### Self-Hosted

```
┌─────────────────────────────────────┐
│           Docker Compose             │
│                                      │
│  ┌─────────┐  ┌─────────┐          │
│  │   API   │  │   Web   │          │
│  │ (FastAPI)│  │(Next.js)│          │
│  └────┬────┘  └────┬────┘          │
│       │             │               │
│  ┌────┴─────────────┴────┐         │
│  │    Core + Modules      │         │
│  └────────────┬──────────┘         │
│               │                     │
│  ┌────────────┴──────────┐         │
│  │  PostgreSQL + Redis    │         │
│  └───────────────────────┘         │
│                                      │
│  ┌───────────────────────┐         │
│  │  Ollama (Local AI)     │         │
│  └───────────────────────┘         │
└─────────────────────────────────────┘
```

### Commercial SaaS

```
┌─────────────────────────────────────┐
│         Kubernetes Cluster           │
│                                      │
│  ┌──────────────────────────┐      │
│  │  Load Balancer / Ingress  │      │
│  └────────────┬─────────────┘      │
│               │                     │
│  ┌────────────┴─────────────┐      │
│  │   API Pods (N instances)  │      │
│  └────────────┬─────────────┘      │
│               │                     │
│  ┌────────────┴─────────────┐      │
│  │   Core + Modules Pods     │      │
│  └────────────┬─────────────┘      │
│               │                     │
│  ┌────────────┴─────────────┐      │
│  │  PostgreSQL (per-tenant   │      │
│  │  schemas or databases)    │      │
│  └──────────────────────────┘      │
│                                      │
│  ┌──────────────────────────┐      │
│  │  Redis Cluster            │      │
│  └──────────────────────────┘      │
│                                      │
│  ┌──────────────────────────┐      │
│  │  GPU Nodes (AI Inference) │      │
│  └──────────────────────────┘      │
└─────────────────────────────────────┘
```

---

*The architecture must serve the product, not the other way around. If a layer adds complexity without value, simplify it. If a pattern does not solve a real problem, do not implement it.*
