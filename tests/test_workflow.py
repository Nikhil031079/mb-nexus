"""Tests for the Workflow Framework — Sprint 3 Milestone 5."""

from __future__ import annotations

import pytest

from app.core.events.bus import Event, EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.events.serializer import EventSerializer
from app.core.workflow.backend import InMemoryWorkflowBackend, WorkflowBackend
from app.core.workflow.context import WorkflowContext
from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.engine import WorkflowEngine
from app.core.workflow.events import (
    WorkflowCancelled,
    WorkflowCompleted,
    WorkflowFailed,
    WorkflowPaused,
    WorkflowResumed,
    WorkflowStarted,
)
from app.core.workflow.exceptions import (
    WorkflowAlreadyRunningError,
    WorkflowBackendError,
    WorkflowCancelledError,
    WorkflowDefinitionConflictError,
    WorkflowDefinitionNotFoundError,
    WorkflowError,
    WorkflowInstanceNotFoundError,
    WorkflowInvalidTransitionError,
    WorkflowStepError,
)
from app.core.workflow.instance import WorkflowInstance, WorkflowStatus
from app.core.workflow.registry import WorkflowRegistry
from app.core.workflow.repository import WorkflowRepository
from app.core.workflow.step import StepType, WorkflowStep


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_step(
    id: str = "step1",
    type: StepType = StepType.EXECUTION,
    name: str = "Step 1",
    next_step: str | None = None,
    configuration: dict | None = None,
) -> WorkflowStep:
    return WorkflowStep(
        id=id,
        type=type,
        name=name,
        configuration=configuration or {},
        next_step=next_step,
    )


def _make_definition(
    id: str = "test.workflow",
    steps: tuple[WorkflowStep, ...] | None = None,
) -> WorkflowDefinition:
    if steps is None:
        steps = (
            _make_step("step1", StepType.EXECUTION, "Execute", next_step="step2"),
            _make_step("step2", StepType.APPROVAL, "Approve"),
        )
    return WorkflowDefinition(
        id=id,
        name="Test Workflow",
        description="A test workflow",
        steps=steps,
    )


def _make_single_step_definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        id="single.step",
        name="Single Step",
        steps=(_make_step("only_step", StepType.EXECUTION, "Only Step"),),
    )


def _make_condition_definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        id="condition.workflow",
        name="Condition Workflow",
        steps=(
            _make_step("s1", StepType.CONDITION, "Check", configuration={"condition": "amount > 100"}, next_step="s2"),
            _make_step("s2", StepType.EXECUTION, "Execute"),
        ),
    )


def _make_delay_definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        id="delay.workflow",
        name="Delay Workflow",
        steps=(
            _make_step("s1", StepType.DELAY, "Wait", configuration={"delay_seconds": 30}, next_step="s2"),
            _make_step("s2", StepType.EXECUTION, "Execute"),
        ),
    )


def _make_engine(
    execution_engine=None,
    approval_engine=None,
) -> WorkflowEngine:
    event_bus = EventBus()
    event_registry = EventRegistry()
    event_serializer = EventSerializer(registry=event_registry)
    publisher = DomainEventPublisher(event_bus=event_bus, serializer=event_serializer)

    registry = WorkflowRegistry()
    registry.register(_make_definition())
    registry.register(_make_single_step_definition())
    registry.register(_make_condition_definition())
    registry.register(_make_delay_definition())

    repository = WorkflowRepository()
    backend = InMemoryWorkflowBackend()

    return WorkflowEngine(
        registry=registry,
        repository=repository,
        backend=backend,
        publisher=publisher,
        execution_engine=execution_engine,
        approval_engine=approval_engine,
    )


# ===========================================================================
# StepType
# ===========================================================================

class TestStepType:
    def test_values(self) -> None:
        assert StepType.EXECUTION.value == "execution"
        assert StepType.APPROVAL.value == "approval"
        assert StepType.CONDITION.value == "condition"
        assert StepType.DELAY.value == "delay"
        assert StepType.SUBWORKFLOW.value == "subworkflow"

    def test_all_types(self) -> None:
        assert len(StepType) == 5


