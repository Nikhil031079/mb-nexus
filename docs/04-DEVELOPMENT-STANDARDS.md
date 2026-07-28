# Development Standards

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-28

---

## Purpose

This document defines the coding standards, testing requirements, documentation rules, and development workflows for MB Nexus. Every contributor follows these standards. Code that does not meet these standards is not merged.

---

## Python Standards

### Version and Runtime

- Target: Python 3.11+
- Do not use features unavailable in Python 3.11
- Type hints are mandatory on all function signatures
- Use `from __future__ import annotations` at the top of every module for forward references

### Formatting

| Rule | Value |
|------|-------|
| Line length | 100 characters maximum |
| Formatter | Ruff (Black-compatible) |
| Import sorting | Ruff isort |
| Check command | `ruff format --check .` |
| Fix command | `ruff format .` |

### Type Hints

```python
# Good
def create_invoice(customer_id: int, items: list[InvoiceItem]) -> Invoice:
    ...

# Bad
def create_invoice(customer_id, items):
    ...
```

- Prefer `dict[str, Any]` over `Dict[str, Any]`
- Prefer `list[T]` over `List[T]`
- Use `Optional[T]` only when `None` is a valid value; otherwise use a sentinel or raise

### Import Order

1. Standard library
2. Third-party packages
3. Local application packages
4. Separated by blank lines

```python
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.config import settings
from app.core.events import EventBus
```

### Docstrings

- All public functions, classes, and modules have docstrings
- Use Google-style docstrings
- Docstrings explain *why*, not *what* (the code shows what)

```python
def calculate_tax(invoice: Invoice, tax_rate: Decimal) -> Decimal:
    """Calculate tax for an invoice using the applicable tax rate.

    Tax is calculated on the subtotal after discounts but before shipping.
    This follows the standard accounting practice for the target market.
    """
    ...
```

---

## Naming Conventions

### Python

| Element | Convention | Example |
|---------|-----------|---------|
| Module/file | snake_case | `invoice_service.py` |
| Class | PascalCase | `InvoiceService` |
| Function | snake_case | `create_invoice()` |
| Variable | snake_case | `invoice_total` |
| Constant | UPPER_SNAKE_CASE | `MAX_RETRY_COUNT` |
| Private | leading underscore | `_validate_amount()` |

### Database

| Element | Convention | Example |
|---------|-----------|---------|
| Table | snake_case, plural | `invoices` |
| Column | snake_case | `created_at` |
| Primary key | `id` | `id` |
| Foreign key | `{table}_id` | `customer_id` |
| Index | `ix_{table}_{column}` | `ix_invoices_customer_id` |
| Unique constraint | `uq_{table}_{column}` | `uq_users_email` |

### API

| Element | Convention | Example |
|---------|-----------|---------|
| Endpoint | kebab-case | `/api/v1/invoices/{invoice_id}` |
| Query param | snake_case | `?page_size=20` |
| JSON field | snake_case | `{"invoice_total": 100.00}` |
| Header | Title-Case | `X-Tenant-ID` |

### Events

| Element | Convention | Example |
|---------|-----------|---------|
| Event name | past_tense verb | `invoice.created` |
| Event data | snake_case | `{"invoice_id": 1, "amount": 100.00}` |

---

## Logging

### Structure

```python
import logging

logger = logging.getLogger(__name__)
```

- Use named loggers, not the root logger
- Every module gets its own logger
- Log format: `%(asctime)s | %(levelname)-8s | %(name)s | %(message)s`

### Levels

| Level | When to Use | Example |
|-------|------------|---------|
| DEBUG | Detailed diagnostic information | Variable values, function entry/exit |
| INFO | Normal operational events | Request received, task completed |
| WARNING | Unexpected but recoverable events | Retry attempt, degraded performance |
| ERROR | Operation failed, requires attention | Database connection failed, API call timed out |
| CRITICAL | System cannot continue | Data corruption, security breach |

### Rules

- Never log passwords, secrets, or PII (personally identifiable information)
- Log structured data (key=value pairs), not free-form text
- Include correlation IDs for request tracing
- Log at the appropriate level; do not use ERROR for expected conditions
- Log the full exception chain, not just the final exception

```python
# Good
logger.warning("Invoice %d total is negative: %.2f", invoice_id, total)

# Bad
logger.warning(f"Invoice {invoice_id} has weird total {total}")
```

---

## Error Handling

### Exception Hierarchy

```python
class MBNexusError(Exception):
    """Base exception for all MB Nexus errors."""

class ValidationError(MBNexusError):
    """Input validation failed."""

class NotFoundError(MBNexusError):
    """Requested resource does not exist."""

class ConflictError(MBNexusError):
    """Operation conflicts with current state."""

class PermissionError(MBNexusError):
    """User lacks permission for this operation."""

class ConfigurationError(MBNexusError):
    """System configuration is invalid or missing."""
```

### API Error Responses

```json
{
    "error": {
        "code": "INVOICE_NOT_FOUND",
        "message": "Invoice with ID 12345 does not exist",
        "details": {},
        "timestamp": "2026-07-25T10:30:00Z"
    }
}
```

### Rules

