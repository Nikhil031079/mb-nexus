"""Database Manager for MB Nexus.

Orchestrates database providers, connection lifecycle, health checks, and retry logic.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from app.core.database.provider import (
    ConnectionConfig,
    DatabaseProvider,
    DatabaseStatus,
    InMemoryDatabaseProvider,
    QueryResult,
    SQLiteProvider,
)
from app.core.events.bus import Event, EventBus
from app.core.exceptions import DatabaseError

logger = logging.getLogger(__name__)

providers: dict[str, type[DatabaseProvider]] = {
    "sqlite": SQLiteProvider,
    "memory": InMemoryDatabaseProvider,
}


def register_provider(name: str, provider_cls: type[DatabaseProvider]) -> None:
    """Register a custom database provider class."""
    providers[name] = provider_cls


class DatabaseManager:
    """Manages database connections, health checks, and provider lifecycle.

    Example usage::

        db = DatabaseManager()
        db.configure(ConnectionConfig(provider="memory"))
        await db.connect()
        result = await db.execute("CREATE TABLE test (id INTEGER PRIMARY KEY, name TEXT)")
        await db.disconnect()
    """

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self._config = ConnectionConfig()
        self._provider: DatabaseProvider | None = None
        self._event_bus = event_bus
        self._status = DatabaseStatus.DISCONNECTED
        self._connect_time: datetime | None = None
        self._query_count = 0
        self._error_count = 0

    @property
    def status(self) -> DatabaseStatus:
        return self._status

    @property
    def provider(self) -> DatabaseProvider:
        if self._provider is None:
            raise DatabaseError("No database provider configured. Call configure() first.")
        return self._provider

    @property
    def is_connected(self) -> bool:
        return self._status == DatabaseStatus.CONNECTED

    def configure(self, config: ConnectionConfig) -> None:
        """Configure the database manager with a connection config.

        Creates the appropriate provider based on config.provider.
        """
        self._config = config
        provider_cls = providers.get(config.provider)
        if provider_cls is None:
            raise DatabaseError(f"Unknown database provider: {config.provider}")
        self._provider = provider_cls(config)
        logger.info("Database manager configured with provider: %s", config.provider)

    async def connect(self) -> None:
        """Connect to the database with retry logic."""
        self._assert_configured()
        self._status = DatabaseStatus.CONNECTING
        last_error: Exception | None = None

        for attempt in range(1, self._config.retry_attempts + 1):
            try:
                await self._provider.connect()
                self._status = DatabaseStatus.CONNECTED
                self._connect_time = datetime.now(UTC)
                logger.info("Database connected (provider=%s, attempt=%d)", self._provider.name, attempt)
                if self._event_bus:
                    self._event_bus.publish(
                        Event(event_type="database.connected", source="database", data={"provider": self._provider.name})
                    )
                return
            except Exception as exc:
                last_error = exc
                logger.warning("Database connection attempt %d failed: %s", attempt, exc)
                if attempt < self._config.retry_attempts:
                    import asyncio
                    await asyncio.sleep(self._config.retry_delay)

        self._status = DatabaseStatus.ERROR
        raise DatabaseError(f"Failed to connect after {self._config.retry_attempts} attempts: {last_error}")

    async def disconnect(self) -> None:
        """Disconnect from the database."""
        if self._provider is not None and self._status == DatabaseStatus.CONNECTED:
            await self._provider.disconnect()
            self._status = DatabaseStatus.DISCONNECTED
            logger.info("Database disconnected")
            if self._event_bus:
                self._event_bus.publish(Event(event_type="database.disconnected", source="database"))

    async def execute(self, sql: str, params: tuple[object, ...] = ()) -> QueryResult:
        """Execute a SQL statement with optional retry."""
        self._assert_connected()
        try:
            result = await self._execute_with_retry(sql, params)
            self._query_count += 1
            return result
        except Exception:
            self._error_count += 1
            raise

    async def execute_many(self, sql: str, params_list: list[tuple[object, ...]]) -> int:
        """Execute a SQL statement with multiple parameter sets."""
        self._assert_connected()
        try:
            result = await self._provider.execute_many(sql, params_list)
            self._query_count += 1
            return result
        except Exception:
            self._error_count += 1
            raise

    async def fetch_one(self, sql: str, params: tuple[object, ...] = ()) -> dict[str, object] | None:
        """Fetch a single row."""
        self._assert_connected()
        try:
            result = await self._provider.fetch_one(sql, params)
            self._query_count += 1
            return result
        except Exception:
            self._error_count += 1
            raise

    async def fetch_all(self, sql: str, params: tuple[object, ...] = ()) -> list[dict[str, object]]:
        """Fetch all matching rows."""
        self._assert_connected()
        try:
            result = await self._provider.fetch_all(sql, params)
            self._query_count += 1
            return result
        except Exception:
            self._error_count += 1
            raise

    async def begin(self) -> None:
        """Begin a transaction."""
        self._assert_connected()
        await self._provider.begin()

    async def commit(self) -> None:
        """Commit the current transaction."""
        self._assert_connected()
        await self._provider.commit()

    async def rollback(self) -> None:
        """Rollback the current transaction."""
        self._assert_connected()
        await self._provider.rollback()

    async def health_check(self) -> bool:
        """Check database health."""
        if self._provider is None or self._status != DatabaseStatus.CONNECTED:
            return False
        return await self._provider.health_check()

    async def table_exists(self, table_name: str) -> bool:
        """Check if a table exists."""
        self._assert_connected()
        return await self._provider.table_exists(table_name)

    def get_diagnostics(self) -> dict[str, object]:
        """Get database diagnostics."""
        return {
            "status": self._status.value,
            "provider": self._provider.name if self._provider else None,
            "connected_since": self._connect_time.isoformat() if self._connect_time else None,
            "query_count": self._query_count,
            "error_count": self._error_count,
        }

    async def _execute_with_retry(
        self, sql: str, params: tuple[object, ...], retries: int = 1
    ) -> QueryResult:
        try:
            return await self._provider.execute(sql, params)
        except Exception:
            if retries > 0:
                logger.debug("Retrying query after error")
                return await self._execute_with_retry(sql, params, retries - 1)
            raise

    def _assert_configured(self) -> None:
        if self._provider is None:
            raise DatabaseError("No database provider configured. Call configure() first.")

    def _assert_connected(self) -> None:
        if self._status != DatabaseStatus.CONNECTED:
            raise DatabaseError("Database is not connected")