# ===========================================================================
# WorkflowStep
# ===========================================================================

class TestWorkflowStep:
    def test_defaults(self) -> None:
        step = WorkflowStep()
        assert step.id == ""
        assert step.type == StepType.EXECUTION
        assert step.name == ""
        assert step.configuration == {}
        assert step.next_step is None
        assert step.timeout_seconds == 0

    def test_custom(self) -> None:
        step = WorkflowStep(
            id="s1",
            type=StepType.APPROVAL,
            name="Manager Approval",
            configuration={"role": "manager"},
            next_step="s2",
            timeout_seconds=3600,
        )
        assert step.id == "s1"
        assert step.type == StepType.APPROVAL
        assert step.next_step == "s2"
        assert step.timeout_seconds == 3600


# ===========================================================================
# WorkflowStatus
# ===========================================================================

class TestWorkflowStatus:
    def test_all_statuses(self) -> None:
        assert len(WorkflowStatus) == 6
        assert WorkflowStatus.CREATED.value == "created"
        assert WorkflowStatus.RUNNING.value == "running"
        assert WorkflowStatus.WAITING.value == "waiting"
        assert WorkflowStatus.COMPLETED.value == "completed"
        assert WorkflowStatus.FAILED.value == "failed"
        assert WorkflowStatus.CANCELLED.value == "cancelled"


# ===========================================================================
# WorkflowInstance
# ===========================================================================

class TestWorkflowInstance:
    def test_defaults(self) -> None:
        inst = WorkflowInstance()
        assert inst.id == ""
        assert inst.status == WorkflowStatus.CREATED
        assert inst.is_created is True
        assert inst.is_terminal is False
        assert inst.is_active is True

    def test_status_properties(self) -> None:
        assert WorkflowInstance(status=WorkflowStatus.CREATED).is_created is True
        assert WorkflowInstance(status=WorkflowStatus.RUNNING).is_running is True
        assert WorkflowInstance(status=WorkflowStatus.WAITING).is_waiting is True
        assert WorkflowInstance(status=WorkflowStatus.COMPLETED).is_completed is True
        assert WorkflowInstance(status=WorkflowStatus.FAILED).is_failed is True
        assert WorkflowInstance(status=WorkflowStatus.CANCELLED).is_cancelled is True

    def test_terminal_states(self) -> None:
        for s in (WorkflowStatus.COMPLETED, WorkflowStatus.FAILED, WorkflowStatus.CANCELLED):
            inst = WorkflowInstance(status=s)
            assert inst.is_terminal is True
            assert inst.is_active is False

    def test_active_states(self) -> None:
        for s in (WorkflowStatus.CREATED, WorkflowStatus.RUNNING, WorkflowStatus.WAITING):
            inst = WorkflowInstance(status=s)
            assert inst.is_active is True
            assert inst.is_terminal is False


# ===========================================================================
# WorkflowDefinition
# ===========================================================================

class TestWorkflowDefinition:
    def test_defaults(self) -> None:
        d = WorkflowDefinition()
        assert d.id == ""
        assert d.steps == ()
        assert d.step_count == 0
        assert d.first_step is None

    def test_step_count(self) -> None:
        d = _make_definition()
        assert d.step_count == 2

    def test_get_step(self) -> None:
        d = _make_definition()
        step = d.get_step("step1")
        assert step is not None
        assert step.name == "Execute"

    def test_get_step_not_found(self) -> None:
        d = _make_definition()
        assert d.get_step("nonexistent") is None

    def test_first_step(self) -> None:
        d = _make_definition()
        first = d.first_step
        assert first is not None
        assert first.id == "step1"


# ===========================================================================
# WorkflowRepository
# ===========================================================================

