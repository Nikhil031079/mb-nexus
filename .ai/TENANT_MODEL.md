# Tenant Model

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-25

---

## Overview

MB Nexus serves multiple businesses (tenants) through a single platform. Each tenant is an independent business with its own users, data, modules, and configuration. No tenant can see, access, or affect another tenant's data or operations.

This document defines how tenants are created, configured, isolated, and managed.

---

## Single Tenant Mode (Self-Hosted)

When MB Nexus is self-hosted, the business runs its own instance with a single tenant.

### Characteristics

- One database, one tenant (the business that hosts it)
- All modules available by default
- No cross-tenant concerns
- Full control over data and configuration
- No licensing restrictions on features

### Configuration

```env
DEPLOYMENT_MODE=single-tenant
TENANT_ID=default
TENANT_NAME="My Business"
```

Single tenant mode is the simplest deployment. It is the default for Phase 0-3 and remains available indefinitely for businesses that prefer it.

---

## Multi-Tenant Mode (SaaS)

When MB Nexus is deployed as SaaS, multiple businesses share the platform.

### Characteristics

- Multiple tenants per database instance
- Strict data isolation between tenants
- Per-tenant feature activation
- Per-tenant configuration and customization
- Per-tenant billing and usage tracking

### Isolation Levels

| Level | Isolation | Cost | Use Case |
|-------|-----------|------|----------|
| Shared schema | Application-level | Lowest | Default for all tenants |
| Separate schema | Schema-level | Medium | Enterprise tenants |
| Separate database | Database-level | Highest | Compliance-critical tenants |

---

## Tenant Onboarding

### Self-Hosted Onboarding

1. Install MB Nexus (Docker or manual)
2. Run `.\bootstrap.ps1`
3. Access admin interface at `http://localhost/admin`
4. Create owner account
5. Configure business name, timezone, currency
6. Activate modules
7. Begin using the system

### SaaS Onboarding

1. Business signs up at mb-nexus.com
2. Provides: business name, email, industry, size
3. System creates tenant record and default configuration
4. Business receives onboarding email with login credentials
5. Business completes setup wizard:
   - Business profile (name, address, tax ID)
   - User invitations (team members)
   - Module selection (which modules to activate)
   - Configuration (currency, timezone, fiscal year)
6. Business imports existing data (optional)
7. Business begins using the system

### Onboarding Checklist

| Step | Automated | Manual | Required |
|------|-----------|--------|----------|
| Create tenant record | Yes | No | Yes |
| Create admin user | Yes | No | Yes |
| Initialize database schema | Yes | No | Yes |
| Set default configuration | Yes | No | Yes |
| Send welcome email | Yes | No | Yes |
| Business profile completion | No | Yes | Yes |
| User invitations | No | Yes | No |
| Module activation | No | Yes | No |
| Data import | No | Yes | No |
| Training completion | No | Yes | No |

---

## Tenant Configuration

### Global Configuration

Settings that apply to all tenants:

```yaml
platform:
  default_language: en
  supported_languages: [en, es, fr, de]
  default_currency: USD
  supported_currencies: [USD, EUR, GBP, INR]
  max_users_per_tenant: 100
  max_storage_per_tenant: 10GB
  backup_frequency: daily
```

### Per-Tenant Configuration

Settings that each tenant can customize:

```yaml
tenant:
  name: "MB Crunchy"
  industry: "food_service"
  timezone: "Asia/Kolkata"
  currency: INR
  fiscal_year_start: "04-01"  # April 1st (Indian fiscal year)
  date_format: "DD/MM/YYYY"
  modules:
    active: [mb_crunchy, finance, inventory]
    disabled: [hr, crm]
  features:
    ai_assistant: true
    advanced_reporting: true
    api_access: false
  limits:
    max_users: 25
    max_storage: 5GB
    max_api_calls_per_month: 10000
```

### Module Configuration

Each module can have tenant-specific settings:

```yaml
modules:
  mb_crunchy:
    custom_fields:
      invoice:
        - name: "project_code"
          type: "string"
          required: false
    workflows:
      invoice_approval: "auto"  # auto | manual
      low_stock_alert: true
    integrations:
      accounting_software: "tally"
  finance:
    tax_configuration:
      gst_rate: 18
      hsn_codes_enabled: true
    payment_methods:
      - bank_transfer
      - upi
      - cash
```

---

## Tenant Isolation

### Data Isolation

Every database table includes a `tenant_id` column (shared schema model) or belongs to a tenant-specific schema. The Core Layer automatically:

1. Adds `WHERE tenant_id = ?` to all queries
2. Sets `tenant_id` on all inserts
3. Validates `tenant_id` matches the current request context
4. Logs any isolation violations

