# Architectural Decision Log

**Version:** 1.0.0
**Status:** Active
**Last Updated:** 2026-07-25

---

## Purpose

This document records all significant architectural decisions made for MB Nexus. Each decision is documented with context, rationale, and status. This is the single source of truth for *why* the system is built the way it is.

When future developers or AI assistants encounter a design choice, this document explains the reasoning behind it.

---

## Decision Format

Each decision follows this template:

```
### ADR-{ID}: {Title}

**Date:** {YYYY-MM-DD}
**Status:** {Proposed | Accepted | Deprecated | Superseded by ADR-XXX}
**Deciders:** {Who made the decision}
**Context:** {What situation prompted this decision}

**Decision:** {What was decided}

**Consequences:** {What this means for the project}

**Alternatives Considered:** {What else was evaluated}
```

---

## Decisions

### ADR-001: Python as Primary Backend Language

**Date:** 2026-07-20
**Status:** Accepted
**Deciders:** Core Team
**Context:** MB Nexus needs a backend language that supports rapid development, has strong AI/ML ecosystem integration, and can be maintained by a small team.

**Decision:** Python 3.11+ is the primary backend language.

**Consequences:**
- Fast development iteration due to Python's simplicity
- Strong ecosystem for AI integration (Ollama, HuggingFace, LangChain)
- GIL limitations may require async patterns for concurrent workloads
- Team must maintain Python expertise

**Alternatives Considered:**
- Node.js: Rejected due to weaker AI/ML ecosystem
- Go: Rejected due to slower development speed, though better performance
- Rust: Rejected due to steep learning curve and slower iteration

---

### ADR-002: FastAPI as Web Framework

**Date:** 2026-07-20
**Status:** Accepted
**Deciders:** Core Team
**Context:** MB Nexus needs a Python web framework that supports async, auto-generates API documentation, and has good performance.

**Decision:** FastAPI is the web framework.

**Consequences:**
- Automatic OpenAPI documentation generation
- Native async support for concurrent request handling
- Strong Pydantic integration for data validation
- Growing ecosystem; fewer battle-tested patterns than Django/Flask

**Alternatives Considered:**
- Django: Rejected for being too heavyweight; ORM lock-in
- Flask: Rejected for lacking async support and auto-documentation
- Starlette: Considered but FastAPI provides more built-in features

---

### ADR-003: Modular Architecture

**Date:** 2026-07-20
**Status:** Accepted
**Deciders:** Core Team
**Context:** MB Nexus must serve different business types (MB Crunchy, Divija Constructions, generic ERP users) with different module requirements.

**Decision:** The system uses a modular architecture where business domains are isolated in self-contained modules.

**Consequences:**
- Modules can be developed, tested, and deployed independently
- Different businesses can activate only the modules they need
- Inter-module communication through events, not direct imports
- Slightly more complex initial setup
- Risk of module isolation violations if discipline is not maintained

**Alternatives Considered:**
- Monolithic: Rejected because it does not support per-tenant module activation
- Microservices: Rejected as premature; adds operational complexity without current need
- Plugin system: Considered but modules need more structure than a plugin system provides

---

### ADR-004: PostgreSQL as Primary Database

**Date:** 2026-07-20
**Status:** Accepted
**Deciders:** Core Team
**Context:** MB Nexus needs a reliable, scalable relational database that supports multi-tenant isolation through schemas and row-level security.

**Decision:** PostgreSQL is the primary database.

**Consequences:**
- Strong support for multi-tenant isolation (schemas, RLS)
- JSONB support for flexible data storage
- Mature ecosystem with excellent tooling
- Requires operational expertise for scaling

**Alternatives Considered:**
- MySQL: Rejected due to weaker multi-tenant features
- MongoDB: Rejected for lack of ACID transactions and complex query support
- SQLite: Rejected for no concurrent write support

---

### ADR-005: Multi-Tenant Shared Schema as Default

**Date:** 2026-07-25
**Status:** Accepted
**Deciders:** Chief Software Engineer
**Context:** The first deployment is self-hosted for MB Crunchy (single tenant). The SaaS deployment needs multi-tenant support. The architecture must support both without code changes.

**Decision:** Default isolation model is shared schema with `tenant_id` column. Separate schema and separate database options available for enterprise tenants.

**Consequences:**
- Simplest to implement and maintain
- Sufficient for most tenants
- Application layer must enforce tenant isolation rigorously
- Row-level security provides database-level safety net
- Enterprise tenants can upgrade to stronger isolation

**Alternatives Considered:**
- Separate database per tenant: Rejected as too expensive for small tenants
- Separate schema per tenant: Available as option, not default
- Shared database with view-based isolation: Rejected as too complex