class TestWorkflowRepository:
    def test_save_and_get(self) -> None:
        repo = WorkflowRepository()
        inst = WorkflowInstance(id="w1", definition_id="test")
        repo.save(inst)
        loaded = repo.get("w1")
        assert loaded is not None
        assert loaded.definition_id == "test"

    def test_get_not_found(self) -> None:
        repo = WorkflowRepository()
        assert repo.get("nonexistent") is None

    def test_get_by_intent_id(self) -> None:
        repo = WorkflowRepository()
        repo.save(WorkflowInstance(id="w1", intent_id="i1"))
        repo.save(WorkflowInstance(id="w2", intent_id="i2"))
        found = repo.get_by_intent_id("i2")
        assert found is not None
        assert found.id == "w2"

    def test_get_by_intent_id_not_found(self) -> None:
        repo = WorkflowRepository()
        assert repo.get_by_intent_id("nonexistent") is None

    def test_delete(self) -> None:
        repo = WorkflowRepository()
        repo.save(WorkflowInstance(id="w1"))
        assert repo.delete("w1") is True
        assert repo.get("w1") is None
        assert repo.delete("w1") is False

    def test_list_instances(self) -> None:
        repo = WorkflowRepository()
        repo.save(WorkflowInstance(id="w1", definition_id="d1", status=WorkflowStatus.RUNNING))
        repo.save(WorkflowInstance(id="w2", definition_id="d2", status=WorkflowStatus.COMPLETED))
        repo.save(WorkflowInstance(id="w3", definition_id="d1", status=WorkflowStatus.WAITING))

        running = repo.list_instances(status=WorkflowStatus.RUNNING)
        assert len(running) == 1

        by_def = repo.list_instances(definition_id="d1")
        assert len(by_def) == 2

    def test_list_active(self) -> None:
        repo = WorkflowRepository()
        repo.save(WorkflowInstance(id="w1", status=WorkflowStatus.RUNNING))
        repo.save(WorkflowInstance(id="w2", status=WorkflowStatus.COMPLETED))
        repo.save(WorkflowInstance(id="w3", status=WorkflowStatus.WAITING))
        active = repo.list_active()
        assert len(active) == 2

    def test_count(self) -> None:
        repo = WorkflowRepository()
        repo.save(WorkflowInstance(id="w1", status=WorkflowStatus.RUNNING))
        repo.save(WorkflowInstance(id="w2", status=WorkflowStatus.COMPLETED))
        assert repo.count() == 2
        assert repo.count(status=WorkflowStatus.RUNNING) == 1

    def test_clear(self) -> None:
        repo = WorkflowRepository()
        repo.save(WorkflowInstance(id="w1"))
        repo.clear()
        assert repo.count() == 0


# ===========================================================================
# WorkflowRegistry
# ===========================================================================

class TestWorkflowRegistry:
    def test_register_and_resolve(self) -> None:
        registry = WorkflowRegistry()
        d = _make_definition()
        registry.register(d)
        resolved = registry.resolve("test.workflow")
        assert resolved is not None
        assert resolved.name == "Test Workflow"

    def test_resolve_not_found(self) -> None:
        registry = WorkflowRegistry()
        assert registry.resolve("nonexistent") is None

    def test_register_duplicate(self) -> None:
        registry = WorkflowRegistry()
        registry.register(_make_definition())
        with pytest.raises(WorkflowDefinitionConflictError):
            registry.register(_make_definition())

    def test_unregister(self) -> None:
        registry = WorkflowRegistry()
        registry.register(_make_definition())
        registry.unregister("test.workflow")
        assert registry.resolve("test.workflow") is None

    def test_unregister_not_found(self) -> None:
        registry = WorkflowRegistry()
        with pytest.raises(WorkflowDefinitionNotFoundError):
            registry.unregister("nonexistent")

    def test_has(self) -> None:
        registry = WorkflowRegistry()
        assert registry.has("test.workflow") is False
        registry.register(_make_definition())
        assert registry.has("test.workflow") is True

    def test_list_definitions(self) -> None:
        registry = WorkflowRegistry()
        registry.register(_make_definition())
        defs = registry.list_definitions()
        assert len(defs) == 1

    def test_list_ids(self) -> None:
        registry = WorkflowRegistry()
        registry.register(_make_definition())
        assert registry.list_ids() == ["test.workflow"]

    def test_count(self) -> None:
        registry = WorkflowRegistry()
        assert registry.count() == 0
        registry.register(_make_definition())
        assert registry.count() == 1

    def test_clear(self) -> None:
        registry = WorkflowRegistry()
        registry.register(_make_definition())
        registry.clear()
        assert registry.count() == 0


