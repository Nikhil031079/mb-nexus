"""Tests for Intent Processing Infrastructure — Sprint 2 Milestone 2."""

from __future__ import annotations

import pytest

from app.core.audit.service import AuditService
from app.core.events.bus import Event, EventBus
from app.core.intent.engine import IntentEngine
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.exceptions import IntentStateError, IntentValidationError
from app.core.intent.models import Intent
from app.core.intent.processor import IntentProcessor
from app.core.intent.repository import IntentRepository
from app.core.intent.validation import IssueSeverity, ValidationResult, ValidationIssue
from app.core.intent.validators import (
    IntentValidator,
    MetadataValidator,
    PayloadPresentValidator,
    RequiredFieldsValidator,
    ValidLifecycleStateValidator,
    get_default_validators,
)


class TestValidationResult:
    def test_success_result(self) -> None:
        result = ValidationResult.success(intent_id="i1", validator_name="test")
        assert result.is_valid is True
        assert result.intent_id == "i1"
        assert result.issues == ()
        assert result.validator_name == "test"

    def test_failure_result(self) -> None:
        issue = ValidationIssue(code="ERR", message="bad", field="f")
        result = ValidationResult.failure(
            issues=[issue], intent_id="i1", validator_name="test"
        )
        assert result.is_valid is False
        assert len(result.issues) == 1
        assert result.issues[0].code == "ERR"

    def test_error_count(self) -> None:
        issues = [
            ValidationIssue(severity=IssueSeverity.ERROR),
            ValidationIssue(severity=IssueSeverity.ERROR),
            ValidationIssue(severity=IssueSeverity.WARNING),
        ]
        result = ValidationResult(is_valid=False, issues=tuple(issues))
        assert result.error_count == 2
        assert result.warning_count == 1
        assert result.has_errors is True

    def test_no_errors(self) -> None:
        issues = [ValidationIssue(severity=IssueSeverity.WARNING)]
        result = ValidationResult(is_valid=True, issues=tuple(issues))
        assert result.has_errors is False
        assert result.error_count == 0

    def test_merge(self) -> None:
        r1 = ValidationResult(
            is_valid=True,
            issues=(ValidationIssue(code="A"),),
            validator_name="v1",
        )
        r2 = ValidationResult(
            is_valid=False,
            issues=(ValidationIssue(code="B"),),
            validator_name="v2",
        )
        merged = r1.merge(r2)
        assert merged.is_valid is False
        assert len(merged.issues) == 2
        assert merged.validator_name == "v1"


class TestValidationIssue:
    def test_defaults(self) -> None:
        issue = ValidationIssue()
        assert issue.code == ""
        assert issue.message == ""
        assert issue.field == ""
        assert issue.severity == IssueSeverity.ERROR

    def test_frozen(self) -> None:
        issue = ValidationIssue(code="X")
        with pytest.raises(AttributeError):
            issue.code = "Y"  # type: ignore[misc]

    def test_severity_values(self) -> None:
        assert IssueSeverity.ERROR.value == "error"
        assert IssueSeverity.WARNING.value == "warning"
        assert IssueSeverity.INFO.value == "info"


class TestRequiredFieldsValidator:
    def test_valid_intent(self) -> None:
        v = RequiredFieldsValidator()
        intent = Intent(
            intent_type="order.create",
            description="Create order",
            created_by="user1",
        )
        result = v.validate(intent)
        assert result.is_valid is True
        assert result.validator_name == "required_fields"

    def test_missing_intent_type(self) -> None:
        v = RequiredFieldsValidator()
        intent = Intent(intent_type="")
        result = v.validate(intent)
        assert result.is_valid is False
        assert result.has_errors is True
        assert result.issues[0].code == "MISSING_FIELD"
        assert result.issues[0].field == "intent_type"

    def test_whitespace_intent_type(self) -> None:
        v = RequiredFieldsValidator()
        intent = Intent(intent_type="   ")
        result = v.validate(intent)
        assert result.is_valid is False

    def test_missing_description_warning(self) -> None:
        v = RequiredFieldsValidator()
        intent = Intent(intent_type="order.create", description="", created_by="user1")
        result = v.validate(intent)
        assert result.is_valid is True
        assert result.warning_count == 1

    def test_missing_created_by_warning(self) -> None:
        v = RequiredFieldsValidator()
        intent = Intent(intent_type="order.create", description="desc", created_by="")
        result = v.validate(intent)
        assert result.is_valid is True
        assert result.warning_count == 1


class TestPayloadPresentValidator:
    def test_valid_with_payload(self) -> None:
        v = PayloadPresentValidator()
        intent = Intent(
            intent_type="order.create",
            action_payload={"product_id": "p1"},
        )
        result = v.validate(intent)
        assert result.is_valid is True

    def test_missing_required_payload(self) -> None:
        v = PayloadPresentValidator()
        intent = Intent(intent_type="order.create", action_payload={})
        result = v.validate(intent)
        assert result.is_valid is False
        assert result.issues[0].code == "MISSING_PAYLOAD"

    def test_non_required_type_no_payload(self) -> None:
        v = PayloadPresentValidator()
        intent = Intent(intent_type="custom.action", action_payload={})
        result = v.validate(intent)
        assert result.is_valid is True

    def test_invalid_payload_type(self) -> None:
        v = PayloadPresentValidator()
        intent = Intent(
            intent_type="order.create",
            action_payload="not a dict",  # type: ignore[assignment]
        )
        result = v.validate(intent)
        assert result.is_valid is False
        assert result.issues[0].code == "INVALID_PAYLOAD"


