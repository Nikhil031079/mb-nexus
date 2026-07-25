# Security Guidelines

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-25

---

## Overview

Security is not a feature to be added later. It is a property of the system that must be present from the beginning. Every architectural decision, every API design, and every data flow must consider security implications.

This document defines the security posture of MB Nexus. Implementation details belong in code; this document defines the *what* and *why*.

---

## Authentication Strategy

### Mechanism

JWT (JSON Web Tokens) with refresh token rotation.

| Token Type | Lifetime | Storage | Purpose |
|------------|----------|---------|---------|
| Access token | 15 minutes | Memory (not persistent) | API authentication |
| Refresh token | 7 days | HttpOnly secure cookie | Token renewal |
| Session token | Until logout | Redis | Session management |

### Authentication Flow

1. User provides credentials (email + password)
2. System validates credentials against the database
3. System issues access token (15 min) and refresh token (7 days)
4. Access token is sent in `Authorization: Bearer {token}` header
5. When access token expires, refresh token is used to get a new one
6. Refresh token is rotated on each use (old token is invalidated)

### Password Policy

| Requirement | Rule |
|-------------|------|
| Minimum length | 12 characters |
| Complexity | No specific character requirements (passphrase-friendly) |
| Hashing | bcrypt with cost factor 12 |
| Storage | Only hash stored; plaintext never persisted |
| History | Last 5 passwords cannot be reused |
| Lockout | 5 failed attempts → 15-minute lockout |

### Multi-Factor Authentication

- TOTP (Time-based One-Time Password) supported for all users
- Required for admin accounts
- Backup codes generated on MFA enrollment
- Recovery process requires identity verification

---

## Authorization Strategy

### Model: Role-Based Access Control (RBAC)

| Concept | Description | Example |
|---------|-------------|---------|
| Permission | Granular action on a resource | `invoices.create` |
| Role | Collection of permissions | `accountant` = [invoices.*, payments.*] |
| Assignment | User is assigned roles per tenant | User has `accountant` role in Tenant A |

### Permission Structure

```
{module}.{resource}.{action}

Examples:
  finance.invoices.read
  finance.invoices.create
  inventory.stock.update
  hr.employees.delete
  admin.tenants.manage
```

### Built-in Roles

| Role | Permissions | Scope |
|------|------------|-------|
| `owner` | All permissions | Tenant-wide |
| `admin` | All permissions except tenant deletion | Tenant-wide |
| `manager` | Read all, write within scope | Department-scoped |
| `member` | Read/write within assigned resources | Resource-scoped |
| `viewer` | Read-only access | Tenant-wide |
| `guest` | Limited read access | Specific resources only |

### Permission Enforcement

```python
# Every API endpoint requires explicit permission check
@router.post("/invoices")
async def create_invoice(
    invoice: InvoiceCreate,
    _=Depends(require_permission("finance.invoices.create")),
):
    ...
```

Permissions are checked:
1. At the API layer (middleware)
2. At the service layer (business logic)
3. At the data layer (row-level security)

Defense in depth: no single layer is trusted alone.

---

## Secrets Management

### Principles

1. **No secrets in code** - Environment variables or secrets manager only
2. **No secrets in logs** - Logging filters remove sensitive values
3. **No secrets in git** - `.gitignore` excludes `.env` and secrets files
4. **Secrets are rotated** - Regular rotation schedule for all credentials
5. **Least privilege** - Each service has only the secrets it needs

### Storage

| Environment | Storage | Access |
|-------------|---------|--------|
| Development | `.env` file | Local developer only |
| Production (self-hosted) | Environment variables | Docker/Kubernetes secrets |
| Production (SaaS) | Vault or cloud secrets manager | Role-based access |

### Secrets Inventory

| Secret | Rotation | Access |
|--------|----------|--------|
| Database password | 90 days | Core Layer only |
| JWT signing key | 90 days | Core Layer only |
| API keys (external) | Per provider policy | Module that uses them |
| Encryption keys | Annual | Infrastructure Layer |
| OAuth client secrets | Annual | Authentication service |

### Logging Sanitization

All logging pipelines include sanitization rules:

- Passwords: replaced with `[REDACTED]`
- JWT tokens: replaced with `[REDACTED]`
- API keys: only last 4 characters logged
- Credit card numbers: masked (only last 4 digits)
- Social security numbers: not logged at all

---

## Audit Logging

### What Is Audited

| Event | Logged Data |
|-------|-------------|
| Authentication | User ID, IP, timestamp, success/failure |
| Authorization | User ID, resource, action, permission, result |
| Data modification | User ID, resource, old value, new value, timestamp |
| AI interaction | User ID, prompt hash, response hash, timestamp |
| System events | Event type, severity, affected components |
| Admin actions | Admin ID, action, target, timestamp |

### Audit Log Format

```json
{
    "timestamp": "2026-07-25T10:30:00Z",
    "event_type": "data.modification",
    "user_id": 123,
    "tenant_id": 456,
    "resource": "invoices",
    "resource_id": 789,
    "action": "update",
    "changes": {
        "amount": {"old": 100.00, "new": 150.00}
    },
    "ip_address": "192.168.1.100",
    "user_agent": "Mozilla/5.0...",
    "request_id": "req-abc-def-ghi"
}
```