# ===========================================================================
# InMemoryWorkflowBackend
# ===========================================================================

class TestInMemoryWorkflowBackend:
    @pytest.mark.asyncio
    async def test_start_workflow(self) -> None:
        backend = InMemoryWorkflowBackend()
        inst = WorkflowInstance(id="w1", status=WorkflowStatus.CREATED)
        result = await backend.start_workflow(inst)
        assert result.status == WorkflowStatus.RUNNING
        assert result.started_at is not None
        assert backend.get_status("w1") == WorkflowStatus.RUNNING

    @pytest.mark.asyncio
    async def test_resume_workflow(self) -> None:
        backend = InMemoryWorkflowBackend()
        inst = WorkflowInstance(id="w1", status=WorkflowStatus.WAITING)
        result = await backend.resume_workflow(inst)
        assert result.status == WorkflowStatus.RUNNING

    @pytest.mark.asyncio
    async def test_pause_workflow(self) -> None:
        backend = InMemoryWorkflowBackend()
        inst = WorkflowInstance(id="w1", status=WorkflowStatus.RUNNING)
        result = await backend.pause_workflow(inst)
        assert result.status == WorkflowStatus.WAITING

    @pytest.mark.asyncio
    async def test_cancel_workflow(self) -> None:
        backend = InMemoryWorkflowBackend()
        inst = WorkflowInstance(id="w1", status=WorkflowStatus.RUNNING)
        result = await backend.cancel_workflow(inst)
        assert result.status == WorkflowStatus.CANCELLED
        assert result.completed_at is not None

    def test_get_status(self) -> None:
        backend = InMemoryWorkflowBackend()
        assert backend.get_status("nonexistent") is None

    @pytest.mark.asyncio
    async def test_count_and_clear(self) -> None:
        backend = InMemoryWorkflowBackend()
        inst = WorkflowInstance(id="w1")
        await backend.start_workflow(inst)
        assert backend.count() == 1
        backend.clear()
        assert backend.count() == 0


# ===========================================================================
# WorkflowContext
# ===========================================================================

class TestWorkflowContext:
    def test_defaults(self) -> None:
        ctx = WorkflowContext()
        assert ctx.definition is not None
        assert ctx.instance is not None
        assert ctx.current_step is not None
        assert ctx.configuration == {}

    def test_custom(self) -> None:
        d = _make_definition()
        inst = WorkflowInstance(id="w1")
        step = _make_step()
        ctx = WorkflowContext(definition=d, instance=inst, current_step=step)
        assert ctx.definition.id == "test.workflow"
        assert ctx.instance.id == "w1"


# ===========================================================================
# WorkflowEngine — start
# ===========================================================================

class TestWorkflowEngineStart:
    @pytest.mark.asyncio
    async def test_start_creates_instance(self) -> None:
        engine = _make_engine()
        instance = await engine.start("test.workflow", created_by="user1")
        assert instance.id != ""
        assert instance.status == WorkflowStatus.RUNNING
        assert instance.current_step == "step1"
        assert instance.created_by == "user1"

    @pytest.mark.asyncio
    async def test_start_with_intent_id(self) -> None:
        engine = _make_engine()
        instance = await engine.start("test.workflow", intent_id="i1")
        assert instance.intent_id == "i1"

    @pytest.mark.asyncio
    async def test_start_not_found(self) -> None:
        engine = _make_engine()
        with pytest.raises(WorkflowDefinitionNotFoundError):
            await engine.start("nonexistent")

    @pytest.mark.asyncio
    async def test_start_empty_steps(self) -> None:
        engine = _make_engine()
        engine.registry.register(WorkflowDefinition(id="empty", steps=()))
        with pytest.raises(WorkflowStepError):
            await engine.start("empty")


# ===========================================================================
# WorkflowEngine — advance
# ===========================================================================

