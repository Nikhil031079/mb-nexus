# Development Principles

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-25

---

## Purpose

These principles are non-negotiable. They guide every decision, every commit, and every review. When in doubt, refer to these principles. When two principles conflict, the one closest to protecting the user wins.

---

## Principle 1: Keep Core Independent

The Core Layer knows nothing about business domains. It provides services; modules consume them. If a feature requires knowledge of a specific business, it belongs in a module, not in the Core.

**Why:** Business logic changes constantly. Core infrastructure does not. Tightly coupling them means every business change requires modifying the operating system. This is how projects become unmaintainable.

**How to apply:**
- If you find yourself adding a business-specific field to the Core Layer, stop. Create a module instead.
- If the Core Layer imports from a module, the dependency is inverted. Fix it.
- If you need a new Core service, define the interface first, then implement it.

---

## Principle 2: Modules Must Be Replaceable

Any module can be removed, replaced, or disabled without affecting the Core Layer or other modules. If removing a module requires modifying more than its own registration, the architecture has been violated.

**Why:** Businesses have different needs. A construction company does not need the same modules as a restaurant. The system must accommodate this without requiring architectural changes.

**How to apply:**
- Modules communicate through events, not direct imports.
- Modules own their data; no other module reads their tables.
- Modules register capabilities with the Core; the Core never reaches into modules.
- Test this: can you delete an entire module directory and have the system still boot?

---

## Principle 3: No Business Logic Inside Core

Core code does not know what an invoice is, what a customer is, or what inventory means. These are module concerns. The Core provides the mechanisms for modules to manage invoices, customers, and inventory, but it does not contain the logic itself.

**Why:** Business logic is the most volatile part of any system. It changes with regulations, market conditions, and customer requirements. Encapsulating it in modules protects the stable core from this volatility.

**How to apply:**
- Before adding code to the Core Layer, ask: "Is this specific to one business domain?" If yes, it belongs in a module.
- Before adding a generic function to the Core, ask: "Will at least three different modules use this?" If no, it probably belongs in a module's shared utilities.
- When in doubt, make it a module.

---

## Principle 4: Everything Must Be Testable

If a component cannot be tested in isolation, it is not well-designed. Every module, every service, every function must be testable without depending on external systems, other modules, or manual intervention.

**Why:** Untested code is broken code that has not been discovered yet. Tests are not optional documentation; they are the contract that guarantees behavior.

**How to apply:**
- Every function has at least one test.
- Every module has unit tests, integration tests, and at least one end-to-end test.
- External dependencies (databases, APIs, AI models) are mocked in unit tests.
- Test files live next to the code they test, or in the `tests/` directory for integration tests.
- If writing a test is difficult, the code is poorly designed. Refactor first.

---

## Principle 5: Documentation Before Implementation

Write the API documentation before writing the code. Write the module specification before writing the module. Write the architecture decision record before making the decision.

**Why:** Documentation forces clarity. If you cannot describe what you are building in plain language, you do not understand it well enough to build it. Documentation also creates a record that future developers (including your future self) can follow.

**How to apply:**
- Every new feature starts with a document in `.ai/` or `docs/`.
- API endpoints are documented in OpenAPI format before implementation.
- Module specifications follow the template in `.ai/MODULE_SPECIFICATION.md`.
- Architecture decisions are recorded in `.ai/DECISIONS.md` before implementation begins.

---

## Principle 6: Automation Over Manual Processes

If a human performs a task more than twice, it should be automated. If a process can fail, it should be tested automatically. If a deployment can introduce errors, it should be deployed through a pipeline.

**Why:** Manual processes are slow, error-prone, and do not scale. Automation is an investment that pays compound returns.

**How to apply:**
- Linting, formatting, and testing run automatically on every commit.
- Deployments are triggered by merge to main, not by manual action.
- Database migrations are automated and reversible.
- Environment setup is a single command (`.\bootstrap.ps1`).
- CI/CD pipelines validate every change before it reaches production.

---

## Principle 7: Small, Safe Commits

Every commit should be small enough to review in under 5 minutes. Every commit should pass all tests. Every commit should be deployable. If a commit does any of these things, it is too large.

**Why:** Large commits are impossible to review thoroughly. They introduce multiple risks simultaneously. They make rollback difficult. Small commits are easy to review, easy to test, and easy to revert.

**How to apply:**
- One logical change per commit.
- Commit messages follow conventional commits format.
- No commit introduces a failing test.
- No commit breaks an existing feature.
- If a feature requires multiple commits, each commit is independently valuable.

---

## Principle 8: Never Break Existing Features

Every change must pass the existing test suite. Every deployment must be backward-compatible with the previous version. Every database migration must be reversible.

**Why:** Users trust the system because it works consistently. Breaking existing features destroys that trust. Backward compatibility is not optional; it is a requirement.

**How to apply:**
- All existing tests must pass before a commit is accepted.
- API changes are additive (new endpoints, new fields) not destructive (removing fields, changing types).
- Database migrations have both forward and rollback scripts.
- Feature flags allow new features to be deployed without activating them.
- Rollback is always possible within 30 minutes of deployment.

---

## Principle 9: Simplicity Over Cleverness

Write code that the next developer can understand in 30 seconds. If a solution requires a clever trick, the solution is wrong. Complexity is the enemy of reliability.

**Why:** Clever code is hard to debug, hard to modify, and hard to hand off. Simple code is easy to understand, easy to change, and easy to trust. The goal is not to impress other developers; it is to ship reliable software.

**How to apply:**
- If you need a comment to explain what the code does, the code is too complex.
- If a function is longer than 30 lines, it should be broken into smaller functions.
- If a module has more than 10 files, it should be restructured.
- Use descriptive names, not abbreviations.
- Prefer explicit code over implicit magic.

---

## Principle 10: Data Belongs to the Business

The business owns its data. MB Nexus is the custodian, not the owner. Data must be exportable, deletable, and portable at all times.

**Why:** Data is the most valuable asset a business has. Any system that makes data hostage to the platform is unethical and unsustainable. Freedom to leave is freedom to trust.

**How to apply:**
- Every module provides data export in standard formats (CSV, JSON, PDF).
- Tenant data can be fully deleted on request (right to be forgotten).
- No cross-tenant data access, ever.
- Backups are owned by the business, not the platform.
- Data portability is a feature, not an afterthought.

---

*These principles are not suggestions. They are the foundation. If a future decision contradicts these principles, the principles win unless they are formally amended through the architecture decision process.*
