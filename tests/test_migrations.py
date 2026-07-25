"""Tests for Migration Framework."""

from __future__ import annotations

import pytest

from app.core.exceptions import ConflictError, NotFoundError
from app.core.migrations.manager import (
    Migration,
    MigrationManager,
    MigrationStatus,
)


class TestMigrationManager:
    def test_register(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="init"))
        assert mm.pending_count == 1

    def test_register_duplicate(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="init"))
        with pytest.raises(ConflictError):
            mm.register(Migration(version="001", name="init2"))

    @pytest.mark.asyncio
    async def test_apply(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="init"))
        record = await mm.apply("001")
        assert record.status == MigrationStatus.APPLIED
        assert record.applied_at is not None

    @pytest.mark.asyncio
    async def test_apply_nonexistent(self) -> None:
        mm = MigrationManager()
        with pytest.raises(NotFoundError):
            await mm.apply("999")

    @pytest.mark.asyncio
    async def test_apply_already_applied(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="init"))
        await mm.apply("001")
        with pytest.raises(ConflictError):
            await mm.apply("001")

    @pytest.mark.asyncio
    async def test_rollback(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="init"))
        await mm.apply("001")
        record = await mm.rollback("001")
        assert record.status == MigrationStatus.ROLLED_BACK

    @pytest.mark.asyncio
    async def test_rollback_not_applied(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="init"))
        with pytest.raises(ConflictError):
            await mm.rollback("001")

    @pytest.mark.asyncio
    async def test_apply_all(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="first"))
        mm.register(Migration(version="002", name="second"))
        count = await mm.apply_all()
        assert count == 2
        assert mm.applied_count == 2

    @pytest.mark.asyncio
    async def test_rollback_all(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="first"))
        mm.register(Migration(version="002", name="second"))
        await mm.apply_all()
        count = await mm.rollback_all()
        assert count == 2
        assert mm.applied_count == 0

    def test_get_status(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="init"))
        assert mm.get_status("001") == MigrationStatus.PENDING

    def test_get_status_nonexistent(self) -> None:
        mm = MigrationManager()
        with pytest.raises(NotFoundError):
            mm.get_status("999")

    def test_list_migrations(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="first"))
        mm.register(Migration(version="002", name="second"))
        assert len(mm.list_migrations()) == 2

    def test_get_history(self) -> None:
        mm = MigrationManager()
        mm.register(Migration(version="001", name="first"))
        history = mm.get_history()
        assert len(history) == 0