### Retention

| Log Type | Retention | Storage |
|----------|-----------|---------|
| Authentication logs | 1 year | PostgreSQL |
| Data modification audit | 7 years | PostgreSQL (archived after 1 year) |
| System logs | 30 days | Application logs |
| AI interaction logs | 90 days | PostgreSQL |

### Compliance

Audit logs support:
- SOC 2 Type II requirements
- GDPR data access requests
- Industry-specific compliance (when applicable)
- Internal security reviews

---

## Encryption

### At Rest

| Data Type | Encryption | Key Management |
|-----------|-----------|----------------|
| Database | AES-256 (PostgreSQL TDE) | Infrastructure-managed |
| File uploads | AES-256 | Application-managed keys |
| Backups | AES-256 | Separate backup encryption keys |
| Secrets | AES-256 | Secrets manager |

### In Transit

| Connection | Protocol | Requirement |
|------------|----------|-------------|
| Client → API | HTTPS (TLS 1.3) | Mandatory; HTTP redirects to HTTPS |
| API → Database | TLS 1.2+ | Required for remote connections |
| API → Redis | TLS 1.2+ | Required for remote connections |
| API → AI models | TLS 1.2+ | Required for remote model APIs |
| Inter-service | mTLS | Required in SaaS deployment |

### Key Rotation

- Encryption keys rotated annually
- JWT signing keys rotated quarterly
- Database passwords rotated monthly (SaaS) or quarterly (self-hosted)
- Rotation is automated; manual intervention is the fallback, not the norm

---

## Tenant Isolation

### Data Isolation

See `DATABASE_STRATEGY.md` for the full isolation model. Summary:

- Application-level tenant filtering on every query
- Row-level security (RLS) as a database safety net
- Separate schemas for enterprise tenants
- Separate databases for high-security tenants

### Network Isolation (SaaS)

- Each tenant's requests are processed by the same application code
- Tenant context is extracted from the JWT token
- No tenant can access another tenant's data through any path
- Rate limiting is per-tenant, not global

### AI Isolation

- AI models are shared (no per-tenant models in early phases)
- AI prompts and responses are tenant-scoped
- AI memory is per-tenant; no cross-tenant learning (until Phase 5)
- AI suggestions never expose data from other tenants

---

## Backup Security

### Encryption

- All backups encrypted before leaving the database server
- Encryption keys stored separately from backups
- Key recovery process tested quarterly

### Access Control

- Backup access requires separate credentials from database access
- Backup restoration requires two-person authorization (SaaS)
- Self-hosted: backup access limited to administrators

### Integrity

- Backup checksums computed and verified on creation
- Checksums verified before restoration
- Backup logs retained for 90 days

---

## Disaster Recovery

### Recovery Procedures

| Scenario | Procedure | RTO | RPO |
|----------|-----------|-----|-----|
| Single record deletion | Point-in-time recovery | 15 min | 0 |
| Table corruption | Restore from backup | 1 hour | 6 hours |
| Database failure | Failover to replica | 5 min | 0 |
| Complete data loss | Full restore from backup | 4 hours | 6 hours |
| Security breach | Isolate, investigate, restore | Varies | Varies |

### Communication Plan

1. **Detection** - Automated monitoring detects anomaly
2. **Assessment** - On-call engineer assesses severity
3. **Containment** - Affected systems isolated if necessary
4. **Notification** - Affected tenants notified within 1 hour
5. **Recovery** - Restoration procedures initiated
6. **Post-mortem** - Root cause analysis and prevention measures

### Testing

- Disaster recovery drills quarterly
- Backup restoration tested monthly
- Failover procedures tested annually
- Results documented and reviewed

---

## Vulnerability Management

### Scanning

| Scan Type | Frequency | Scope |
|-----------|-----------|-------|
| Dependency vulnerability scan | Every CI build | All dependencies |
| Static code analysis | Every CI build | All application code |
| Container image scan | Every Docker build | All container images |
| Penetration testing | Annually | Full application |

### Response

| Severity | Response Time | Action |
|----------|---------------|--------|
| Critical | 24 hours | Hotfix deployed immediately |
| High | 72 hours | Fix in next sprint |
| Medium | 1 sprint | Scheduled fix |
| Low | Backlog | Addressed when convenient |

### Responsible Disclosure

- Security vulnerabilities reported to security@mbnexus.com
- Acknowledgement within 48 hours
- Resolution timeline communicated to reporter
- Credit given to reporters (unless anonymous)

---

## Compliance Roadmap

| Phase | Compliance Target | Status |
|-------|-------------------|--------|
| Phase 1 | Basic security (auth, encryption, audit) | Not started |
| Phase 2 | GDPR compliance | Not started |
| Phase 3 | SOC 2 Type II preparation | Not started |
| Phase 6 | SOC 2 Type II certification | Not started |

---

*Security is not a destination; it is a practice. Every day, every commit, every deployment is a security decision.*
