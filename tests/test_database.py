"""Tests for Database Manager and Providers."""

from __future__ import annotations

import pytest

from app.core.database.manager import DatabaseManager
from app.core.database.provider import (
    ConnectionConfig,
    DatabaseStatus,
    InMemoryDatabaseProvider,
    SQLiteProvider,
)
from app.core.exceptions import DatabaseError


class TestInMemoryDatabaseProvider:
    @pytest.mark.asyncio
    async def test_connect_disconnect(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        assert db.name == "memory"
        await db.disconnect()

    @pytest.mark.asyncio
    async def test_execute_create_table(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        result = await db.execute("CREATE TABLE test (id INTEGER PRIMARY KEY, name TEXT)")
        assert result.row_count == 0
        assert await db.table_exists("test")

    @pytest.mark.asyncio
    async def test_insert_and_select(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        await db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")
        await db.execute("INSERT INTO users (id, name) VALUES (?, ?)", (1, "Alice"))
        rows = await db.fetch_all("SELECT * FROM users WHERE id = ?", (1,))
        assert len(rows) == 1
        assert rows[0]["name"] == "Alice"

    @pytest.mark.asyncio
    async def test_fetch_one(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        await db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        await db.execute("INSERT INTO t (id, v) VALUES (?, ?)", (1, "x"))
        row = await db.fetch_one("SELECT * FROM t WHERE id = ?", (1,))
        assert row is not None
        assert row["v"] == "x"

    @pytest.mark.asyncio
    async def test_fetch_one_empty(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        await db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
        row = await db.fetch_one("SELECT * FROM t WHERE id = ?", (999,))
        assert row is None

    @pytest.mark.asyncio
    async def test_health_check(self) -> None:
        db = InMemoryDatabaseProvider()
        assert not await db.health_check()
        await db.connect()
        assert await db.health_check()

    @pytest.mark.asyncio
    async def test_not_connected_raises(self) -> None:
        db = InMemoryDatabaseProvider()
        with pytest.raises(DatabaseError):
            await db.execute("SELECT 1")

    @pytest.mark.asyncio
    async def test_table_exists(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        assert not await db.table_exists("nope")
        await db.execute("CREATE TABLE exists_test (id INTEGER)")
        assert await db.table_exists("exists_test")

    @pytest.mark.asyncio
    async def test_delete(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        await db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        await db.execute("INSERT INTO t (id, v) VALUES (?, ?)", (1, "x"))
        result = await db.execute("DELETE FROM t WHERE id = ?", (1,))
        assert result.row_count == 1

    @pytest.mark.asyncio
    async def test_update(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        await db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        await db.execute("INSERT INTO t (id, v) VALUES (?, ?)", (1, "old"))
        await db.execute("UPDATE t SET v = ? WHERE id = ?", ("new", 1))
        row = await db.fetch_one("SELECT * FROM t WHERE id = ?", (1,))
        assert row is not None
        assert row["v"] == "new"

    @pytest.mark.asyncio
    async def test_transaction_commit(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        await db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        await db.begin()
        await db.execute("INSERT INTO t (id, v) VALUES (?, ?)", (1, "x"))
        await db.commit()
        rows = await db.fetch_all("SELECT * FROM t")
        assert len(rows) == 1

    @pytest.mark.asyncio
    async def test_transaction_rollback(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        await db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        await db.begin()
        await db.execute("INSERT INTO t (id, v) VALUES (?, ?)", (1, "x"))
        await db.rollback()
        rows = await db.fetch_all("SELECT * FROM t")
        assert len(rows) == 0

    @pytest.mark.asyncio
    async def test_select_from_empty(self) -> None:
        db = InMemoryDatabaseProvider()
        await db.connect()
        await db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
        rows = await db.fetch_all("SELECT * FROM t")
        assert rows == []


class TestSQLiteProvider:
    @pytest.mark.asyncio
    async def test_connect_in_memory(self) -> None:
        db = SQLiteProvider(ConnectionConfig(provider="sqlite", dsn=":memory:"))
        await db.connect()
        assert db.status == DatabaseStatus.CONNECTED
        await db.disconnect()

    @pytest.mark.asyncio
    async def test_health_check(self) -> None:
        db = SQLiteProvider(ConnectionConfig(provider="sqlite", dsn=":memory:"))
        await db.connect()
        assert await db.health_check()
        await db.disconnect()

    @pytest.mark.asyncio
    async def test_execute_and_fetch(self) -> None:
        db = SQLiteProvider(ConnectionConfig(provider="sqlite", dsn=":memory:"))
        await db.connect()
        await db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT)")
        await db.execute("INSERT INTO t (id, name) VALUES (?, ?)", (1, "test"))
        row = await db.fetch_one("SELECT * FROM t WHERE id = ?", (1,))
        assert row is not None
        assert row["name"] == "test"
        await db.disconnect()

    @pytest.mark.asyncio
    async def test_table_exists(self) -> None:
        db = SQLiteProvider(ConnectionConfig(provider="sqlite", dsn=":memory:"))
        await db.connect()
        assert not await db.table_exists("nope")
        await db.execute("CREATE TABLE test (id INTEGER)")
        assert await db.table_exists("test")
        await db.disconnect()

    @pytest.mark.asyncio
    async def test_not_connected_raises(self) -> None:
        db = SQLiteProvider()
        with pytest.raises(DatabaseError):
            await db.execute("SELECT 1")


class TestDatabaseManager:
    @pytest.mark.asyncio
    async def test_configure_and_connect(self) -> None:
        mgr = DatabaseManager()
        mgr.configure(ConnectionConfig(provider="memory"))
        await mgr.connect()
        assert mgr.is_connected
        assert mgr.status == DatabaseStatus.CONNECTED
        await mgr.disconnect()

    @pytest.mark.asyncio
    async def test_not_configured_raises(self) -> None:
        mgr = DatabaseManager()
        with pytest.raises(DatabaseError, match="No database provider"):
            await mgr.connect()

    @pytest.mark.asyncio
    async def test_unknown_provider_raises(self) -> None:
        mgr = DatabaseManager()
        with pytest.raises(DatabaseError, match="Unknown"):
            mgr.configure(ConnectionConfig(provider="nope"))

    @pytest.mark.asyncio
    async def test_execute_and_fetch(self) -> None:
        mgr = DatabaseManager()
        mgr.configure(ConnectionConfig(provider="memory"))
        await mgr.connect()
        await mgr.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT)")
        await mgr.execute("INSERT INTO t (id, name) VALUES (?, ?)", (1, "test"))
        row = await mgr.fetch_one("SELECT * FROM t WHERE id = ?", (1,))
        assert row is not None
        assert row["name"] == "test"
        await mgr.disconnect()

    @pytest.mark.asyncio
    async def test_health_check(self) -> None:
        mgr = DatabaseManager()
        mgr.configure(ConnectionConfig(provider="memory"))
        await mgr.connect()
        assert await mgr.health_check()
        await mgr.disconnect()

    @pytest.mark.asyncio
    async def test_diagnostics(self) -> None:
        mgr = DatabaseManager()
        mgr.configure(ConnectionConfig(provider="memory"))
        await mgr.connect()
        diag = mgr.get_diagnostics()
        assert diag["status"] == "connected"
        assert diag["provider"] == "memory"
        await mgr.disconnect()

    @pytest.mark.asyncio
    async def test_table_exists(self) -> None:
        mgr = DatabaseManager()
        mgr.configure(ConnectionConfig(provider="memory"))
        await mgr.connect()
        assert not await mgr.table_exists("test")
        await mgr.execute("CREATE TABLE test (id INTEGER)")
        assert await mgr.table_exists("test")
        await mgr.disconnect()

    @pytest.mark.asyncio
    async def test_transaction_commit_rollback(self) -> None:
        mgr = DatabaseManager()
        mgr.configure(ConnectionConfig(provider="memory"))
        await mgr.connect()
        await mgr.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
        await mgr.begin()
        await mgr.execute("INSERT INTO t (id, v) VALUES (?, ?)", (1, "x"))
        await mgr.commit()
        rows = await mgr.fetch_all("SELECT * FROM t")
        assert len(rows) == 1
        await mgr.disconnect()