class TestValidLifecycleStateValidator:
    def test_draft_state(self) -> None:
        v = ValidLifecycleStateValidator()
        intent = Intent(intent_type="test", status=IntentStatus.DRAFT)
        result = v.validate(intent)
        assert result.is_valid is True

    def test_pending_state(self) -> None:
        v = ValidLifecycleStateValidator()
        intent = Intent(intent_type="test", status=IntentStatus.PENDING)
        result = v.validate(intent)
        assert result.is_valid is True

    def test_completed_state_fails(self) -> None:
        v = ValidLifecycleStateValidator()
        intent = Intent(intent_type="test", status=IntentStatus.COMPLETED)
        result = v.validate(intent)
        assert result.is_valid is False
        assert result.issues[0].code == "INVALID_STATE"

    def test_executing_state_fails(self) -> None:
        v = ValidLifecycleStateValidator()
        intent = Intent(intent_type="test", status=IntentStatus.EXECUTING)
        result = v.validate(intent)
        assert result.is_valid is False

    def test_rejected_state_fails(self) -> None:
        v = ValidLifecycleStateValidator()
        intent = Intent(intent_type="test", status=IntentStatus.REJECTED)
        result = v.validate(intent)
        assert result.is_valid is False


class TestMetadataValidator:
    def test_valid_metadata(self) -> None:
        v = MetadataValidator()
        intent = Intent(
            intent_type="test",
            metadata={"key1": "value1", "key2": "value2"},
        )
        result = v.validate(intent)
        assert result.is_valid is True

    def test_empty_metadata(self) -> None:
        v = MetadataValidator()
        intent = Intent(intent_type="test", metadata={})
        result = v.validate(intent)
        assert result.is_valid is True

    def test_too_many_keys(self) -> None:
        v = MetadataValidator()
        metadata = {f"key{i}": f"val{i}" for i in range(51)}
        intent = Intent(intent_type="test", metadata=metadata)
        result = v.validate(intent)
        assert result.is_valid is False
        assert result.issues[0].code == "METADATA_TOO_MANY_KEYS"

    def test_key_too_long(self) -> None:
        v = MetadataValidator()
        long_key = "k" * 129
        intent = Intent(intent_type="test", metadata={long_key: "val"})
        result = v.validate(intent)
        assert result.is_valid is False
        assert result.issues[0].code == "METADATA_KEY_TOO_LONG"

    def test_value_too_long_warning(self) -> None:
        v = MetadataValidator()
        long_value = "v" * 1025
        intent = Intent(intent_type="test", metadata={"key": long_value})
        result = v.validate(intent)
        assert result.is_valid is True
        assert result.warning_count == 1


class TestGetDefaultValidators:
    def test_returns_all(self) -> None:
        validators = get_default_validators()
        assert len(validators) == 4

    def test_names(self) -> None:
        validators = get_default_validators()
        names = [v.name for v in validators]
        assert "required_fields" in names
        assert "payload_present" in names
        assert "valid_lifecycle_state" in names
        assert "metadata" in names


