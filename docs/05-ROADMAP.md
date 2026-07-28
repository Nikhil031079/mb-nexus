# Roadmap

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-28

---

## Overview

This roadmap defines the phases of MB Nexus development from initial foundation through commercial SaaS launch. Each phase has clear objectives, deliverables, and success criteria. Phases are sequential; each builds on the previous.

The roadmap is not a timeline. It is a sequence. Speed depends on complexity, resources, and learning from each phase. The only rule is: **no phase begins until the previous phase is production-validated.**

---

## Phase 0: Foundation

**Status:** IN PROGRESS (6 of ~8 sprints complete)
**Objective:** Establish the engineering foundation that all future development depends on.

### Completed Sprints

| Sprint | Focus | Tests |
|--------|-------|-------|
| Sprint 001 | Engineering Foundation (repo cleanup, Docker, testing, scripts) | 7 |
| Sprint 002 | MB Nexus Core (10 core packages: kernel, config, events, lifecycle, etc.) | 107 |
| Sprint 1.5 | Architecture Blueprint (11 docs, 11 ADRs) | 0 |
| Sprint 003 | Platform Runtime (8 platform packages: runtime, identity, storage, etc.) | 208 |
| Sprint 004 | Identity & Access Management (authentication, authorization, sessions, audit) | 322 |
| Sprint 005 | Database Foundation & Multi-Tenant System | 444 |
| Sprint 006 | Retail Commerce Foundation (Inventory - first business capability) | 616 |

### Remaining Work

| Deliverable | Status |
|-------------|--------|
| Architecture blueprint (`.ai/` documents) | Done |
| JWT authentication & permission enforcement | Planned (Sprint 007) |
| CI/CD pipeline (GitHub Actions) | Not started |
| Pre-commit hooks configuration | Not started |

### Exit Criteria

- All `.ai/` blueprint documents complete and reviewed
- Authentication and authorization working end-to-end with JWT
- CI/CD pipeline functional
- Development environment fully operational
- Frontend connected to backend API

---

## Phase 1: Core Platform

**Status:** NOT STARTED
**Objective:** Build the operating system layer that modules run on.

### Deliverables

| Deliverable | Description |
|-------------|-------------|
| Kernel | Application lifecycle, boot sequence, graceful shutdown |
| Event Bus | Publish/subscribe messaging between components |
| Configuration Manager | Environment, per-tenant, and feature flag management |
| Service Registry | Module discovery, health monitoring |
| Authentication System | JWT-based auth, role-based access control |
| Tenant Manager | Multi-tenant isolation, onboarding, configuration |
| Database Migrations | Alembic-based migration framework |
| Logging Infrastructure | Structured logging, audit trails |
| Background Scheduler | Cron jobs, deferred operations |
| PostgreSQL Integration | Persistent data storage |
| Redis Integration | Caching, session storage |

### Expected Outcomes

- A platform that modules can register with and use
- Multi-tenant isolation verified with test tenants
- Authentication and authorization working end-to-end
- All infrastructure services monitored and logged

### Exit Criteria

- Kernel boots and shuts down cleanly
- Event bus handles 1000+ events/second
- Tenant isolation verified by security review
- Authentication tested with 10+ concurrent users
- All core services have >90% test coverage

---

## Phase 2: MB Crunchy Module

**Status:** NOT STARTED
**Objective:** Build the first production module for the first production customer.

### Deliverables

| Deliverable | Description |
|-------------|-------------|
| MB Crunchy Module | Business operations specific to MB Crunchy |
| Data Import | Migration of existing MB Crunchy data |
| Workflow Automation | Automated routine business processes |
| Dashboard | Real-time business metrics and KPIs |
| AI Integration | Business-specific AI assistance |
| User Training | Documentation and training materials |

### Expected Outcomes

- MB Crunchy runs daily operations through MB Nexus
- All existing workflows migrated and validated
- Measurable improvement in operational efficiency
- Users trained and actively using the system

### Exit Criteria

- 80%+ of MB Crunchy staff using the system daily
- 50%+ reduction in core workflow completion time
- Zero data loss during migration
- System uptime >99.5% over 30-day period
- User satisfaction score >4/5

---

## Phase 3: Divija Constructions Module

**Status:** NOT STARTED
**Objective:** Validate the module system with a second, different business.

### Deliverables

| Deliverable | Description |
|-------------|-------------|
| Divija Constructions Module | Construction business operations |
| Module System Validation | Prove modules are truly independent |
| Configuration Framework | Business-specific configuration without code changes |
| Cross-module Testing | Verify module isolation and independence |

### Expected Outcomes

- Divija Constructions operational on MB Nexus
- Module system proven to support different business types
- Configuration-driven customization validated
- No modifications to the Core Platform required

### Exit Criteria

- Divija Constructions module developed and deployed without modifying Core
- Module activation/deactivation works per tenant
- Different business workflows coexist on the same platform
- Performance remains stable with 2+ active modules

---

## Phase 4: General ERP Modules

**Status:** NOT STARTED
**Objective:** Build reusable business modules that any company can use.

### Deliverables

| Deliverable | Description |
|-------------|-------------|
| Finance Module | Invoicing, payments, accounting, tax |
| Inventory Module | Stock management, procurement, warehousing |
| CRM Module | Customer management, pipeline, communication |
| HR Module | Employee management, payroll, leave |
| Project Management Module | Tasks, timelines, resources, milestones |
| Reporting Module | Cross-module analytics and reporting |

### Expected Outcomes

