"""Migration Framework for MB Nexus.

Schema versioning, migration tracking, and apply/rollback support.
No business tables are created — only infrastructure tracking.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum

from app.core.exceptions import ConflictError, NotFoundError

logger = logging.getLogger(__name__)


class MigrationStatus(Enum):
    """Migration execution status."""

    PENDING = "pending"
    APPLIED = "applied"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


@dataclass(frozen=True)
class Migration:
    """A schema migration definition."""

    version: str = ""
    name: str = ""
    description: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class MigrationRecord:
    """Record of a migration execution."""

    migration: Migration
    status: MigrationStatus = MigrationStatus.PENDING
    applied_at: datetime | None = None
    rolled_back_at: datetime | None = None
    error: str | None = None
    duration_ms: float = 0.0


class MigrationStep(ABC):
    """Abstract migration step."""

    @abstractmethod
    async def up(self, database: object) -> None:
        """Apply the migration."""

    @abstractmethod
    async def down(self, database: object) -> None:
        """Rollback the migration."""


class NoOpMigrationStep(MigrationStep):
    """A no-op migration step for testing."""

    async def up(self, database: object) -> None:
        pass

    async def down(self, database: object) -> None:
        pass


class MigrationManager:
    """Manages schema migrations.

    Tracks migration history and supports apply/rollback operations.
    No business tables are created — only the migration_history tracking table.

    Example usage::

        mm = MigrationManager()
        mm.register(Migration(version="001", name="init"), NoOpMigrationStep())
        await mm.apply_all()
        assert mm.get_status("001") == MigrationStatus.APPLIED
    """

    def __init__(self) -> None:
        self._migrations: dict[str, Migration] = {}
        self._steps: dict[str, MigrationStep] = {}
        self._records: dict[str, MigrationRecord] = {}
        self._applied_order: list[str] = []

    def register(self, migration: Migration, step: MigrationStep | None = None) -> None:
        """Register a migration.

        Raises:
            ConflictError: If a migration with this version already exists.
        """
        if migration.version in self._migrations:
            raise ConflictError(f"Migration '{migration.version}' already registered")
        self._migrations[migration.version] = migration
        self._steps[migration.version] = step or NoOpMigrationStep()
        self._records[migration.version] = MigrationRecord(migration=migration)
        logger.debug("Registered migration: %s - %s", migration.version, migration.name)

    async def apply(self, version: str) -> MigrationRecord:
        """Apply a single migration.

        Raises:
            NotFoundError: If the migration is not registered.
            ConflictError: If already applied.
        """
        if version not in self._migrations:
            raise NotFoundError(f"Migration '{version}' not found")
        record = self._records[version]
        if record.status == MigrationStatus.APPLIED:
            raise ConflictError(f"Migration '{version}' is already applied")
        step = self._steps[version]
        start = datetime.now(UTC)
        try:
            await step.up(None)
            record.status = MigrationStatus.APPLIED
            record.applied_at = datetime.now(UTC)
            record.duration_ms = (datetime.now(UTC) - start).total_seconds() * 1000
            self._applied_order.append(version)
            logger.info("Migration applied: %s (%.1fms)", version, record.duration_ms)
        except Exception as exc:
            record.status = MigrationStatus.FAILED
            record.error = str(exc)
            logger.exception("Migration failed: %s", version)
            raise
        return record

    async def rollback(self, version: str) -> MigrationRecord:
        """Rollback a single migration.

        Raises:
            NotFoundError: If the migration is not registered.
        """
        if version not in self._migrations:
            raise NotFoundError(f"Migration '{version}' not found")
        record = self._records[version]
        if record.status != MigrationStatus.APPLIED:
            raise ConflictError(f"Migration '{version}' cannot be rolled back (status={record.status.value})")
        step = self._steps[version]
        try:
            await step.down(None)
            record.status = MigrationStatus.ROLLED_BACK
            record.rolled_back_at = datetime.now(UTC)
            if version in self._applied_order:
                self._applied_order.remove(version)
            logger.info("Migration rolled back: %s", version)
        except Exception as exc:
            record.error = str(exc)
            logger.exception("Migration rollback failed: %s", version)
            raise
        return record

    async def apply_all(self) -> int:
        """Apply all pending migrations in version order.

        Returns:
            Number of migrations applied.
        """
        pending = [
            v for v, r in self._records.items()
            if r.status == MigrationStatus.PENDING
        ]
        pending.sort()
        count = 0
        for version in pending:
            await self.apply(version)
            count += 1
        return count

    async def rollback_all(self) -> int:
        """Rollback all applied migrations in reverse order.

        Returns:
            Number of migrations rolled back.
        """
        applied = list(reversed(self._applied_order))
        count = 0
        for version in applied:
            if self._records[version].status == MigrationStatus.APPLIED:
                await self.rollback(version)
                count += 1
        return count

    def get_status(self, version: str) -> MigrationStatus:
        """Get the status of a migration."""
        if version not in self._records:
            raise NotFoundError(f"Migration '{version}' not found")
        return self._records[version].status

    def get_record(self, version: str) -> MigrationRecord:
        """Get the full record of a migration."""
        if version not in self._records:
            raise NotFoundError(f"Migration '{version}' not found")
        return self._records[version]

    def list_migrations(self) -> list[MigrationRecord]:
        """List all registered migrations."""
        return list(self._records.values())

    def get_history(self) -> list[MigrationRecord]:
        """Get migration history (applied and failed)."""
        return [
            r for r in self._records.values()
            if r.status != MigrationStatus.PENDING
        ]

    @property
    def pending_count(self) -> int:
        return sum(1 for r in self._records.values() if r.status == MigrationStatus.PENDING)

    @property
    def applied_count(self) -> int:
        return sum(1 for r in self._records.values() if r.status == MigrationStatus.APPLIED)