class TestWorkflowEngineAdvance:
    @pytest.mark.asyncio
    async def test_advance_single_step(self) -> None:
        engine = _make_engine()
        instance = await engine.start("single.step")
        instance = await engine.advance(instance.id)
        assert instance.is_completed
        assert len(instance.step_results) == 1

    @pytest.mark.asyncio
    async def test_advance_multi_step(self) -> None:
        engine = _make_engine()
        instance = await engine.start("test.workflow")
        assert instance.current_step == "step1"

        instance = await engine.advance(instance.id)
        assert instance.is_waiting
        assert instance.current_step == "step2"

    @pytest.mark.asyncio
    async def test_advance_not_found(self) -> None:
        engine = _make_engine()
        with pytest.raises(WorkflowInstanceNotFoundError):
            await engine.advance("nonexistent")

    @pytest.mark.asyncio
    async def test_advance_terminal_state(self) -> None:
        engine = _make_engine()
        instance = await engine.start("single.step")
        await engine.advance(instance.id)
        with pytest.raises(WorkflowInvalidTransitionError):
            await engine.advance(instance.id)

    @pytest.mark.asyncio
    async def test_advance_condition_step(self) -> None:
        engine = _make_engine()
        instance = await engine.start("condition.workflow")
        instance = await engine.advance(instance.id)
        assert instance.current_step == "s2"
        assert instance.step_results[0]["result"]["status"] == "evaluated"

    @pytest.mark.asyncio
    async def test_advance_delay_step(self) -> None:
        engine = _make_engine()
        instance = await engine.start("delay.workflow")
        instance = await engine.advance(instance.id)
        assert instance.current_step == "s2"
        assert instance.step_results[0]["result"]["status"] == "delayed"


# ===========================================================================
# WorkflowEngine — pause/resume
# ===========================================================================

class TestWorkflowEnginePauseResume:
    @pytest.mark.asyncio
    async def test_pause(self) -> None:
        engine = _make_engine()
        instance = await engine.start("test.workflow")
        instance = await engine.pause(instance.id)
        assert instance.is_waiting

    @pytest.mark.asyncio
    async def test_pause_not_running(self) -> None:
        engine = _make_engine()
        instance = await engine.start("single.step")
        await engine.advance(instance.id)
        with pytest.raises(WorkflowInvalidTransitionError):
            await engine.pause(instance.id)

    @pytest.mark.asyncio
    async def test_resume(self) -> None:
        engine = _make_engine()
        instance = await engine.start("test.workflow")
        await engine.advance(instance.id)
        assert instance.is_waiting

        instance = await engine.resume(instance.id)
        assert instance.is_running

    @pytest.mark.asyncio
    async def test_resume_not_waiting(self) -> None:
        engine = _make_engine()
        instance = await engine.start("test.workflow")
        with pytest.raises(WorkflowInvalidTransitionError):
            await engine.resume(instance.id)


# ===========================================================================
# WorkflowEngine — cancel
# ===========================================================================

class TestWorkflowEngineCancel:
    @pytest.mark.asyncio
    async def test_cancel(self) -> None:
        engine = _make_engine()
        instance = await engine.start("test.workflow")
        instance = await engine.cancel(instance.id, reason="Not needed")
        assert instance.is_cancelled

    @pytest.mark.asyncio
    async def test_cancel_terminal(self) -> None:
        engine = _make_engine()
        instance = await engine.start("single.step")
        await engine.advance(instance.id)
        with pytest.raises(WorkflowInvalidTransitionError):
            await engine.cancel(instance.id)

    @pytest.mark.asyncio
    async def test_cancel_not_found(self) -> None:
        engine = _make_engine()
        with pytest.raises(WorkflowInstanceNotFoundError):
            await engine.cancel("nonexistent")


# ===========================================================================
# WorkflowEngine — get/list
# ===========================================================================

