"""Intent repository for MB Nexus.

In-memory repository following the existing Repository pattern.
Persistence will be added with PostgreSQL in a future sprint.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.intent.enums import IntentStatus
from app.core.intent.exceptions import IntentNotFoundError
from app.core.intent.models import Intent
from app.core.repositories.base import PageRequest, PageResult


class IntentRepository:
    """Repository for Intent entities.

    In-memory storage using intent_id as the primary key.
    """

    def __init__(self) -> None:
        self._intents: dict[str, Intent] = {}

    async def get_by_id(self, intent_id: str) -> Intent | None:
        """Get an Intent by ID."""
        return self._intents.get(intent_id)

    async def get_by_id_required(self, intent_id: str) -> Intent:
        """Get an Intent by ID, raising IntentNotFoundError if not found."""
        intent = await self.get_by_id(intent_id)
        if intent is None:
            raise IntentNotFoundError(f"Intent '{intent_id}' not found")
        return intent

    async def add(self, intent: Intent) -> Intent:
        """Add a new Intent."""
        self._intents[intent.intent_id] = intent
        return intent

    async def update(self, intent: Intent) -> Intent:
        """Update an existing Intent."""
        self._intents[intent.intent_id] = intent
        return intent

    async def update_status(self, intent_id: str, status: IntentStatus) -> Intent:
        """Update only the status of an Intent.

        Creates a new frozen Intent with the updated status and
        updated_at timestamp.

        Args:
            intent_id: The Intent identifier.
            status: The new status.

        Returns:
            The updated Intent.

        Raises:
            IntentNotFoundError: If the Intent does not exist.
        """
        intent = await self.get_by_id_required(intent_id)
        updated = Intent(
            intent_id=intent.intent_id,
            intent_type=intent.intent_type,
            description=intent.description,
            source=intent.source,
            status=status,
            priority=intent.priority,
            created_by=intent.created_by,
            tenant_id=intent.tenant_id,
            action_payload=intent.action_payload,
            metadata=intent.metadata,
            created_at=intent.created_at,
            updated_at=datetime.now(UTC),
        )
        self._intents[intent_id] = updated
        return updated

    async def delete(self, intent_id: str) -> bool:
        """Delete an Intent by ID.

        Returns:
            True if the Intent was deleted, False if not found.
        """
        if intent_id in self._intents:
            del self._intents[intent_id]
            return True
        return False

    async def exists(self, intent_id: str) -> bool:
        """Check if an Intent exists."""
        return intent_id in self._intents

    async def count(self) -> int:
        """Count all Intents."""
        return len(self._intents)

    async def list(
        self,
        page: PageRequest | None = None,
    ) -> PageResult[Intent]:
        """List all Intents with optional pagination."""
        items = list(self._intents.values())
        total = len(items)
        if page is not None:
            items = items[page.offset: page.offset + page.limit]
        return PageResult(
            items=tuple(items),
            total_count=total,
            page=page.page if page else 1,
            page_size=page.page_size if page else 20,
        )

    async def list_by_status(
        self,
        status: IntentStatus,
        page: PageRequest | None = None,
    ) -> PageResult[Intent]:
        """List Intents filtered by status."""
        filtered = [i for i in self._intents.values() if i.status == status]
        total = len(filtered)
        if page is not None:
            filtered = filtered[page.offset: page.offset + page.limit]
        return PageResult(
            items=tuple(filtered),
            total_count=total,
            page=page.page if page else 1,
            page_size=page.page_size if page else 20,
        )

    async def list_by_creator(
        self,
        created_by: str,
        page: PageRequest | None = None,
    ) -> PageResult[Intent]:
        """List Intents filtered by creator."""
        filtered = [i for i in self._intents.values() if i.created_by == created_by]
        total = len(filtered)
        if page is not None:
            filtered = filtered[page.offset: page.offset + page.limit]
        return PageResult(
            items=tuple(filtered),
            total_count=total,
            page=page.page if page else 1,
            page_size=page.page_size if page else 20,
        )

    async def list_by_tenant(
        self,
        tenant_id: str,
        page: PageRequest | None = None,
    ) -> PageResult[Intent]:
        """List Intents filtered by tenant."""
        filtered = [i for i in self._intents.values() if i.tenant_id == tenant_id]
        total = len(filtered)
        if page is not None:
            filtered = filtered[page.offset: page.offset + page.limit]
        return PageResult(
            items=tuple(filtered),
            total_count=total,
            page=page.page if page else 1,
            page_size=page.page_size if page else 20,
        )
