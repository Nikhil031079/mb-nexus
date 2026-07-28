# MB NEXUS INTENT CONTRACT

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-28

---

# 1. Purpose

The Intent Contract defines the standard communication model between AI reasoning systems and deterministic execution systems within MB Nexus.

Every AI-generated business recommendation must be represented as an Intent.

No AI component is permitted to execute business actions directly.

Instead, AI proposes an Intent.

The Control API validates the Intent.

Business policies determine whether approval is required.

Only approved Intents may be executed by deterministic workflows.

This contract ensures consistency, traceability, security, and reliability across the platform.

This document defines what MB Nexus promises to its users, operators, and contributors. It is a contract of intent: not a legal agreement, but a binding commitment on the direction of the project. Every design decision must honor these commitments.

---

## Commitments to Business Users

### You Will Own Your Data

- Your data is yours. MB Nexus is the custodian, not the owner.
- All data is exportable in standard formats (CSV, JSON, PDF) at any time.
- You can fully delete your data at any time (right to be forgotten).
- No data leaves your infrastructure unless you explicitly configure it to.
- Backups are owned by you, not the platform.

### You Will Not Be Locked In

- MB Nexus is open-source under the MIT license.
- The self-hosted version is always free.
- Data portability is a feature, not a premium capability.
- Standard formats ensure your data works with other systems.
- If you leave, you take everything with you.

### The System Will Be Reliable

- API response time (p95) under 200ms for standard operations.
- System uptime of 99.5% or higher.
- Mean time to recovery under 30 minutes for failures.
- All database migrations are reversible.
- Rollback is possible within 30 minutes of any deployment.

### The System Will Be Secure

- Authentication and authorization enforced on all endpoints (Phase 1+).
- Role-based access control with granular permissions.
- Audit logging for all data modifications.
- Encryption in transit (HTTPS) and at rest.
- No cross-tenant data access, ever.
- Secrets are never logged or exposed in error messages.

### The System Will Be Honest About AI

- AI provides suggestions; it never takes autonomous actions unless you explicitly configure it.
- Every AI interaction is logged and auditable.
- AI suggestions are clearly labeled as suggestions, not decisions.
- AI works offline by default through local inference (Ollama).
- Remote AI APIs (Claude, GPT-4) are available but optional.
- AI suggestion accuracy is measured and reported.

---

## Commitments to Operators

### You Can Self-Host

- The system runs on your infrastructure using Docker Compose.
- No external services are required for core functionality.
- AI runs locally through Ollama; no cloud API required.
- Environment setup is a single command: `.\bootstrap.ps1`.
- A health endpoint (`/health`) monitors system status.

### You Can Scale

- The architecture supports vertical scaling from Day 1.
- Horizontal scaling is supported in SaaS mode (Kubernetes).
- Database can be upgraded from SQLite to PostgreSQL without code changes.
- Multi-tenant isolation supports shared schema, separate schema, and separate database models.
- Each module can be enabled or disabled per tenant.

### You Will Be Informed

- Structured logging with correlation IDs for request tracing.
- Health checks for all critical components.
- Metrics collection for request latency, error rates, and AI performance.
- Feature flags for controlled rollout of new capabilities.
- Version information available at build time.

---

## Commitments to Developers

### The Codebase Will Be Maintainable

- Python 3.11+ with mandatory type hints on all function signatures.
- 100-character line length maximum, enforced by Ruff.
- Google-style docstrings on all public functions, classes, and modules.
- Consistent naming conventions (snake_case for Python, kebab-case for API endpoints).
- Clear separation between Core (domain-agnostic) and Module (business-specific) layers.

### The Codebase Will Be Testable

- Every function has at least one test.
- Test naming follows `test_{function_name}_{scenario}_{expected_result}`.
- Minimum 80% test coverage for new code; 95%+ for financial and security code.
- External dependencies (databases, APIs, AI models) are mocked in unit tests.
- Tests run fast: unit tests under 1 second each, integration tests under 10 seconds.

### The Architecture Will Be Documented

- All architectural decisions are recorded in ADRs before implementation.
- Module specifications are written before module code.
- API documentation is auto-generated from code (OpenAPI/Swagger).
- Every directory with non-trivial content has a README.
- Documentation is never stale; it is updated with every change.

### Changes Will Be Safe

- Every commit is small enough to review in under 5 minutes.
- All existing tests must pass before a commit is accepted.
- API changes are additive, not destructive.
- Database migrations have both forward and rollback scripts.
- Conventional commit messages: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`.

### Dependencies Will Be Minimal

- FastAPI and Pydantic for the API layer (well-maintained, widely used).
- Ruff for linting and formatting (fast, comprehensive).
- pytest for testing (industry standard).
- No unnecessary abstractions; the framework provides what we need.
- New dependencies are justified in writing before adoption.

---

## Commitments to the Community

### Contributions Are Welcome

- The MIT license ensures maximum compatibility.
- Module contributions follow a documented specification template.
- Code review is required for all contributions.
- AI-generated changes are reviewed with the same rigor as human-written code.
- The module system allows community-built modules to be shared independently.

### The Project Will Be Transparent

- Architecture decisions are documented and public.
- The roadmap is public and updated as the project evolves.
- Sprint reports document progress, including failures and learnings.
- Known technical debt is tracked and prioritized.
- The project does not make promises it cannot keep.

### The SaaS Will Not Undermine Open Source

- The self-hosted version is always free and feature-complete for core capabilities.
- SaaS adds managed hosting, enterprise features, and premium support.
- SaaS does not remove functionality from the community edition.
- Pricing is per-business, not per-user.
- The community edition is the foundation, not a teaser.

---

## Enforcement

This contract is enforced through:

1. **Test suites** - Automated tests verify system behavior matches commitments
2. **Code reviews** - Changes are reviewed against these commitments
3. **Architecture decisions** - New ADRs must not contradict this contract
4. **Sprint goals** - Each sprint maps to one or more commitments
5. **Sprint reports** - Progress against commitments is documented

When a commitment is found to be in conflict with practical constraints, the commitment is amended through the same process as the Constitution (see `01-CONSTITUTION.md`), not quietly dropped.

---

*This contract is the promise we make to everyone who uses, operates, or contributes to MB Nexus. Breaking it breaks trust. Keeping it builds it.*