class TestIntentProcessor:
    def _make_processor(
        self,
        event_bus: EventBus | None = None,
        audit_service: AuditService | None = None,
        repository: IntentRepository | None = None,
    ) -> IntentProcessor:
        return IntentProcessor(
            event_bus=event_bus or EventBus(),
            audit_service=audit_service or AuditService(),
            repository=repository or IntentRepository(),
        )

    def _valid_intent(self, **kwargs: object) -> Intent:
        defaults = dict(
            intent_type="order.create",
            description="Create order",
            created_by="user1",
            action_payload={"product_id": "p1"},
        )
        defaults.update(kwargs)
        return Intent(**defaults)  # type: ignore[arg-type]

    @pytest.mark.asyncio
    async def test_validate_valid_intent(self) -> None:
        processor = self._make_processor()
        intent = self._valid_intent()
        result = await processor.validate(intent)
        assert result.is_valid is True

    @pytest.mark.asyncio
    async def test_validate_invalid_intent(self) -> None:
        processor = self._make_processor()
        intent = Intent(intent_type="")
        result = await processor.validate(intent)
        assert result.is_valid is False

    @pytest.mark.asyncio
    async def test_process_valid_intent(self) -> None:
        processor = self._make_processor()
        intent = self._valid_intent()
        result = await processor.process(intent)
        assert result.is_valid is True

    @pytest.mark.asyncio
    async def test_process_publishes_started_event(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.processing.started", lambda e: received.append(e))
        processor = self._make_processor(event_bus=bus)
        intent = self._valid_intent()
        await processor.process(intent)
        assert len(received) == 1
        assert received[0].data["intent_id"] == intent.intent_id

    @pytest.mark.asyncio
    async def test_process_publishes_completed_event(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.processing.completed", lambda e: received.append(e))
        processor = self._make_processor(event_bus=bus)
        intent = self._valid_intent()
        await processor.process(intent)
        assert len(received) == 1
        assert received[0].data["validator_count"] == 4

    @pytest.mark.asyncio
    async def test_process_publishes_validation_failed_event(self) -> None:
        bus = EventBus()
        received: list[Event] = []
        bus.subscribe("intent.validation.failed", lambda e: received.append(e))
        processor = self._make_processor(event_bus=bus)
        intent = Intent(intent_type="")
        await processor.process(intent)
        assert len(received) == 1
        assert received[0].data["issue_count"] > 0

    @pytest.mark.asyncio
    async def test_process_records_started_audit(self) -> None:
        audit = AuditService()
        processor = self._make_processor(audit_service=audit)
        intent = self._valid_intent(created_by="user1")
        await processor.process(intent)
        entries = audit.query(action="intent.processing.started", user_id="user1")
        assert len(entries) == 1

    @pytest.mark.asyncio
    async def test_process_records_completed_audit(self) -> None:
        audit = AuditService()
        processor = self._make_processor(audit_service=audit)
        intent = self._valid_intent(created_by="user1")
        await processor.process(intent)
        entries = audit.query(action="intent.processing.completed", user_id="user1")
        assert len(entries) == 1

    @pytest.mark.asyncio
    async def test_process_records_failed_audit(self) -> None:
        audit = AuditService()
        processor = self._make_processor(audit_service=audit)
        intent = Intent(intent_type="", created_by="user1")
        await processor.process(intent)
        entries = audit.query(action="intent.validation.failed", user_id="user1")
        assert len(entries) == 1

    @pytest.mark.asyncio
    async def test_process_terminal_state_raises(self) -> None:
        processor = self._make_processor()
        intent = self._valid_intent(status=IntentStatus.COMPLETED)
        with pytest.raises(IntentStateError):
            await processor.process(intent)

    @pytest.mark.asyncio
    async def test_process_executing_state_raises(self) -> None:
        processor = self._make_processor()
        intent = self._valid_intent(status=IntentStatus.EXECUTING)
        with pytest.raises(IntentStateError):
            await processor.process(intent)

    @pytest.mark.asyncio
    async def test_process_failed_state_raises(self) -> None:
        processor = self._make_processor()
        intent = self._valid_intent(status=IntentStatus.FAILED)
        with pytest.raises(IntentStateError):
            await processor.process(intent)

    @pytest.mark.asyncio
    async def test_process_cancelled_state_raises(self) -> None:
        processor = self._make_processor()
        intent = self._valid_intent(status=IntentStatus.CANCELLED)
        with pytest.raises(IntentStateError):
            await processor.process(intent)

    @pytest.mark.asyncio
    async def test_process_by_id_valid(self) -> None:
        repo = IntentRepository()
        processor = self._make_processor(repository=repo)
        intent = self._valid_intent()
        await repo.add(intent)
        result = await processor.process_by_id(intent.intent_id)
        assert result.is_valid is True

    @pytest.mark.asyncio
    async def test_process_by_id_not_found(self) -> None:
        processor = self._make_processor()
        with pytest.raises(IntentValidationError):
            await processor.process_by_id("nonexistent")

    @pytest.mark.asyncio
    async def test_add_validator(self) -> None:
        class CustomValidator(IntentValidator):
            @property
            def name(self) -> str:
                return "custom"

            def validate(self, intent: Intent) -> ValidationResult:
                return ValidationResult.success(intent_id=intent.intent_id)

        processor = self._make_processor()
        processor.add_validator(CustomValidator())
        assert len(processor.validators) == 5

    @pytest.mark.asyncio
    async def test_remove_validator(self) -> None:
        processor = self._make_processor()
        removed = processor.remove_validator("metadata")
        assert removed is True
        assert len(processor.validators) == 3

    @pytest.mark.asyncio
    async def test_remove_validator_not_found(self) -> None:
        processor = self._make_processor()
        removed = processor.remove_validator("nonexistent")
        assert removed is False

    @pytest.mark.asyncio
    async def test_custom_validator_used(self) -> None:
        class FailValidator(IntentValidator):
            @property
            def name(self) -> str:
                return "fail_always"

            def validate(self, intent: Intent) -> ValidationResult:
                return ValidationResult.failure(
                    issues=[
                        ValidationIssue(
                            code="CUSTOM_FAIL",
                            message="Always fails",
                            severity=IssueSeverity.ERROR,
                        )
                    ],
                    intent_id=intent.intent_id,
                )

        processor = self._make_processor()
        processor.add_validator(FailValidator())
        intent = self._valid_intent()
        result = await processor.process(intent)
        assert result.is_valid is False
        assert any(i.code == "CUSTOM_FAIL" for i in result.issues)

    @pytest.mark.asyncio
    async def test_process_pending_state_succeeds(self) -> None:
        processor = self._make_processor()
        intent = self._valid_intent(status=IntentStatus.PENDING)
        result = await processor.process(intent)
        assert result.is_valid is True
