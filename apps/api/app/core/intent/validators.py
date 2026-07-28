"""Intent validators for MB Nexus.

Provides an abstract IntentValidator interface and built-in validators
that check Intent fields before processing.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.core.intent.enums import IntentStatus
from app.core.intent.models import Intent
from app.core.intent.validation import IssueSeverity, ValidationResult, ValidationIssue


class IntentValidator(ABC):
    """Abstract base class for Intent validators.

    All validators must implement the validate method and provide a name.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name for this validator."""

    @abstractmethod
    def validate(self, intent: Intent) -> ValidationResult:
        """Validate an Intent and return the result."""


class RequiredFieldsValidator(IntentValidator):
    """Validates that required Intent fields are present and non-empty."""

    @property
    def name(self) -> str:
        return "required_fields"

    def validate(self, intent: Intent) -> ValidationResult:
        issues: list[ValidationIssue] = []

        if not intent.intent_type or not intent.intent_type.strip():
            issues.append(
                ValidationIssue(
                    code="MISSING_FIELD",
                    message="intent_type is required",
                    field="intent_type",
                    severity=IssueSeverity.ERROR,
                )
            )

        if not intent.description or not intent.description.strip():
            issues.append(
                ValidationIssue(
                    code="MISSING_FIELD",
                    message="description is recommended",
                    field="description",
                    severity=IssueSeverity.WARNING,
                )
            )

        if not intent.created_by or not intent.created_by.strip():
            issues.append(
                ValidationIssue(
                    code="MISSING_FIELD",
                    message="created_by is recommended",
                    field="created_by",
                    severity=IssueSeverity.WARNING,
                )
            )

        return ValidationResult(
            intent_id=intent.intent_id,
            is_valid=not issues or not any(
                i.severity == IssueSeverity.ERROR for i in issues
            ),
            issues=tuple(issues),
            validator_name=self.name,
        )


class PayloadPresentValidator(IntentValidator):
    """Validates that the Intent has an action_payload when required."""

    REQUIRED_PAYLOAD_TYPES = {"order.create", "stock.adjust", "invoice.create"}

    @property
    def name(self) -> str:
        return "payload_present"

    def validate(self, intent: Intent) -> ValidationResult:
        issues: list[ValidationIssue] = []

        if (
            intent.intent_type in self.REQUIRED_PAYLOAD_TYPES
            and not intent.action_payload
        ):
            issues.append(
                ValidationIssue(
                    code="MISSING_PAYLOAD",
                    message=f"action_payload is required for {intent.intent_type}",
                    field="action_payload",
                    severity=IssueSeverity.ERROR,
                )
            )

        if intent.action_payload and not isinstance(intent.action_payload, dict):
            issues.append(
                ValidationIssue(
                    code="INVALID_PAYLOAD",
                    message="action_payload must be a dictionary",
                    field="action_payload",
                    severity=IssueSeverity.ERROR,
                )
            )

        return ValidationResult(
            intent_id=intent.intent_id,
            is_valid=not issues or not any(
                i.severity == IssueSeverity.ERROR for i in issues
            ),
            issues=tuple(issues),
            validator_name=self.name,
        )


class ValidLifecycleStateValidator(IntentValidator):
    """Validates that the Intent is in a valid state for processing."""

    VALID_PROCESSING_STATES = {IntentStatus.DRAFT, IntentStatus.PENDING}

    @property
    def name(self) -> str:
        return "valid_lifecycle_state"

    def validate(self, intent: Intent) -> ValidationResult:
        issues: list[ValidationIssue] = []

        if intent.status not in self.VALID_PROCESSING_STATES:
            issues.append(
                ValidationIssue(
                    code="INVALID_STATE",
                    message=f"Intent in state '{intent.status.value}' cannot be processed",
                    field="status",
                    severity=IssueSeverity.ERROR,
                )
            )

        return ValidationResult(
            intent_id=intent.intent_id,
            is_valid=not issues,
            issues=tuple(issues),
            validator_name=self.name,
        )


class MetadataValidator(IntentValidator):
    """Validates Intent metadata constraints."""

    MAX_METADATA_KEYS = 50
    MAX_KEY_LENGTH = 128
    MAX_VALUE_LENGTH = 1024

    @property
    def name(self) -> str:
        return "metadata"

    def validate(self, intent: Intent) -> ValidationResult:
        issues: list[ValidationIssue] = []
        metadata = intent.metadata

        if len(metadata) > self.MAX_METADATA_KEYS:
            issues.append(
                ValidationIssue(
                    code="METADATA_TOO_MANY_KEYS",
                    message=f"Metadata has {len(metadata)} keys, maximum is {self.MAX_METADATA_KEYS}",
                    field="metadata",
                    severity=IssueSeverity.ERROR,
                )
            )

        for key, value in metadata.items():
            if len(key) > self.MAX_KEY_LENGTH:
                issues.append(
                    ValidationIssue(
                        code="METADATA_KEY_TOO_LONG",
                        message=f"Metadata key exceeds {self.MAX_KEY_LENGTH} characters",
                        field="metadata",
                        severity=IssueSeverity.ERROR,
                    )
                )
                break

        for key, value in metadata.items():
            if len(str(value)) > self.MAX_VALUE_LENGTH:
                issues.append(
                    ValidationIssue(
                        code="METADATA_VALUE_TOO_LONG",
                        message=f"Metadata value for '{key}' exceeds {self.MAX_VALUE_LENGTH} characters",
                        field="metadata",
                        severity=IssueSeverity.WARNING,
                    )
                )
                break

        return ValidationResult(
            intent_id=intent.intent_id,
            is_valid=not issues or not any(
                i.severity == IssueSeverity.ERROR for i in issues
            ),
            issues=tuple(issues),
            validator_name=self.name,
        )


def get_default_validators() -> list[IntentValidator]:
    """Return the default set of built-in validators in execution order."""
    return [
        RequiredFieldsValidator(),
        PayloadPresentValidator(),
        ValidLifecycleStateValidator(),
        MetadataValidator(),
    ]
