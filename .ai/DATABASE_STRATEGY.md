# Database Strategy

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-25

---

## Overview

This document defines the database architecture for MB Nexus. It describes *how* data is organized, isolated, migrated, and scaled. It does not contain SQL implementations; those belong in the code.

---

## Multi-Tenant Architecture

### Tenant Isolation Model

MB Nexus supports two isolation models, selectable per deployment:

#### Model A: Shared Schema (Default for Self-Hosted)

All tenants share the same database and the same tables. Tenant isolation is enforced at the application level through a `tenant_id` column on every table.

```
Database: mb_nexus
├── invoices (all tenants)
│   ├── id
│   ├── tenant_id  ← isolation column
│   ├── amount
│   └── ...
├── customers (all tenants)
│   ├── id
│   ├── tenant_id  ← isolation column
│   └── ...
```

**Why this is the default:** It is simpler to manage, cheaper to operate, and sufficient for most small to medium deployments. The application layer enforces isolation, which is tested as rigorously as any other security boundary.

#### Model B: Separate Schemas (For SaaS and Enterprise)

Each tenant gets its own PostgreSQL schema within the same database. Tables are not shared; they are duplicated per tenant.

```
Database: mb_nexus
├── tenant_abc/
│   ├── invoices
│   ├── customers
│   └── ...
├── tenant_def/
│   ├── invoices
│   ├── customers
│   └── ...
```

**When to use this:** When a tenant requires stronger data isolation guarantees, when regulatory compliance demands physical separation, or when tenant data volumes justify the overhead.

#### Model C: Separate Databases (For High-Security Tenants)

Each tenant gets its own PostgreSQL database. Maximum isolation at the cost of operational complexity.

**When to use this:** Enterprise customers with strict compliance requirements (healthcare, finance, government). This is a premium offering, not the default.

### Isolation Enforcement

Regardless of the model, isolation is enforced at three levels:

1. **Application Layer** - Every query includes a tenant filter. The Core Layer enforces this automatically.
2. **Database Layer** - Row-level security (RLS) policies provide a database-level safety net.
3. **Infrastructure Layer** - Separate databases provide physical isolation when required.

No single layer is trusted alone. Defense in depth is not optional.

---

## Migration Strategy

### Framework

Migrations use Alembic (the SQLAlchemy migration tool). Every model change has a migration script.

### Migration Rules

1. **Forward-only in production** - Migrations only go forward. Rollback is handled through backup restoration, not reverse migrations. (Exception: migrations that can be safely reversed without data loss.)

2. **Backward-compatible** - Every migration must be backward-compatible with the previous application version. This allows zero-downtime deployments where the old code and new code run simultaneously during rollout.

3. **Tested on production-like data** - Migrations are tested against a copy of production data before being applied to production.

4. **Versioned** - Every migration has a version number, timestamp, and description.

5. **Logged** - Migration execution is logged with duration, rows affected, and any errors.

### Migration Naming Convention

```
{timestamp}_{description}.py

Examples:
20260725_001_create_invoices_table.py
20260725_002_add_customer_email_index.py
20260725_003_add_invoice_status_column.py
```

### Zero-Downtime Migrations

For production deployments, migrations must support zero-downtime releases:

1. **Add column** - Add the column with a default value. Existing rows get the default.
2. **Backfill data** - Run a background job to populate the new column from existing data.
3. **Deploy code** - Deploy code that reads from both old and new columns.
4. **Switch over** - Once backfill is complete, deploy code that writes to the new column.
5. **Clean up** - Remove the old column in a future release.

This multi-release approach ensures that at no point does the running code reference a column that does not exist.

---

## Backup Strategy

### Automated Backups

| Backup Type | Frequency | Retention | Purpose |
|-------------|-----------|-----------|---------|
| Full backup | Daily at 02:00 UTC | 30 days | Complete system restore |
| Incremental backup | Every 6 hours | 7 days | Point-in-time recovery |
| WAL archiving | Continuous | 7 days | Fine-grained recovery |
| Schema export | Weekly | 90 days | Schema documentation |

### Backup Storage

- Backups are stored in a separate location from the database
- Backups are encrypted at rest (AES-256)
- Backups are tested monthly by restoring to a test environment
- Self-hosted deployments back up to their own storage; SaaS backups to cloud storage

### Recovery Procedures