class TestWorkflowEngineGetList:
    @pytest.mark.asyncio
    async def test_get_instance(self) -> None:
        engine = _make_engine()
        instance = await engine.start("test.workflow")
        found = engine.get_instance(instance.id)
        assert found is not None
        assert found.id == instance.id

    @pytest.mark.asyncio
    async def test_get_by_intent(self) -> None:
        engine = _make_engine()
        instance = await engine.start("test.workflow", intent_id="i1")
        found = engine.get_instance_by_intent("i1")
        assert found is not None

    @pytest.mark.asyncio
    async def test_list_instances(self) -> None:
        engine = _make_engine()
        await engine.start("test.workflow")
        await engine.start("single.step")
        instances = engine.list_instances()
        assert len(instances) == 2

    @pytest.mark.asyncio
    async def test_list_active(self) -> None:
        engine = _make_engine()
        await engine.start("test.workflow")
        await engine.start("single.step")
        active = engine.list_active()
        assert len(active) == 2


# ===========================================================================
# Domain Events
# ===========================================================================

class TestWorkflowEvents:
    @pytest.mark.asyncio
    async def test_events_published(self) -> None:
        event_bus = EventBus()
        event_registry = EventRegistry()
        event_serializer = EventSerializer(registry=event_registry)
        publisher = DomainEventPublisher(event_bus=event_bus, serializer=event_serializer)

        received_events: list[Event] = []

        def on_event(event: Event) -> None:
            received_events.append(event)

        for et in ("workflow.started", "workflow.completed", "workflow.cancelled"):
            event_bus.subscribe(et, on_event)

        registry = WorkflowRegistry()
        registry.register(_make_single_step_definition())
        repository = WorkflowRepository()
        backend = InMemoryWorkflowBackend()

        engine = WorkflowEngine(
            registry=registry,
            repository=repository,
            backend=backend,
            publisher=publisher,
        )

        instance = await engine.start("single.step")
        await engine.advance(instance.id)

        event_types = [e.event_type for e in received_events]
        assert "workflow.started" in event_types
        assert "workflow.completed" in event_types

    @pytest.mark.asyncio
    async def test_pause_resume_events(self) -> None:
        event_bus = EventBus()
        event_registry = EventRegistry()
        event_serializer = EventSerializer(registry=event_registry)
        publisher = DomainEventPublisher(event_bus=event_bus, serializer=event_serializer)

        received_events: list[Event] = []

        def on_event(event: Event) -> None:
            received_events.append(event)

        for et in ("workflow.started", "workflow.paused", "workflow.resumed", "workflow.completed"):
            event_bus.subscribe(et, on_event)

        registry = WorkflowRegistry()
        registry.register(_make_definition())
        repository = WorkflowRepository()
        backend = InMemoryWorkflowBackend()

        engine = WorkflowEngine(
            registry=registry,
            repository=repository,
            backend=backend,
            publisher=publisher,
        )

        instance = await engine.start("test.workflow")

        instance = await engine.pause(instance.id)
        instance = await engine.resume(instance.id)
        instance = await engine.advance(instance.id)

        event_types = [e.event_type for e in received_events]
        assert "workflow.started" in event_types
        assert "workflow.paused" in event_types
        assert "workflow.resumed" in event_types

    def test_event_dataclass_fields(self) -> None:
        started = WorkflowStarted(
            workflow_instance_id="w1",
            definition_id="d1",
            intent_id="i1",
            aggregate_type="workflow",
            aggregate_id="w1",
        )
        assert started.event_type == "workflow.started"

        paused = WorkflowPaused(
            workflow_instance_id="w1",
            current_step="s1",
            reason="Waiting",
        )
        assert paused.event_type == "workflow.paused"

        resumed = WorkflowResumed(
            workflow_instance_id="w1",
            current_step="s1",
        )
        assert resumed.event_type == "workflow.resumed"

        completed = WorkflowCompleted(
            workflow_instance_id="w1",
            definition_id="d1",
            total_steps=3,
        )
        assert completed.event_type == "workflow.completed"

        failed = WorkflowFailed(
            workflow_instance_id="w1",
            current_step="s1",
            error="Step failed",
        )
        assert failed.event_type == "workflow.failed"

        cancelled = WorkflowCancelled(
            workflow_instance_id="w1",
            reason="Cancelled",
        )
        assert cancelled.event_type == "workflow.cancelled"