### API Isolation

Every API request carries the tenant context in the JWT token:

```json
{
    "sub": 123,
    "tenant_id": 456,
    "roles": ["admin"],
    "exp": 1690000000
}
```

The API layer extracts the tenant context and passes it to the Core Layer. Modules never handle tenant context directly; they receive pre-filtered data.

### AI Isolation

- AI models are shared (same model serves all tenants)
- AI prompts include only the requesting tenant's data
- AI conversation history is per-tenant
- AI knowledge base is per-tenant (until Phase 5 cross-tenant learning)
- AI suggestions never reference other tenants

### File Storage Isolation

Files are stored in tenant-scoped directories:

```
storage/
├── tenant_456/
│   ├── invoices/
│   ├── reports/
│   └── uploads/
├── tenant_789/
│   ├── invoices/
│   ├── reports/
│   └── uploads/
```

---

## Module Activation

### Per-Tenant Module Control

Each tenant chooses which modules to activate. Only active modules:

- Have their routes registered
- Publish and subscribe to events
- Accept API requests
- Appear in the user interface
- Consume system resources

### Activation Process

1. Admin navigates to Module Management
2. Admin selects a module to activate
3. System validates:
   - Module is available for the tenant's license tier
   - Required Core services are available
   - Dependencies are satisfied
4. System creates module database tables (if not already present)
5. System registers module routes, events, and permissions
6. Module becomes immediately available

### Deactivation Process

1. Admin selects a module to deactivate
2. System warns about data preservation
3. System marks module as inactive:
   - Routes return 404
   - Events are not published
   - API requests are rejected
   - User interface hides the module
4. Data is preserved; module can be reactivated at any time

### Module Dependencies

Some modules require other modules:

```
finance → (standalone, no dependencies)
inventory → finance (for procurement workflows)
hr → finance (for payroll)
crm → (standalone, no dependencies)
```

Dependencies are declared by the module and enforced during activation.

---

## Licensing Strategy

### License Tiers

| Tier | Price | Users | Modules | Storage | Support |
|------|-------|-------|---------|---------|---------|
| Community | Free | 5 | Core modules | 1GB | Community |
| Business | $49/mo | 25 | All modules | 10GB | Email |
| Enterprise | Custom | Unlimited | All + custom | Unlimited | Priority |

### Core Modules (Free)

- Dashboard
- Basic reporting
- File management
- User management

### Premium Modules (Paid)

- Finance
- Inventory
- CRM
- HR
- Project Management
- Advanced AI

### License Enforcement

- Community tier: enforced by feature flags
- Business tier: enforced by subscription status
- Enterprise tier: enforced by contract terms

### Feature Flags

Modules check the tenant's license tier before activating premium features:

```python
async def check_feature_access(feature: str, tenant: Tenant) -> bool:
    tier = tenant.license_tier
    if feature in TIER_FEATURES[tier]:
        return True
    return False
```

---

## Tenant Lifecycle

### States

```
Created → Active → Suspended → Deleted
              ↓
         Migrating → Active (after migration)
```

| State | Description | API Access |
|-------|-------------|------------|
| Created | Tenant record exists, setup incomplete | Admin only |
| Active | Fully operational | Full access |
| Suspended | Payment overdue or violation | Read-only |
| Migrating | Data migration in progress | Reduced access |
| Deleted | Tenant data scheduled for removal | None |

### Suspension

When a tenant is suspended:
1. All write operations are blocked
2. Read operations continue (data is preserved)
3. Users see a "suspended" notification
4. Admin is notified of suspension reason
5. Reactivation restores full access immediately

### Deletion

When a tenant requests deletion:
1. Tenant is moved to "deleted" state
2. All data is soft-deleted (preserved for 90 days)
3. After 90 days, data is permanently purged
4. Tenant record is anonymized
5. Deletion is logged for audit purposes

### Data Portability

Tenants can export their data at any time:
- Full database export (CSV/JSON)
- Individual module data exports
- File storage download
- AI knowledge base export

---

## Tenant Metrics

Each tenant's usage is tracked for billing, support, and optimization:

| Metric | Tracked | Used For |
|--------|---------|----------|
| Active users | Daily | Billing, capacity planning |
| API calls | Per-minute | Rate limiting, billing |
| Storage used | Real-time | Limits, billing |
| Module usage | Per-module | Feature optimization |
| AI interactions | Per-user | AI optimization, billing |
| Error rates | Real-time | Support, reliability |

---

*Every business that trusts MB Nexus with its data is trusting us with its livelihood. Tenant isolation is not a technical requirement; it is a moral obligation.*