- Catch specific exceptions, never bare `except:`
- Wrap low-level exceptions in domain-specific exceptions before passing to the layer above
- Never expose internal error details (stack traces, SQL queries) in API responses
- All errors are logged before being raised
- Error messages are actionable: they tell the user what went wrong and what to do about it

---

## Testing Standards

### Test Structure

```python
class TestInvoiceService:
    """Tests for invoice creation and management."""

    def test_create_invoice_with_valid_items(self):
        """Valid items produce an invoice with correct totals."""
        ...

    def test_create_invoice_with_empty_items_rejected(self):
        """Empty item list raises ValidationError."""
        ...

    def test_create_invoice_calculates_tax(self):
        """Tax is applied to subtotal after discounts."""
        ...
```

### Test Organization

| Test Type | Location | What It Tests | Speed |
|-----------|----------|---------------|-------|
| Unit | `tests/` | Individual functions, classes | Fast (< 1s each) |
| Integration | `tests/` | Module interactions, API endpoints | Medium (< 10s each) |
| End-to-end | `tests/` | Full user workflows | Slow (< 60s each) |

### Test Naming

- Format: `test_{function_name}_{scenario}_{expected_result}`
- Example: `test_create_invoice_empty_items_raises_validation_error`

### Coverage

- Minimum 80% line coverage for new code
- Critical paths (financial, security) require 95%+ coverage
- Coverage reports generated in CI

### What to Test

- Happy path (correct input, expected output)
- Edge cases (empty input, maximum values, boundary conditions)
- Error cases (invalid input, missing data, permission denied)
- Concurrency (simultaneous access, race conditions)

### What Not to Test

- Third-party library internals
- Simple property accessors
- Framework code (FastAPI, SQLAlchemy)
- Trivially simple code with no logic

---

## Documentation Standards

### Code Documentation

- Every public function has a docstring
- Every module has a module-level docstring
- Complex algorithms have inline comments explaining the approach
- No comments that restate the code

### Architecture Documentation

- All architecture decisions recorded in `.ai/DECISIONS.md`
- Module specifications follow `.ai/MODULE_SPECIFICATION.md` template
- API documentation generated from code (OpenAPI at `/docs` and `/redoc`)
- README files in every directory with non-trivial content

### Comments Policy

When to comment:
- Explaining *why* something is done a certain way
- Documenting non-obvious business rules
- Marking known limitations or technical debt
- Providing context for complex algorithms

When NOT to comment:
- Restating what the code does (`# increment counter` above `counter += 1`)
- Explaining obvious logic
- Documenting what has been changed (use git for that)
- Leaving TODO comments without a linked issue

### TODO Format

```python
# TODO(owner): description [ISSUE-123]
# FIXME: description [ISSUE-456]
# HACK: temporary workaround for [ISSUE-789]
```

Every TODO has an owner and a linked issue. Orphaned TODOs are deleted after 30 days.

---

## Git Workflow

### Branch Strategy

- `main` - Production-ready code, always deployable
- `feature/*` - New features, branched from `main`
- `fix/*` - Bug fixes, branched from `main`
- `docs/*` - Documentation changes, branched from `main`

### Commit Messages

Follow conventional commits format:

```
<type>(<scope>): <description>

[optional body]

[optional footer]
```

Types:
- `feat:` - New feature
- `fix:` - Bug fix
- `docs:` - Documentation change
- `refactor:` - Code refactoring without behavior change
- `test:` - Adding or updating tests
- `chore:` - Maintenance tasks
- `perf:` - Performance improvement

Examples:
```
feat(inventory): add stock adjustment endpoint
fix(auth): prevent race condition in session creation
docs(architecture): update deployment diagram
```

### Commit Rules

- One logical change per commit
- Every commit must pass all tests
- Every commit must be deployable
- Commit messages are concise and descriptive
- No commit introduces a failing test

---

## Pre-commit Checks

The following checks run before every commit:

1. `ruff check .` - Linting
2. `ruff format --check .` - Formatting
3. `pytest tests/ -x` - Tests (fail-fast)
4. Type checking (future: mypy)

If any check fails, the commit is blocked. Fix the issue and try again.

---

## Development Environment

### Setup

```powershell
.\bootstrap.ps1
```

This single command:
- Creates Python virtual environment
- Installs all dependencies
- Installs pre-commit hooks
- Validates the development environment

### Useful Commands

| Command | Purpose |
|---------|---------|
| `.\scripts\bootstrap.ps1` | Full environment setup |
| `.\scripts\verify.ps1` | Run all checks (lint + format + test) |
| `.\scripts\doctor.ps1` | Diagnose environment issues |
| `.\scripts\clean.ps1` | Remove build artifacts and caches |
| `.\scripts\update.ps1` | Update dependencies |

### Backend Development

```powershell
# Run the API server
cd apps/api
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Run tests
pytest tests/ -v

# Lint and format
ruff check .
ruff format .
```

### Frontend Development

```powershell
# Run the dev server
cd apps/web
npm run dev

# Build for production
npm run build

# Lint
npm run lint
```

---

*Code is read far more often than it is written. Write code for the reader, not the writer.*