# ===========================================================================
# Exceptions
# ===========================================================================

class TestWorkflowExceptions:
    def test_hierarchy(self) -> None:
        assert issubclass(WorkflowError, Exception)
        assert issubclass(WorkflowDefinitionNotFoundError, WorkflowError)
        assert issubclass(WorkflowDefinitionConflictError, WorkflowError)
        assert issubclass(WorkflowInstanceNotFoundError, WorkflowError)
        assert issubclass(WorkflowInvalidTransitionError, WorkflowError)
        assert issubclass(WorkflowStepError, WorkflowError)
        assert issubclass(WorkflowCancelledError, WorkflowError)
        assert issubclass(WorkflowAlreadyRunningError, WorkflowError)
        assert issubclass(WorkflowBackendError, WorkflowError)

    def test_message(self) -> None:
        exc = WorkflowError("test")
        assert str(exc) == "test"


# ===========================================================================
# Integration: full lifecycle
# ===========================================================================

class TestWorkflowIntegration:
    @pytest.mark.asyncio
    async def test_full_lifecycle_execution_only(self) -> None:
        """Test: start → advance → completed."""
        engine = _make_engine()
        instance = await engine.start("single.step", created_by="admin")
        assert instance.is_running

        instance = await engine.advance(instance.id)
        assert instance.is_completed
        assert instance.completed_at is not None
        assert len(instance.step_results) == 1

    @pytest.mark.asyncio
    async def test_full_lifecycle_with_approval_pause(self) -> None:
        """Test: start → advance → waiting → resume → advance → completed."""
        engine = _make_engine()
        instance = await engine.start("test.workflow")

        instance = await engine.advance(instance.id)
        assert instance.is_waiting
        assert instance.current_step == "step2"

        instance = await engine.resume(instance.id)
        assert instance.is_running

        instance = await engine.advance(instance.id)
        assert instance.is_completed

    @pytest.mark.asyncio
    async def test_full_lifecycle_manual_pause_resume(self) -> None:
        """Test: start → pause → resume → advance → completed."""
        engine = _make_engine()
        instance = await engine.start("single.step")

        instance = await engine.pause(instance.id)
        assert instance.is_waiting

        instance = await engine.resume(instance.id)
        assert instance.is_running

        instance = await engine.advance(instance.id)
        assert instance.is_completed

    @pytest.mark.asyncio
    async def test_cancel_mid_workflow(self) -> None:
        """Test: start → advance → cancel."""
        engine = _make_engine()
        instance = await engine.start("test.workflow")
        await engine.advance(instance.id)
        assert instance.is_waiting

        instance = await engine.cancel(instance.id, reason="Changed mind")
        assert instance.is_cancelled

    @pytest.mark.asyncio
    async def test_condition_then_delay_workflow(self) -> None:
        """Test: condition → delay → completed."""
        engine = _make_engine()

        defn = WorkflowDefinition(
            id="full.workflow",
            name="Full Workflow",
            steps=(
                _make_step("s1", StepType.CONDITION, "Check", configuration={"condition": "x > 0"}, next_step="s2"),
                _make_step("s2", StepType.DELAY, "Wait", configuration={"delay_seconds": 5}, next_step="s3"),
                _make_step("s3", StepType.EXECUTION, "Execute"),
            ),
        )
        engine.registry.register(defn)

        instance = await engine.start("full.workflow")
        instance = await engine.advance(instance.id)
        assert instance.current_step == "s2"

        instance = await engine.advance(instance.id)
        assert instance.current_step == "s3"

        instance = await engine.advance(instance.id)
        assert instance.is_completed
        assert len(instance.step_results) == 3

    @pytest.mark.asyncio
    async def test_multiple_workflows(self) -> None:
        """Test: multiple independent workflows running."""
        engine = _make_engine()
        i1 = await engine.start("single.step")
        i2 = await engine.start("test.workflow")

        await engine.advance(i1.id)
        assert engine.get_instance(i1.id).is_completed

        await engine.advance(i2.id)
        assert engine.get_instance(i2.id).is_waiting
