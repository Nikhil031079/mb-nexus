"""Database Provider Abstraction for MB Nexus.

Provides a provider interface for database engines (SQLite dev, PostgreSQL prod).
All operations are async. The SQLite provider wraps stdlib sqlite3 via asyncio.to_thread.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

from app.core.exceptions import DatabaseError

logger = logging.getLogger(__name__)


class DatabaseStatus(Enum):
    """Database connection status."""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"


@dataclass
class ConnectionConfig:
    """Database connection configuration."""

    provider: str = "sqlite"  # sqlite | postgresql | memory
    dsn: str = ""  # Data source name (path for SQLite, connection string for PG)
    echo: bool = False
    pool_min_size: int = 1
    pool_max_size: int = 10
    connect_timeout: float = 30.0
    retry_attempts: int = 3
    retry_delay: float = 1.0


@dataclass
class QueryResult:
    """Result of a database query."""

    rows: list[dict[str, object]] = field(default_factory=list)
    row_count: int = 0
    last_insert_id: int | None = None


class DatabaseProvider(ABC):
    """Abstract base for database providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name identifier."""

    @abstractmethod
    async def connect(self) -> None:
        """Establish database connection."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Close database connection."""

    @abstractmethod
    async def execute(self, sql: str, params: tuple[object, ...] = ()) -> QueryResult:
        """Execute a SQL statement."""

    @abstractmethod
    async def execute_many(self, sql: str, params_list: list[tuple[object, ...]]) -> int:
        """Execute a SQL statement with multiple parameter sets.

        Returns:
            Number of rows affected.
        """

    @abstractmethod
    async def fetch_one(self, sql: str, params: tuple[object, ...] = ()) -> dict[str, object] | None:
        """Fetch a single row."""

    @abstractmethod
    async def fetch_all(self, sql: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
        """Fetch all matching rows."""

    @abstractmethod
    async def begin(self) -> None:
        """Begin a transaction."""

    @abstractmethod
    async def commit(self) -> None:
        """Commit the current transaction."""

    @abstractmethod
    async def rollback(self) -> None:
        """Rollback the current transaction."""

    @abstractmethod
    async def health_check(self) -> bool:
        """Return True if the connection is healthy."""

    @abstractmethod
    async def table_exists(self, table_name: str) -> bool:
        """Check if a table exists."""


class SQLiteProvider(DatabaseProvider):
    """SQLite database provider using stdlib sqlite3.

    All sync sqlite3 calls are wrapped in asyncio.to_thread for async compatibility.
    """

    def __init__(self, config: ConnectionConfig | None = None) -> None:
        self._config = config or ConnectionConfig(provider="sqlite", dsn=":memory:")
        self._connection: object | None = None  # sqlite3.Connection
        self._status = DatabaseStatus.DISCONNECTED

    @property
    def name(self) -> str:
        return "sqlite"

    @property
    def status(self) -> DatabaseStatus:
        return self._status

    async def connect(self) -> None:
        import sqlite3

        self._status = DatabaseStatus.CONNECTING

        def _connect() -> sqlite3.Connection:
            conn = sqlite3.connect(self._config.dsn, timeout=self._config.connect_timeout)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            return conn

        self._connection = await asyncio.to_thread(_connect)
        self._status = DatabaseStatus.CONNECTED

    async def disconnect(self) -> None:
        if self._connection is not None:
            conn = self._connection

            def _close() -> None:
                conn.close()  # type: ignore[union-attr]

            await asyncio.to_thread(_close)
            self._connection = None
        self._status = DatabaseStatus.DISCONNECTED

    async def execute(self, sql: str, params: tuple[object, ...] = ()) -> QueryResult:
        self._assert_connected()

        def _execute() -> tuple[int, int | None]:
            cursor = self._connection.execute(sql, params)  # type: ignore[union-attr]
            self._connection.commit()  # type: ignore[union-attr]
            return cursor.rowcount, cursor.lastrowid

        row_count, last_id = await asyncio.to_thread(_execute)
        return QueryResult(row_count=row_count, last_insert_id=last_id)

    async def execute_many(self, sql: str, params_list: list[tuple[object, ...]]) -> int:
        self._assert_connected()

        def _executemany() -> int:
            cursor = self._connection.executemany(sql, params_list)  # type: ignore[union-attr]
            self._connection.commit()  # type: ignore[union-attr]
            return cursor.rowcount

        return await asyncio.to_thread(_executemany)

    async def fetch_one(self, sql: str, params: tuple[object, ...] = ()) -> dict[str, object] | None:
        self._assert_connected()

        def _fetch() -> dict[str, object] | None:
            cursor = self._connection.execute(sql, params)  # type: ignore[union-attr]
            row = cursor.fetchone()
            if row is None:
                return None
            return dict(row)

        return await asyncio.to_thread(_fetch)

    async def fetch_all(self, sql: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
        self._assert_connected()

        def _fetch() -> list[dict[str, object]]:
            cursor = self._connection.execute(sql, params)  # type: ignore[union-attr]
            return [dict(row) for row in cursor.fetchall()]

        return await asyncio.to_thread(_fetch)

    async def begin(self) -> None:
        self._assert_connected()

        def _begin() -> None:
            self._connection.execute("BEGIN")  # type: ignore[union-attr]

        await asyncio.to_thread(_begin)

    async def commit(self) -> None:
        self._assert_connected()

        def _commit() -> None:
            self._connection.commit()  # type: ignore[union-attr]

        await asyncio.to_thread(_commit)

    async def rollback(self) -> None:
        self._assert_connected()

        def _rollback() -> None:
            self._connection.rollback()  # type: ignore[union-attr]

        await asyncio.to_thread(_rollback)

    async def health_check(self) -> bool:
        try:
            result = await self.fetch_one("SELECT 1 AS ok")
            return result is not None and result.get("ok") == 1
        except Exception:
            return False

    async def table_exists(self, table_name: str) -> bool:
        result = await self.fetch_one(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,),
        )
        return result is not None

    def _assert_connected(self) -> None:
        if self._connection is None:
            raise DatabaseError("Database is not connected")


class InMemoryDatabaseProvider(DatabaseProvider):
    """In-memory database provider for testing.

    Stores data in dictionaries. Supports basic SQL-like operations
    through a simplified interface.
    """

    def __init__(self, config: ConnectionConfig | None = None) -> None:
        self._tables: dict[str, list[dict[str, object]]] = {}
        self._auto_increment: dict[str, int] = {}
        self._connected = False
        self._in_transaction = False
        self._transaction_tables: dict[str, list[dict[str, object]]] = {}

    @property
    def name(self) -> str:
        return "memory"

    async def connect(self) -> None:
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False
        self._tables.clear()

    async def execute(self, sql: str, params: tuple[object, ...] = ()) -> QueryResult:
        self._assert_connected()
        sql_upper = sql.strip().upper()
        if sql_upper.startswith("CREATE TABLE"):
            return await self._handle_create(sql)
        if sql_upper.startswith("INSERT"):
            return await self._handle_insert(sql, params)
        if sql_upper.startswith("DELETE"):
            return await self._handle_delete(sql, params)
        if sql_upper.startswith("UPDATE"):
            return await self._handle_update(sql, params)
        if "SELECT 1" in sql:
            return QueryResult(rows=[{"ok": 1}], row_count=1)
        if "sqlite_master" in sql.lower():
            return QueryResult(rows=[], row_count=0)
        return QueryResult(row_count=0)

    async def execute_many(self, sql: str, params_list: list[tuple[object, ...]]) -> int:
        count = 0
        for params in params_list:
            result = await self.execute(sql, params)
            count += result.row_count
        return count

    async def fetch_one(self, sql: str, params: tuple[object, ...] = ()) -> dict[str, object] | None:
        result = await self.fetch_all(sql, params)
        return result[0] if result else None

    async def fetch_all(self, sql: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
        self._assert_connected()
        sql_upper = sql.strip().upper()
        if "sqlite_master" in sql.lower():
            table_name = None
            for p in params:
                if isinstance(p, str):
                    table_name = p
            if table_name and table_name in self._tables:
                return [{"name": table_name}]
            return []
        if sql_upper.startswith("SELECT"):
            return await self._handle_select(sql, params)
        return []

    async def begin(self) -> None:
        self._in_transaction = True
        self._transaction_tables = {k: [dict(row) for row in v] for k, v in self._tables.items()}

    async def commit(self) -> None:
        self._in_transaction = False
        self._transaction_tables.clear()

    async def rollback(self) -> None:
        if self._in_transaction:
            self._tables = self._transaction_tables
            self._in_transaction = False
            self._transaction_tables.clear()

    async def health_check(self) -> bool:
        return self._connected

    async def table_exists(self, table_name: str) -> bool:
        return table_name in self._tables

    def _assert_connected(self) -> None:
        if not self._connected:
            raise DatabaseError("Database is not connected")

    async def _handle_create(self, sql: str) -> QueryResult:
        import re
        match = re.search(r"CREATE TABLE\s+(?:IF NOT EXISTS\s+)?(\w+)", sql, re.IGNORECASE)
        if match:
            table = match.group(1)
            if table not in self._tables:
                self._tables[table] = []
                self._auto_increment[table] = 0
        return QueryResult(row_count=0)

    async def _handle_insert(self, sql: str, params: tuple[object, ...]) -> QueryResult:
        import re
        match = re.search(r"INSERT INTO\s+(\w+)\s*\(([^)]+)\)", sql, re.IGNORECASE)
        if not match:
            return QueryResult(row_count=0)
        table = match.group(1)
        columns = [c.strip() for c in match.group(2).split(",")]
        if table not in self._tables:
            self._tables[table] = []
            self._auto_increment[table] = 0
        row: dict[str, object] = {}
        for i, col in enumerate(columns):
            row[col] = params[i] if i < len(params) else None
        if "id" not in row or row["id"] is None:
            self._auto_increment[table] = self._auto_increment.get(table, 0) + 1
            row["id"] = self._auto_increment[table]
        self._tables[table].append(row)
        return QueryResult(row_count=1, last_insert_id=row.get("id") if isinstance(row.get("id"), int) else None)

    async def _handle_select(self, sql: str, params: tuple[object, ...]) -> list[dict[str, object]]:
        import re
        match = re.search(r"FROM\s+(\w+)", sql, re.IGNORECASE)
        if not match:
            return []
        table = match.group(1)
        if table not in self._tables:
            return []
        rows = list(self._tables[table])
        where_match = re.search(r"WHERE\s+(.+?)(?:\s+ORDER|\s+LIMIT|$)", sql, re.IGNORECASE)
        if where_match:
            where_clause = where_match.group(1)
            col_match = re.match(r"(\w+)\s*=\s*\?", where_clause.strip())
            if col_match:
                col = col_match.group(1)
                if params:
                    rows = [r for r in rows if r.get(col) == params[0]]
        limit_match = re.search(r"LIMIT\s+(\d+)", sql, re.IGNORECASE)
        if limit_match:
            rows = rows[: int(limit_match.group(1))]
        return rows

    async def _handle_delete(self, sql: str, params: tuple[object, ...]) -> QueryResult:
        import re
        match = re.search(r"DELETE FROM\s+(\w+)\s+WHERE\s+(\w+)\s*=\s*\?", sql, re.IGNORECASE)
        if not match or not params:
            return QueryResult(row_count=0)
        table = match.group(1)
        col = match.group(2)
        if table not in self._tables:
            return QueryResult(row_count=0)
        before = len(self._tables[table])
        self._tables[table] = [r for r in self._tables[table] if r.get(col) != params[0]]
        return QueryResult(row_count=before - len(self._tables[table]))

    async def _handle_update(self, sql: str, params: tuple[object, ...]) -> QueryResult:
        import re
        match = re.search(
            r"UPDATE\s+(\w+)\s+SET\s+(.+?)\s+WHERE\s+(\w+)\s*=\s*\?", sql, re.IGNORECASE
        )
        if not match:
            return QueryResult(row_count=0)
        table = match.group(1)
        set_clause = match.group(2)
        where_col = match.group(3)
        if table not in self._tables:
            return QueryResult(row_count=0)
        set_cols = [s.strip().split("=")[0].strip() for s in set_clause.split(",")]
        where_val = params[-1] if params else None
        set_vals = params[: len(set_cols)]
        count = 0
        for row in self._tables[table]:
            if row.get(where_col) == where_val:
                for i, col in enumerate(set_cols):
                    if i < len(set_vals):
                        row[col] = set_vals[i]
                count += 1
        return QueryResult(row_count=count)
