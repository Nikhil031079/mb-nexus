"""Intent Processor for MB Nexus.

Core service responsible for validating and processing Intents through
the validation pipeline. Separate from IntentEngine (which handles
creation/retrieval only).
"""

from __future__ import annotations

import logging

from app.core.audit.service import AuditService
from app.core.events.bus import EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.intent.enums import IntentStatus
from app.core.intent.events import (
    IntentProcessingCompleted,
    IntentProcessingStarted,
    IntentValidationFailed,
)
from app.core.intent.exceptions import IntentStateError, IntentValidationError
from app.core.intent.models import Intent
from app.core.intent.repository import IntentRepository
from app.core.intent.validation import ValidationResult
from app.core.intent.validators import IntentValidator, get_default_validators

logger = logging.getLogger(__name__)


class IntentProcessor:
    """Processes Intents through the validation pipeline.

    Validates Intent fields using pluggable validators, publishes
    lifecycle events, and records audit entries.

    Example usage::

        processor = IntentProcessor(
            event_bus=bus,
            audit_service=audit,
            repository=repo,
        )
        result = await processor.process(intent)
    """

    def __init__(
        self,
        event_bus: EventBus | None = None,
        audit_service: AuditService | None = None,
        repository: IntentRepository | None = None,
        validators: list[IntentValidator] | None = None,
        publisher: DomainEventPublisher | None = None,
    ) -> None:
        self._event_bus = event_bus or EventBus()
        self._audit_service = audit_service or AuditService()
        self._repository = repository or IntentRepository()
        self._validators = validators if validators is not None else get_default_validators()
        self._publisher = publisher or DomainEventPublisher(event_bus=self._event_bus)

    @property
    def validators(self) -> list[IntentValidator]:
        """Return the list of registered validators."""
        return list(self._validators)

    @property
    def publisher(self) -> DomainEventPublisher:
        """Access the underlying DomainEventPublisher."""
        return self._publisher

    def add_validator(self, validator: IntentValidator) -> None:
        """Add a custom validator to the pipeline."""
        self._validators.append(validator)

    def remove_validator(self, name: str) -> bool:
        """Remove a validator by name.

        Returns:
            True if the validator was found and removed.
        """
        for i, v in enumerate(self._validators):
            if v.name == name:
                self._validators.pop(i)
                return True
        return False

    async def validate(self, intent: Intent) -> ValidationResult:
        """Run all validators against an Intent.

        Args:
            intent: The Intent to validate.

        Returns:
            Merged ValidationResult from all validators.
        """
        combined = ValidationResult.success(
            intent_id=intent.intent_id,
            validator_name="pipeline",
        )

        for validator in self._validators:
            result = validator.validate(intent)
            combined = combined.merge(result)

        return combined

    async def process(self, intent: Intent) -> ValidationResult:
        """Validate and process an Intent through the full pipeline.

        Steps:
        1. Validate the Intent state is processable.
        2. Run all validators.
        3. Publish appropriate events.
        4. Record audit entry.

        Args:
            intent: The Intent to process.

        Returns:
            The merged ValidationResult.

        Raises:
            IntentStateError: If the Intent is already being processed or completed.
        """
        terminal_states = {
            IntentStatus.COMPLETED,
            IntentStatus.FAILED,
            IntentStatus.CANCELLED,
            IntentStatus.EXECUTING,
        }
        if intent.status in terminal_states:
            raise IntentStateError(
                f"Intent '{intent.intent_id}' is in terminal state "
                f"'{intent.status.value}' and cannot be processed"
            )

        self._publisher.publish(
            IntentProcessingStarted(
                intent_id=intent.intent_id,
                intent_type=intent.intent_type,
                source=intent.source.value,
                aggregate_type="intent",
                aggregate_id=intent.intent_id,
            )
        )

        self._audit_service.record(
            action="intent.processing.started",
            user_id=intent.created_by,
            resource_type="intent",
            resource_id=intent.intent_id,
            details={"intent_type": intent.intent_type},
        )

        result = await self.validate(intent)

        if result.is_valid:
            self._publisher.publish(
                IntentProcessingCompleted(
                    intent_id=intent.intent_id,
                    intent_type=intent.intent_type,
                    validator_count=len(self._validators),
                    aggregate_type="intent",
                    aggregate_id=intent.intent_id,
                )
            )

            self._audit_service.record(
                action="intent.processing.completed",
                user_id=intent.created_by,
                resource_type="intent",
                resource_id=intent.intent_id,
                details={
                    "intent_type": intent.intent_type,
                    "validator_count": len(self._validators),
                },
            )

            logger.info(
                "Intent processing completed: %s (type=%s)",
                intent.intent_id,
                intent.intent_type,
            )
        else:
            self._publisher.publish(
                IntentValidationFailed(
                    intent_id=intent.intent_id,
                    intent_type=intent.intent_type,
                    issue_count=len(result.issues),
                    aggregate_type="intent",
                    aggregate_id=intent.intent_id,
                )
            )

            self._audit_service.record(
                action="intent.validation.failed",
                user_id=intent.created_by,
                resource_type="intent",
                resource_id=intent.intent_id,
                details={
                    "intent_type": intent.intent_type,
                    "issue_count": len(result.issues),
                },
            )

            logger.warning(
                "Intent validation failed: %s (issues=%d)",
                intent.intent_id,
                len(result.issues),
            )

        return result

    async def process_by_id(self, intent_id: str) -> ValidationResult:
        """Retrieve an Intent by ID and process it.

        Args:
            intent_id: The Intent identifier.

        Returns:
            The merged ValidationResult.

        Raises:
            IntentValidationError: If the Intent is not found.
        """
        intent = await self._repository.get_by_id(intent_id)
        if intent is None:
            raise IntentValidationError(
                f"Intent '{intent_id}' not found for processing"
            )
        return await self.process(intent)