| Scenario | Procedure | RTO | RPO |
|----------|-----------|-----|-----|
| Accidental data deletion | Point-in-time recovery from WAL | 15 min | 0 (lossless) |
| Database corruption | Full restore from latest backup | 1 hour | 6 hours |
| Disk failure | Restore to new disk from backup | 2 hours | 6 hours |
| Complete disaster | Restore to new server from backup | 4 hours | 6 hours |

**RTO** = Recovery Time Objective (how fast must we recover)
**RPO** = Recovery Point Objective (how much data can we afford to lose)

### Backup Verification

- Automated backup restoration test runs weekly
- Backup integrity checksums verified daily
- Backup logs retained for 90 days
- Monthly manual restoration drill (human-initiated)

---

## Versioning

### Database Version

The database has a version number that tracks schema state:

```
Schema Version: 3
Migration: 20260725_003_add_invoice_status_column.py
Applied: 2026-07-25 10:30:00 UTC
```

This version is:
- Stored in an `alembic_version` table
- Checked on application startup
- Reported in health check responses
- Used to detect version mismatches between code and database

### Version Compatibility

- The application must be compatible with the current database version and one version behind
- If the application detects a newer database version, it refuses to start (prevents running old code against new schema)
- If the application detects a database older than one version behind, it refuses to start (forces migration before running new code)

---

## Future Scaling

### Horizontal Scaling

When the database becomes a bottleneck:

1. **Read replicas** - Add read replicas for read-heavy workloads (reporting, dashboards)
2. **Connection pooling** - Use PgBouncer for efficient connection management
3. **Caching layer** - Redis caches for frequently accessed, rarely changed data
4. **Table partitioning** - Partition large tables by tenant or time range
5. **Sharding** - Split data across multiple databases by tenant (last resort)

### Vertical Scaling

Before horizontal scaling, consider:

1. **Query optimization** - Indexes, query plans, N+1 detection
2. **Connection optimization** - Pool size, timeout settings
3. **Storage optimization** - SSD, increased memory, dedicated instance
4. **Configuration tuning** - PostgreSQL configuration for the workload

### Scaling Triggers

| Metric | Threshold | Action |
|--------|-----------|--------|
| Query latency (p95) | > 100ms | Investigate and optimize |
| Connection count | > 80% of max | Add connection pooling |
| Disk usage | > 70% | Add storage or archive old data |
| CPU usage | > 70% sustained | Upgrade instance or add replicas |
| Replication lag | > 5 seconds | Investigate and optimize |

---

## Data Retention

### Policy

| Data Type | Retention | Reason |
|-----------|-----------|--------|
| Active business data | Indefinite | Business needs |
| Audit logs | 7 years | Regulatory compliance |
| Soft-deleted data | 90 days | Recovery window |
| Temporary files | 7 days | Disk space management |
| API logs | 30 days | Debugging and security |
| AI conversation history | Configurable per tenant | Privacy preference |

### Soft Deletion

All business data uses soft deletion (tombstone pattern):

```python
class SoftDeletable:
    is_deleted: bool = Column(Boolean, default=False)
    deleted_at: DateTime = Column(DateTime, nullable=True)
    deleted_by: int = Column(Integer, nullable=True)
```

Soft-deleted data is:
- Invisible to normal queries (filtered by default)
- Restorable within the retention period
- Permanently purged after the retention period
- Excluded from exports and reports

---

## Module Database Isolation

### Rule: No Cross-Module Queries

Modules never JOIN across module boundaries. If Module A needs data from Module B:

1. Module A subscribes to Module B's events
2. Module A caches the relevant data locally
3. Module A queries its own cache, not Module B's tables

**Why:** Cross-module queries create tight coupling. If Module B changes its schema, Module A breaks. Event-based communication keeps modules independent.

### Rule: No Cross-Module Foreign Keys

Foreign keys reference only within the same module. Cross-module references use application-level validation:

```python
# Good: Module A references customer_id by value
customer_id = Column(Integer, nullable=False)  # Validated in service layer

# Bad: Module A creates a foreign key to Module B's table
customer_id = ForeignKey("customers.id")  # Violation of module isolation
```

### Data Sharing Pattern

When modules need to share data:

1. Module B publishes an event with the relevant data
2. Module A receives the event and stores a local copy
3. Module A's local copy is updated whenever Module B publishes updates
4. Module A's local copy is the source of truth for Module A's queries

This pattern:
- Keeps modules decoupled
- Allows each module to evolve independently
- Provides data consistency through events
- Avoids performance degradation from cross-module queries

---

*The database is the foundation of trust. If data is lost, corrupted, or leaked, trust is destroyed. Protect data like the business depends on it, because it does.*