- 6+ general-purpose modules available
- Any business can compose its own operating system from modules
- Module marketplace concept validated
- Community contributions begin

### Exit Criteria

- Each module has >80% test coverage
- Module documentation is complete and accurate
- Modules can be activated/deactivated per tenant
- Cross-module data sharing works through events
- At least 3 external businesses using 2+ general modules

---

## Phase 5: AI Automation

**Status:** NOT STARTED
**Objective:** Embed AI throughout the platform as a core operational capability.

### Deliverables

| Deliverable | Description |
|-------------|-------------|
| AI Agent Framework | Multi-agent orchestration |
| Business Analyst AI | Automated data analysis and reporting |
| Workflow AI | Intelligent process optimization |
| Natural Language Interface | Ask questions about business data in plain English |
| Predictive Analytics | Forecasting, trend detection, anomaly alerts |
| Document AI | OCR, extraction, classification, summarization |

### Expected Outcomes

- AI handles 60%+ of routine business tasks
- Users interact with the system through natural language
- Predictive insights drive proactive business decisions
- AI accuracy exceeds 85% on domain-specific tasks

### Exit Criteria

- AI response time <5 seconds for standard queries
- AI suggestion accuracy >85% across all modules
- AI handles routine tasks without human intervention
- All AI actions are logged and auditable
- Users report measurable time savings from AI features

---

## Phase 6: Commercial SaaS

**Status:** NOT STARTED
**Objective:** Launch the commercial offering for businesses that prefer managed hosting.

### Deliverables

| Deliverable | Description |
|-------------|-------------|
| SaaS Platform | Multi-tenant managed hosting |
| Billing System | Subscription management, invoicing |
| Self-Service Onboarding | Businesses can sign up and configure themselves |
| SLA Management | Uptime guarantees, monitoring, alerting |
| Enterprise Features | SSO, advanced analytics, compliance certifications |
| Support Portal | Ticketing, knowledge base, live chat |

### Expected Outcomes

- 10+ paying SaaS customers
- Revenue covers infrastructure costs
- Customer acquisition cost < 12-month LTV
- SaaS offering does not reduce open-source feature set

### Exit Criteria

- SaaS platform handles 50+ tenants simultaneously
- Billing system processes payments correctly
- SLA of 99.9% uptime maintained over 90 days
- Enterprise security requirements met (SOC2, GDPR)
- Customer satisfaction score >4/5

---

## Phase Transitions

Each phase transition requires:

1. **Production validation** - The previous phase's deliverables are running in production
2. **Architecture review** - The architecture supports the next phase without major restructuring
3. **Stakeholder approval** - The business confirms readiness to proceed
4. **Documentation complete** - All decisions, learnings, and configurations are documented

No phase is started based on assumptions. Every phase starts with evidence.

---

## Risk Factors

| Risk | Impact | Mitigation |
|------|--------|------------|
| MB Crunchy data migration complexity | Delays Phase 2 | Start data analysis early, build migration tools incrementally |
| AI model performance insufficient | Delays Phase 5 | Start with simple rule-based automation, upgrade to AI progressively |
| Module isolation violations | Blocks Phase 3+ | Enforce strict module boundaries from Phase 1, test regularly |
| Scalability limits discovered late | Blocks Phase 6 | Load test at each phase, not just before SaaS launch |
| Community adoption slower than expected | Delays Phase 6 revenue | Focus on product quality over marketing; quality drives adoption |

---

## MB Crunchy Validation Strategy

MB Crunchy is not a "pilot customer" or "beta tester." MB Crunchy is the production customer whose success is the prerequisite for everything that follows.

### Principles

1. **Real workflows, not toy examples.** Every feature must solve an actual MB Crunchy pain point.
2. **Zero disruption.** The system must not break existing MB Crunchy operations. Migration is gradual, reversible, and validated at every step.
3. **Measurable improvement.** Every feature must have a metric. "This is better" is not acceptable. "This reduces invoice processing time from 4 hours to 30 minutes" is.
4. **MB Crunchy gets first access.** New features are deployed to MB Crunchy before they are released to anyone else.
5. **MB Crunchy data is sacred.** No feature should require MB Crunchy to expose data they are not comfortable sharing.

### Success Criteria

| Metric | Target | Measurement |
|--------|--------|-------------|
| Time to complete core workflows | 50% reduction | Before/after timing |
| Data entry errors | 80% reduction | Error rate comparison |
| Decision-making speed | 3x faster | Time from data to action |
| System uptime | 99.5%+ | Monthly availability |
| User adoption | 80%+ of staff | Active users / total staff |

---

## Commercial SaaS Strategy

The commercial offering exists to serve businesses that cannot or do not want to self-host. It is not the primary revenue model; it is the accessibility model.

### What the SaaS Offers

- Managed hosting with guaranteed uptime
- Automatic updates and security patches
- Premium support with SLA
- Multi-tenant isolation with dedicated resources
- Advanced AI features (larger models, more compute)
- Compliance certifications (SOC2, GDPR)

### What the SaaS Does Not Replace

- The open-source self-hosted version
- The right to run MB Nexus entirely offline
- The community edition's feature set
- Data ownership by the business

### Pricing Philosophy

- **Free tier:** Core modules, limited users, community support
- **Business tier:** All modules, unlimited users, premium support
- **Enterprise tier:** Custom deployments, dedicated infrastructure, SLA

Pricing is per-business, not per-user. The value of the system increases with the business, not with the number of seats.

---

*A roadmap is a hypothesis about the future. Update it as you learn, but never abandon it without a better one.*
