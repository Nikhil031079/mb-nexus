"""Tests for Transaction Management."""

from __future__ import annotations

import pytest

from app.core.transactions.manager import (
    InMemoryUnitOfWork,
    IsolationLevel,
    TransactionManager,
    TransactionStatus,
)


class TestInMemoryUnitOfWork:
    @pytest.mark.asyncio
    async def test_begin_commit(self) -> None:
        uow = InMemoryUnitOfWork()
        await uow.begin()
        assert uow.is_active
        uow.register_pending("insert", {"table": "t"})
        await uow.commit()
        assert not uow.is_active
        assert len(uow.get_committed()) == 1

    @pytest.mark.asyncio
    async def test_rollback(self) -> None:
        uow = InMemoryUnitOfWork()
        await uow.begin()
        uow.register_pending("insert", {})
        await uow.rollback()
        assert not uow.is_active
        assert uow.was_rolled_back
        assert len(uow.get_committed()) == 0

    @pytest.mark.asyncio
    async def test_flush(self) -> None:
        uow = InMemoryUnitOfWork()
        await uow.begin()
        await uow.flush()
        assert uow.is_active


class TestTransactionManager:
    def test_begin_and_commit(self) -> None:
        tm = TransactionManager()
        entry = tm.begin_transaction()
        assert entry.status == TransactionStatus.ACTIVE
        committed = tm.commit_transaction(entry.transaction_id)
        assert committed.status == TransactionStatus.COMMITTED

    def test_begin_with_isolation(self) -> None:
        tm = TransactionManager()
        entry = tm.begin_transaction(isolation_level=IsolationLevel.SERIALIZABLE)
        assert entry.isolation_level == IsolationLevel.SERIALIZABLE
        tm.commit_transaction(entry.transaction_id)

    def test_rollback(self) -> None:
        tm = TransactionManager()
        entry = tm.begin_transaction()
        rolled = tm.rollback_transaction(entry.transaction_id)
        assert rolled.status == TransactionStatus.ROLLED_BACK

    def test_fail_transaction(self) -> None:
        tm = TransactionManager()
        entry = tm.begin_transaction()
        failed = tm.fail_transaction(entry.transaction_id, error="boom")
        assert failed.status == TransactionStatus.FAILED
        assert failed.error == "boom"

    def test_get_transaction(self) -> None:
        tm = TransactionManager()
        entry = tm.begin_transaction()
        found = tm.get_transaction(entry.transaction_id)
        assert found.transaction_id == entry.transaction_id

    def test_get_nonexistent_transaction(self) -> None:
        tm = TransactionManager()
        with pytest.raises(ValueError, match="not found"):
            tm.get_transaction("nope")

    def test_commit_nonexistent_raises(self) -> None:
        tm = TransactionManager()
        with pytest.raises(ValueError):
            tm.commit_transaction("nope")

    def test_list_transactions(self) -> None:
        tm = TransactionManager()
        e1 = tm.begin_transaction()
        tm.begin_transaction()
        tm.commit_transaction(e1.transaction_id)
        all_tx = tm.list_transactions()
        assert len(all_tx) == 2
        active = tm.list_transactions(status=TransactionStatus.ACTIVE)
        assert len(active) == 1

    def test_active_count(self) -> None:
        tm = TransactionManager()
        assert tm.active_count == 0
        e1 = tm.begin_transaction()
        assert tm.active_count == 1
        tm.commit_transaction(e1.transaction_id)
        assert tm.active_count == 0

    def test_commit_already_committed_raises(self) -> None:
        tm = TransactionManager()
        entry = tm.begin_transaction()
        tm.commit_transaction(entry.transaction_id)
        with pytest.raises(ValueError, match="not active"):
            tm.commit_transaction(entry.transaction_id)
