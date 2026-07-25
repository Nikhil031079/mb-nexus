# Coding Standards

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-25

---

## Python Standards

### Version

- Target: Python 3.11+
- Do not use features unavailable in Python 3.11
- Type hints are mandatory on all function signatures

### Formatting

- Line length: 100 characters maximum
- Formatter: ruff (with Black-compatible settings)
- Import sorting: ruff isort
- Run `ruff format` before committing

### Type Hints

```python
# Good
def create_invoice(customer_id: int, items: list[InvoiceItem]) -> Invoice:
    ...

# Bad
def create_invoice(customer_id, items):
    ...
```

- Use `from __future__ import annotations` at the top of every module for forward references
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

## Folder Conventions

### Application Structure

```
apps/
└── api/
    ├── app/
    │   ├── core/           # Framework-level services (Kernel, Events, Config)
    │   ├── modules/        # Business domain modules
    │   │   └── {module}/   # Each module is self-contained
    │   ├── api/            # Route handlers (thin controllers)
    │   └── main.py         # Application entry point
    ├── pyproject.toml
    └── requirements.txt
```

### Module Structure

Every module follows this exact structure:

```
modules/
└── {module_name}/
    ├── __init__.py
    ├── models.py           # Database models (SQLAlchemy)
    ├── schemas.py          # Pydantic request/response models
    ├── routes.py           # FastAPI router
    ├── services.py         # Business logic
    ├── events.py           # Event definitions and handlers
    ├── config.py           # Module-specific configuration
    ├── tests/
    │   ├── __init__.py
    │   ├── test_models.py
    │   ├── test_schemas.py
    │   ├── test_services.py
    │   └── test_routes.py
    └── README.md           # Module documentation
```

### File Naming

- Python files: `snake_case.py`
- Test files: `test_{module}.py`
- Schema files: `schemas.py` (one per module)
- Configuration files: lowercase with dots (`.env.example`, `pyproject.toml`)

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
| Protected | leading underscore | `_internal_method()` |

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
logger.warning(f"Invoice {invoice_id} has weird total {total}")  # f-string, unclear message
```

---

## Error Handling

### Principles

- Errors are expected, not exceptional
- Every error is caught, logged, and handled at the appropriate layer
- Errors are never silently swallowed
- Users see friendly messages; developers see full context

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
| Unit | `tests/` within module | Individual functions, classes | Fast (< 1s each) |
| Integration | `tests/` at root | Module interactions, API endpoints | Medium (< 10s each) |
| End-to-end | `tests/` at root | Full user workflows | Slow (< 60s each) |

### Test Naming

- `test_{function_name}_{scenario}_{expected_result}`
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
- Module specifications in `.ai/MODULE_SPECIFICATION.md`
- API documentation generated from code (OpenAPI)
- README files in every directory with non-trivial content

### User Documentation

- Setup instructions in root `README.md`
- Module-specific documentation in each module's `README.md`
- API documentation accessible at `/docs` (Swagger) and `/redoc`

---

## Comments Policy

### When to Comment

- Explaining *why* something is done a certain way
- Documenting non-obvious business rules
- Marking known limitations or technical debt
- Providing context for complex algorithms

### When NOT to Comment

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

## Pre-commit Hooks

The following checks run automatically before every commit:

1. `ruff check` - Linting
2. `ruff format` - Formatting
3. `pytest tests/ -x` - Tests (fast subset)
4. `mypy app/` - Type checking (future)

If any check fails, the commit is blocked. Fix the issue and try again.

---

*Code is read far more often than it is written. Write code for the reader, not the writer.*