---

### ADR-006: Ollama for Local AI

**Date:** 2026-07-20
**Status:** Accepted
**Deciders:** Core Team
**Context:** MB Nexus is self-hosted first. AI capabilities must work without cloud API dependencies. Data sovereignty requires local inference.

**Decision:** Ollama is the default local AI runtime. Remote APIs (Claude, GPT) are supported as optional alternatives.

**Consequences:**
- AI works offline and on-premises
- No data leaves the business network by default
- Model capability limited by local hardware
- Remote APIs available for tasks requiring more capability

**Alternatives Considered:**
- LangChain: Rejected as too abstract; Ollama is simpler for local inference
- Direct HuggingFace: Rejected due to setup complexity
- vLLM: Considered for future high-throughput needs

---

### ADR-007: Event-Driven Inter-Module Communication

**Date:** 2026-07-25
**Status:** Accepted
**Deciders:** Chief Software Engineer
**Context:** Modules must communicate without creating direct dependencies. A payment in the Finance module should trigger updates in the Inventory module without the Finance module knowing about Inventory.

**Decision:** Modules communicate through an event bus. Modules publish events; other modules subscribe. No direct module-to-module calls.

**Consequences:**
- Modules are truly independent and replaceable
- Eventual consistency (events may have slight delay)
- Event schema must be carefully versioned
- Debugging event flows requires good logging and tracing

**Alternatives Considered:**
- Direct function calls: Rejected because it creates coupling
- Message queue (RabbitMQ/Kafka): Considered for Phase 6; in-process event bus for now
- REST webhooks: Rejected as too heavy for in-process communication

---

### ADR-008: Documentation Before Implementation

**Date:** 2026-07-25
**Status:** Accepted
**Deciders:** Chief Software Engineer
**Context:** Previous development cycles produced code without clear architecture documentation, leading to inconsistencies and rework.

**Decision:** All architectural decisions are documented in `.ai/` before implementation. Module specifications are written before module code.

**Consequences:**
- Slower initial development but faster overall delivery
- Clearer architecture decisions reduce rework
- New team members (and AI assistants) have context
- Documentation becomes the source of truth

**Alternatives Considered:**
- Code-first with documentation after: Rejected because it leads to undocumented decisions
- Wiki-based documentation: Rejected because it becomes stale
- Inline-only documentation: Rejected because it does not capture architectural reasoning

---

### ADR-009: PowerShell as Primary Scripting Language

**Date:** 2026-07-25
**Status:** Accepted
**Deciders:** Chief Software Engineer
**Context:** The development environment is Windows-based. Scripts must work on the developer's machine.

**Decision:** All development scripts (bootstrap, clean, verify, doctor, update) are written in PowerShell.

**Consequences:**
- Scripts work natively on Windows
- Scripts can be adapted for cross-platform with PowerShell Core
- Bash alternatives may be needed for CI/CD (GitHub Actions uses Linux)
- Team must be comfortable with PowerShell syntax

**Alternatives Considered:**
- Python scripts: Referred for cross-platform but require Python to be installed first
- Makefiles: Rejected for poor Windows support
- Batch files: Rejected for limited functionality

---

### ADR-010: Hatchling as Build Backend

**Date:** 2026-07-25
**Status:** Accepted
**Deciders:** Principal Software Engineer
**Context:** The project needs a modern Python build system defined in `pyproject.toml`.

**Decision:** Hatchling is the build backend for the Python package.

**Consequences:**
- Simple configuration in `pyproject.toml`
- Fast build times
- Good integration with modern Python tooling
- Less mature than setuptools but sufficient for this project

**Alternatives Considered:**
- Setuptools: Rejected as legacy; complex configuration
- Poetry: Rejected because it replaces pip/virtualenv which the team already uses
- PDM: Considered but Hatchling is simpler

---

### ADR-011: MIT License

**Date:** 2026-07-20
**Status:** Accepted
**Deciders:** Core Team
**Context:** MB Nexus is open-source but needs a license that allows commercial use while protecting the project.

**Decision:** MIT License for the open-source core.

**Consequences:**
- Maximum adoption due to permissive terms
- Commercial SaaS can coexist with open-source
- No copyleft protection; competitors can use the code
- Community contributions are easier with permissive license

**Alternatives Considered:**
- Apache 2.0: Considered for patent protection; MIT chosen for simplicity
- GPL: Rejected because it complicates commercial SaaS
- AGPL: Rejected as too restrictive for adoption

---

*New decisions are added to the bottom of this list. Deprecated decisions are marked but never removed. The history of decisions is the history of the project.*
