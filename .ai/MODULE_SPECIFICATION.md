# Module Specification

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-25

---

## Philosophy

A module is a self-contained business domain. It encapsulates everything needed for one business function: data models, business logic, API endpoints, and AI capabilities. Modules are independent, interchangeable, and replaceable.

The system does not care what a module does internally. It cares that the module follows the contract defined here.

---

## Module Identity

Every module has:

| Property | Description | Example |
|----------|-------------|---------|
| `name` | Unique identifier | `mb_crunchy` |
| `display_name` | Human-readable name | `MB Crunchy Operations` |
| `version` | Semantic version | `1.0.0` |
| `description` | One-line purpose | `Business operations for MB Crunchy` |
| `author` | Creator/team | `MB Nexus Core Team` |
| `category` | Domain category | `business_operations` |

---

## Module Structure

Every module follows this exact directory structure:

```
modules/
└── {module_name}/
    ├── __init__.py           # Module registration and metadata
    ├── models.py             # SQLAlchemy database models
    ├── schemas.py            # Pydantic request/response schemas
    ├── routes.py             # FastAPI router (thin controllers)
    ├── services.py           # Business logic (the real work)
    ├── events.py             # Event definitions and handlers
    ├── config.py             # Module-specific configuration
    ├── ai.py                 # AI capabilities (optional)
    ├── README.md             # Module documentation
    └── tests/
        ├── __init__.py
        ├── conftest.py       # Module-specific test fixtures
        ├── test_models.py
        ├── test_schemas.py
        ├── test_services.py
        ├── test_routes.py
        └── test_events.py
```

---

## Module Components

### Purpose (Required)

Every module must answer these questions in its README:

1. What business problem does this module solve?
2. Who uses this module?
3. What are the core workflows?
4. What data does this module manage?
5. What other modules might this module interact with (through events only)?

### Dependencies (Required)

Modules declare their dependencies on Core services:

```python
# Module's __init__.py
REQUIRED_CORE_SERVICES = [
    "event_bus",       # Uses the event system
    "config_manager",  # Reads configuration
    "scheduler",       # Registers background tasks
    "logger",          # Uses structured logging
]

OPTIONAL_CORE_SERVICES = [
    "ai_layer",        # Uses AI capabilities (degrades gracefully without)
]
```

Modules must never declare dependencies on other modules. Inter-module communication is through events only.

### Permissions (Required)

Modules declare the permissions they require and provide:

```python
# Module's __init__.py
REQUIRED_PERMISSIONS = [
    "invoices.read",
    "invoices.create",
    "invoices.update",
    "invoices.delete",
]

PROVIDED_PERMISSIONS = [
    "invoices.read",       # Other modules can request invoice data
    "invoices.export",     # Other modules can export invoice data
]
```

Permission naming convention: `{resource}.{action}`

### Events (Required)

Modules declare the events they publish and subscribe to:

```python
# Module's events.py
PUBLISHED_EVENTS = [
    "invoice.created",
    "invoice.paid",
    "invoice.cancelled",
]

SUBSCRIBED_EVENTS = [
    "customer.created",     # Triggered by CRM module
    "payment.received",     # Triggered by Finance module
]
```

Event naming convention: `{resource}.{past_tense_verb}`

### Database Ownership (Required)

Modules own their database tables exclusively:

```python
# Module's models.py
from sqlalchemy import Column, Integer, String, Numeric, ForeignKey

class Invoice(Base):
    __tablename__ = "invoices"  # Module prefix not needed; table name is unique within the module

    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, nullable=False)  # Reference by ID, not ForeignKey
    amount = Column(Numeric(10, 2), nullable=False)
    status = Column(String(20), default="draft")
    created_at = Column(DateTime, default=func.now())
```

Rules:
- Each module creates its own tables during startup
- Tables are prefixed with the module name in multi-database deployments: `{module}_{table}`
- Foreign keys between modules reference IDs only; no JOINs across module boundaries
- Migrations are versioned and reversible

### Public APIs (Required)

Modules expose their functionality through FastAPI routers:

