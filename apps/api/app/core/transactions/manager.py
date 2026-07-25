"""Transaction Management for MB Nexus.

UnitOfWork pattern and TransactionManager with retry and isolation support.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class IsolationLevel(Enum):
    """Transaction isolation levels."""

    READ_UNCOMMITTED = "read_uncommitted"
    READ_COMMITTED = "read_committed"
    REPEATABLE_READ = "repeatable_read"
    SERIALIZABLE = "serializable"


class TransactionStatus(Enum):
    """Transaction lifecycle status."""

    PENDING = "pending"
    ACTIVE = "active"
    COMMITTED = "committed"
    ROLLED_BACK = "rolled_back"
    FAILED = "failed"


@dataclass
class TransactionEntry:
    """Tracks a single transaction."""

    transaction_id: str = ""
    status: TransactionStatus = TransactionStatus.PENDING
    isolation_level: IsolationLevel = IsolationLevel.READ_COMMITTED
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    ended_at: datetime | None = None
    error: str | None = None
    operations_count: int = 0


class UnitOfWork(ABC):
    """Abstract Unit of Work.

    Coordinates repository access and transaction lifecycle.
    """

    @abstractmethod
    async def begin(self) -> None:
        """Begin the unit of work."""

    @abstractmethod
    async def commit(self) -> None:
        """Commit all changes."""

    @abstractmethod
    async def rollback(self) -> None:
        """Rollback all changes."""

    @abstractmethod
    async def flush(self) -> None:
        """Flush pending changes without committing."""

    @property
    @abstractmethod
    def is_active(self) -> bool:
        """Check if the unit of work is active."""


class InMemoryUnitOfWork(UnitOfWork):
    """In-memory Unit of Work for testing.

    Tracks operations and supports commit/rollback semantics.
    """

    def __init__(self) -> None:
        self._active = False
        self._pending_ops: list[tuple[str, Any]] = []
        self._committed_ops: list[tuple[str, Any]] = []
        self._rolled_back = False

    @property
    def is_active(self) -> bool:
        return self._active

    async def begin(self) -> None:
        self._active = True
        self._pending_ops.clear()
        self._rolled_back = False
        logger.debug("UnitOfWork begun")

    async def commit(self) -> None:
        if not self._active:
            return
        self._committed_ops.extend(self._pending_ops)
        self._pending_ops.clear()
        self._active = False
        logger.debug("UnitOfWork committed (%d operations)", len(self._committed_ops))

    async def rollback(self) -> None:
        if not self._active:
            return
        self._pending_ops.clear()
        self._active = False
        self._rolled_back = True
        logger.debug("UnitOfWork rolled back")

    async def flush(self) -> None:
        pass

    def register_pending(self, operation: str, data: Any = None) -> None:
        """Register a pending operation."""
        self._pending_ops.append((operation, data))

    def get_committed(self) -> list[tuple[str, Any]]:
        return list(self._committed_ops)

    @property
    def was_rolled_back(self) -> bool:
        return self._rolled_back


class TransactionManager:
    """Manages transactions with retry and isolation support.

    Example usage::

        tm = TransactionManager()
        entry = tm.begin_transaction()
        await tm.commit_transaction(entry.transaction_id)
    """

    def __init__(self, max_retries: int = 3, default_isolation: IsolationLevel = IsolationLevel.READ_COMMITTED) -> None:
        self._transactions: dict[str, TransactionEntry] = {}
        self._max_retries = max_retries
        self._default_isolation = default_isolation
        self._counter = 0

    def begin_transaction(
        self,
        isolation_level: IsolationLevel | None = None,
    ) -> TransactionEntry:
        """Begin a new transaction.

        Returns:
            The TransactionEntry tracking this transaction.
        """
        self._counter += 1
        entry = TransactionEntry(
            transaction_id=f"tx_{self._counter}",
            status=TransactionStatus.ACTIVE,
            isolation_level=isolation_level or self._default_isolation,
        )
        self._transactions[entry.transaction_id] = entry
        logger.debug("Transaction started: %s", entry.transaction_id)
        return entry

    def commit_transaction(self, transaction_id: str) -> TransactionEntry:
        """Mark a transaction as committed.

        Raises:
            ValueError: If the transaction does not exist or is not active.
        """
        entry = self._get_transaction(transaction_id)
        if entry.status != TransactionStatus.ACTIVE:
            raise ValueError(f"Transaction {transaction_id} is not active (status={entry.status.value})")
        entry.status = TransactionStatus.COMMITTED
        entry.ended_at = datetime.now(UTC)
        logger.debug("Transaction committed: %s", transaction_id)
        return entry

    def rollback_transaction(self, transaction_id: str) -> TransactionEntry:
        """Mark a transaction as rolled back."""
        entry = self._get_transaction(transaction_id)
        if entry.status not in (TransactionStatus.ACTIVE, TransactionStatus.FAILED):
            raise ValueError(f"Transaction {transaction_id} cannot be rolled back (status={entry.status.value})")
        entry.status = TransactionStatus.ROLLED_BACK
        entry.ended_at = datetime.now(UTC)
        logger.debug("Transaction rolled back: %s", transaction_id)
        return entry

    def fail_transaction(self, transaction_id: str, error: str = "") -> TransactionEntry:
        """Mark a transaction as failed."""
        entry = self._get_transaction(transaction_id)
        entry.status = TransactionStatus.FAILED
        entry.error = error
        entry.ended_at = datetime.now(UTC)
        return entry

    def get_transaction(self, transaction_id: str) -> TransactionEntry:
        """Get a transaction entry by ID."""
        return self._get_transaction(transaction_id)

    def list_transactions(self, status: TransactionStatus | None = None) -> list[TransactionEntry]:
        """List transactions, optionally filtered by status."""
        entries = list(self._transactions.values())
        if status is not None:
            entries = [e for e in entries if e.status == status]
        return entries

    @property
    def active_count(self) -> int:
        return sum(1 for e in self._transactions.values() if e.status == TransactionStatus.ACTIVE)

    def _get_transaction(self, transaction_id: str) -> TransactionEntry:
        if transaction_id not in self._transactions:
            raise ValueError(f"Transaction '{transaction_id}' not found")
        return self._transactions[transaction_id]
