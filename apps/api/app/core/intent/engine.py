"""Intent Engine for MB Nexus.

Core service that manages Intent lifecycle: creation, retrieval, and listing.
Publishes events through the DomainEventPublisher and records audit entries.
"""

from __future__ import annotations

import logging

from app.core.audit.service import AuditService
from app.core.events.bus import EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.events import IntentCreated
from app.core.intent.exceptions import IntentValidationError
from app.core.intent.models import Intent
from app.core.intent.repository import IntentRepository
from app.core.repositories.base import PageRequest, PageResult

logger = logging.getLogger(__name__)


class IntentEngine:
    """Manages Intent creation, retrieval, and listing.

    Integrates with DomainEventPublisher for domain events and AuditService for
    audit trail recording.

    Example usage::

        engine = IntentEngine(event_bus=bus, audit_service=audit)
        intent = await engine.create_intent(
            intent_type="order.create",
            description="Create a new order",
            source=IntentSource.AI,
            created_by="user123",
        )
    """

    def __init__(
        self,
        event_bus: EventBus | None = None,
        audit_service: AuditService | None = None,
        repository: IntentRepository | None = None,
        publisher: DomainEventPublisher | None = None,
    ) -> None:
        self._event_bus = event_bus or EventBus()
        self._audit_service = audit_service or AuditService()
        self._repository = repository or IntentRepository()
        self._publisher = publisher or DomainEventPublisher(event_bus=self._event_bus)

    @property
    def repository(self) -> IntentRepository:
        """Access the underlying repository."""
        return self._repository

    @property
    def publisher(self) -> DomainEventPublisher:
        """Access the underlying DomainEventPublisher."""
        return self._publisher

    async def create_intent(
        self,
        intent_type: str,
        description: str = "",
        source: IntentSource = IntentSource.USER,
        created_by: str = "",
        tenant_id: str = "",
        priority: IntentPriority = IntentPriority.NORMAL,
        action_payload: dict[str, str] | None = None,
        metadata: dict[str, str] | None = None,
    ) -> Intent:
        """Create a new Intent.

        Validates input, persists the Intent, publishes an event,
        and records an audit entry.

        Args:
            intent_type: The type of business action proposed.
            description: Human-readable description.
            source: Origin of the Intent (AI, USER, SYSTEM, SCHEDULED).
            created_by: User or system that created the Intent.
            tenant_id: Tenant context.
            priority: Priority level.
            action_payload: Parameters for the proposed action.
            metadata: Additional context data.

        Returns:
            The created Intent.

        Raises:
            IntentValidationError: If intent_type is empty.
        """
        if not intent_type or not intent_type.strip():
            raise IntentValidationError("intent_type is required")

        intent = Intent(
            intent_type=intent_type.strip(),
            description=description,
            source=source,
            status=IntentStatus.DRAFT,
            priority=priority,
            created_by=created_by,
            tenant_id=tenant_id,
            action_payload=action_payload or {},
            metadata=metadata or {},
        )

        await self._repository.add(intent)

        self._publisher.publish(
            IntentCreated(
                intent_id=intent.intent_id,
                intent_type=intent.intent_type,
                source=intent.source.value,
                created_by=intent.created_by,
                tenant_id=intent.tenant_id,
                aggregate_type="intent",
                aggregate_id=intent.intent_id,
            )
        )

        self._audit_service.record(
            action="intent.created",
            user_id=created_by,
            resource_type="intent",
            resource_id=intent.intent_id,
            details={"intent_type": intent.intent_type, "source": source.value},
        )

        logger.info(
            "Intent created: %s (type=%s, source=%s)",
            intent.intent_id,
            intent.intent_type,
            source.value,
        )

        return intent

    async def get_intent(self, intent_id: str) -> Intent:
        """Get an Intent by ID.

        Args:
            intent_id: The Intent identifier.

        Returns:
            The Intent.

        Raises:
            IntentNotFoundError: If the Intent does not exist.
        """
        return await self._repository.get_by_id_required(intent_id)

    async def list_intents(
        self,
        page: PageRequest | None = None,
    ) -> PageResult[Intent]:
        """List all Intents with optional pagination.

        Args:
            page: Pagination parameters.

        Returns:
            PageResult containing matching Intents.
        """
        return await self._repository.list(page=page)

    async def list_intents_by_status(
        self,
        status: IntentStatus,
        page: PageRequest | None = None,
    ) -> PageResult[Intent]:
        """List Intents filtered by status.

        Args:
            status: The IntentStatus to filter by.
            page: Pagination parameters.

        Returns:
            PageResult containing matching Intents.
        """
        return await self._repository.list_by_status(status, page=page)