```python
# Module's routes.py
from fastapi import APIRouter, Depends
from app.core.auth import require_permission

router = APIRouter(prefix="/api/v1/{module_name}", tags=[module_name])

@router.get("/invoices/{invoice_id}")
async def get_invoice(
    invoice_id: int,
    _=Depends(require_permission("invoices.read")),
):
    """Retrieve a specific invoice."""
    return await invoice_service.get(invoice_id)
```

Rules:
- Routes are thin controllers; business logic lives in `services.py`
- Every route requires explicit permission
- Response schemas are defined in `schemas.py`
- Error responses follow the standard error format
- API versioning is handled at the route prefix level

### AI Capabilities (Optional)

Modules can provide AI-powered features:

```python
# Module's ai.py
from app.ai import AIConfig

AI_CAPABILITIES = [
    {
        "name": "invoice_categorization",
        "description": "Automatically categorize invoices by type",
        "model": "local",  # "local" | "remote" | "any"
        "prompt_template": "prompts/claude/invoice_categorization.md",
        "input_fields": ["invoice_items", "vendor_name"],
        "output_fields": ["category", "confidence"],
    },
    {
        "name": "expense_forecast",
        "description": "Forecast next month's expenses based on historical data",
        "model": "local",
        "prompt_template": "prompts/claude/expense_forecast.md",
        "input_fields": ["historical_expenses", "date_range"],
        "output_fields": ["forecast_amount", "confidence", "trend"],
    },
]
```

Rules:
- AI capabilities are registered with the AI Layer during module initialization
- AI suggestions are always presented to users for confirmation
- AI responses are logged and auditable
- Modules degrade gracefully if the AI Layer is unavailable

### Future Extensibility (Required)

Every module must document how it can be extended:

```markdown
## Extension Points

### Custom Fields
Users can add custom fields to invoices through the configuration system.
Define custom fields in the tenant configuration under `modules.mb_crunchy.custom_fields.invoice`.

### Webhooks
External systems can subscribe to invoice events through the webhook system.
Configure webhooks in the tenant configuration under `modules.mb_crunchy.webhooks`.

### Reports
Custom reports can be added by placing report templates in `modules/{module_name}/reports/`.
```

---

## Module Lifecycle

### Registration

When the application starts, the Core Layer discovers and registers modules:

1. Scans `modules/` directory for Python packages
2. Reads each module's `__init__.py` for metadata
3. Validates required Core services are available
4. Creates database tables if they do not exist
5. Registers routes, events, and permissions
6. Marks module as "ready"

### Activation

Modules can be activated or deactivated per tenant:

```python
# Tenant configuration
{
    "active_modules": [
        "mb_crunchy",
        "finance",
        "inventory",
    ],
    "disabled_modules": [
        "crm",  # Exists but not active for this tenant
    ]
}
```

### Deactivation

When a module is deactivated:
- Its routes return 404
- Its events are not published or subscribed
- Its data is preserved but not accessible through the API
- Its tables are not migrated during updates
- Reactivation restores full functionality immediately

---

## Module Development Workflow

1. **Specification** - Write `README.md` with purpose, workflows, and data model
2. **Models** - Define database models in `models.py`
3. **Schemas** - Define API schemas in `schemas.py`
4. **Services** - Implement business logic in `services.py`
5. **Routes** - Wire up API endpoints in `routes.py`
6. **Events** - Define and handle events in `events.py`
7. **Tests** - Write tests for all components
8. **Documentation** - Update module README with API reference
9. **Registration** - Register with the Core Layer
10. **Review** - Architecture review before merge

---

## Module Quality Checklist

Before a module is considered production-ready:

- [ ] All required components present (models, schemas, services, routes, events, tests)
- [ ] README is complete with all required sections
- [ ] Permissions are declared and tested
- [ ] Events are declared and tested
- [ ] Database ownership is clear (no cross-module table access)
- [ ] Public APIs follow the standard format
- [ ] AI capabilities are optional and degrade gracefully
- [ ] Unit tests pass with >80% coverage
- [ ] Integration tests demonstrate core workflows
- [ ] Module can be activated and deactivated without errors
- [ ] No dependencies on other modules (only Core services)
- [ ] All TODO items have linked issues

---

*A module that cannot be explained simply is too complex. A module that depends on another module is not a module; it is a coupled mess. Build modules that work alone.*
