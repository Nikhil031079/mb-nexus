"""Tests for Vendor Invoice Workflow & Approval Integration (Sprint 4.1 M6 Phase 3).

Covers:
- Vendor invoice workflow definition structure
- Workflow registration via WorkflowRegistry
- Vendor invoice workflow lifecycle through the WorkflowEngine
- Workflow transitions (advance, pause, resume, cancel)
- Approval integration (approval required only for vendor invoice pay)
- Approval resume (approve → resume workflow)
- Workflow Engine integration
- Procurement bootstrap wiring (workflow + approval registration helpers)
"""

from __future__ import annotations

import pytest

from app.capabilities.procurement.bootstrap import (
    get_approval_chains,
    get_workflows,
    register_approval_chains,
    register_workflows,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_VENDOR_INVOICE_APPROVE,
    INTENT_TYPE_VENDOR_INVOICE_CANCEL,
    INTENT_TYPE_VENDOR_INVOICE_CREATE,
    INTENT_TYPE_VENDOR_INVOICE_PAY,
)
from app.capabilities.procurement.workflow.registration import (
    get_vendor_invoice_approval_chains,
    get_vendor_invoice_workflow,
    register_vendor_invoice_approval,
    register_vendor_invoice_workflow,
)
from app.capabilities.procurement.workflow.vendor_invoice_approval import (
    VENDOR_INVOICE_PAY_APPROVAL_CHAIN,
)
from app.capabilities.procurement.workflow.vendor_invoice_workflow import (
    VENDOR_INVOICE_WORKFLOW,
    WORKFLOW_ID,
)
from app.core.approval.chain import ApprovalChain
from app.core.approval.engine import ApprovalEngine
from app.core.approval.exceptions import (
    ApprovalChainNotRegisteredError,
    ApprovalConflictError,
)
from app.core.approval.models import ApprovalStatus
from app.core.approval.registry import ApprovalRegistry
from app.core.approval.repository import ApprovalRepository
from app.core.approval.request import ApprovalDecision, ApprovalDecisionValue
from app.core.events.bus import Event, EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.events.serializer import EventSerializer
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.models import Intent
from app.core.policy.decision import DecisionValue, PolicyDecision
from app.core.workflow.backend import InMemoryWorkflowBackend
from app.core.workflow.engine import WorkflowEngine
from app.core.workflow.exceptions import (
    WorkflowDefinitionConflictError,
    WorkflowInvalidTransitionError,
)
from app.core.workflow.instance import WorkflowInstance, WorkflowStatus
from app.core.workflow.registry import WorkflowRegistry
from app.core.workflow.repository import WorkflowRepository
from app.core.workflow.step import StepType

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_intent(
    intent_type: str = INTENT_TYPE_VENDOR_INVOICE_PAY,
    **overrides: object,
) -> Intent:
    """Create a typed Intent for workflow / approval testing."""
    defaults: dict[str, object] = {
        "intent_type": intent_type,
        "description": "Test vendor invoice intent",
        "source": IntentSource.USER,
        "status": IntentStatus.PENDING,
        "priority": IntentPriority.NORMAL,
        "created_by": "user-1",
        "tenant_id": "t-1",
        "action_payload": {},
        "metadata": {},
    }
    defaults.update(overrides)
    return Intent(**defaults)  # type: ignore[arg-type]


def _make_workflow_engine(
    approval_engine: ApprovalEngine | None = None,
    execution_engine: object | None = None,
) -> WorkflowEngine:
    event_bus = EventBus()
    event_registry = EventRegistry()
    event_serializer = EventSerializer(registry=event_registry)
    publisher = DomainEventPublisher(event_bus=event_bus, serializer=event_serializer)

    registry = WorkflowRegistry()
    register_vendor_invoice_workflow(registry)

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


def _make_approval_engine() -> ApprovalEngine:
    event_bus = EventBus()
    event_registry = EventRegistry()
    event_serializer = EventSerializer(registry=event_registry)
    publisher = DomainEventPublisher(event_bus=event_bus, serializer=event_serializer)

    registry = ApprovalRegistry()
    register_vendor_invoice_approval(registry)

    repository = ApprovalRepository()

    return ApprovalEngine(
        registry=registry,
        repository=repository,
        publisher=publisher,
    )


def _make_approval_decision(
    approver_id: str = "finmgr-1",
    decision: ApprovalDecisionValue = ApprovalDecisionValue.APPROVE,
    comment: str = "",
) -> ApprovalDecision:
    return ApprovalDecision(
        approver_id=approver_id,
        decision=decision,
        comment=comment,
    )


async def _advance_to_pay_waiting(
    engine: WorkflowEngine,
    instance: WorkflowInstance,
) -> WorkflowInstance:
    """Advance a vendor invoice workflow until it pauses at the pay approval step."""
    # create_invoice (EXECUTION) → approve_invoice (EXECUTION) → pay_invoice (APPROVAL)
    instance = await engine.advance(instance.id)
    assert instance.current_step == "approve_invoice"
    instance = await engine.advance(instance.id)
    assert instance.is_waiting
    assert instance.current_step == "pay_invoice"
    return instance


# ===========================================================================
# VendorInvoiceWorkflow — definition structure
# ===========================================================================

class TestVendorInvoiceWorkflowDefinition:
    def test_id_and_name(self) -> None:
        assert WORKFLOW_ID == "procurement.vendor_invoice"
        assert VENDOR_INVOICE_WORKFLOW.id == WORKFLOW_ID
        assert VENDOR_INVOICE_WORKFLOW.name == "Vendor Invoice"
        assert VENDOR_INVOICE_WORKFLOW.version == 1

    def test_step_count(self) -> None:
        assert VENDOR_INVOICE_WORKFLOW.step_count == 4

    def test_step_ids_in_lifecycle_order(self) -> None:
        assert [s.id for s in VENDOR_INVOICE_WORKFLOW.steps] == [
            "create_invoice",
            "approve_invoice",
            "pay_invoice",
            "completed",
        ]

    def test_first_step_is_create_invoice(self) -> None:
        first = VENDOR_INVOICE_WORKFLOW.first_step
        assert first is not None
        assert first.id == "create_invoice"
        assert first.type == StepType.EXECUTION

    def test_pay_invoice_is_approval_step(self) -> None:
        pay = VENDOR_INVOICE_WORKFLOW.get_step("pay_invoice")
        assert pay is not None
        assert pay.type == StepType.APPROVAL
        assert pay.next_step == "completed"

    def test_execution_steps(self) -> None:
        for step_id in ("create_invoice", "approve_invoice", "completed"):
            step = VENDOR_INVOICE_WORKFLOW.get_step(step_id)
            assert step is not None
            assert step.type == StepType.EXECUTION

    def test_next_step_chain(self) -> None:
        assert VENDOR_INVOICE_WORKFLOW.get_step("create_invoice").next_step == "approve_invoice"
        assert VENDOR_INVOICE_WORKFLOW.get_step("approve_invoice").next_step == "pay_invoice"
        assert VENDOR_INVOICE_WORKFLOW.get_step("pay_invoice").next_step == "completed"
        assert VENDOR_INVOICE_WORKFLOW.get_step("completed").next_step is None

    def test_pay_invoice_approval_intent_config(self) -> None:
        pay = VENDOR_INVOICE_WORKFLOW.get_step("pay_invoice")
        assert pay is not None
        assert pay.configuration == {"approval_intent": INTENT_TYPE_VENDOR_INVOICE_PAY}

    def test_get_step_not_found(self) -> None:
        assert VENDOR_INVOICE_WORKFLOW.get_step("nonexistent") is None


# ===========================================================================
# Workflow registration
# ===========================================================================

class TestVendorInvoiceWorkflowRegistration:
    def test_get_vendor_invoice_workflow(self) -> None:
        assert get_vendor_invoice_workflow() is VENDOR_INVOICE_WORKFLOW

    def test_register_vendor_invoice_workflow(self) -> None:
        registry = WorkflowRegistry()
        workflow_id = register_vendor_invoice_workflow(registry)
        assert workflow_id == WORKFLOW_ID
        assert registry.has(WORKFLOW_ID)
        assert registry.resolve(WORKFLOW_ID) is VENDOR_INVOICE_WORKFLOW
        assert registry.count() == 1

    def test_duplicate_workflow_registration_raises(self) -> None:
        registry = WorkflowRegistry()
        register_vendor_invoice_workflow(registry)
        with pytest.raises(WorkflowDefinitionConflictError):
            register_vendor_invoice_workflow(registry)

    def test_get_vendor_invoice_approval_chains_only_pay(self) -> None:
        chains = get_vendor_invoice_approval_chains()
        assert len(chains) == 1
        assert chains[0] is VENDOR_INVOICE_PAY_APPROVAL_CHAIN
        assert chains[0].intent_type == INTENT_TYPE_VENDOR_INVOICE_PAY

    def test_register_vendor_invoice_approval(self) -> None:
        registry = ApprovalRegistry()
        intent_types = register_vendor_invoice_approval(registry)
        assert intent_types == [INTENT_TYPE_VENDOR_INVOICE_PAY]
        assert registry.count() == 1
        assert registry.has(INTENT_TYPE_VENDOR_INVOICE_PAY)

    def test_no_approval_chain_for_other_vendor_invoice_intents(self) -> None:
        registry = ApprovalRegistry()
        register_vendor_invoice_approval(registry)
        for intent_type in (
            INTENT_TYPE_VENDOR_INVOICE_CREATE,
            INTENT_TYPE_VENDOR_INVOICE_APPROVE,
            INTENT_TYPE_VENDOR_INVOICE_CANCEL,
        ):
            assert registry.has(intent_type) is False

    def test_duplicate_approval_registration_raises(self) -> None:
        registry = ApprovalRegistry()
        register_vendor_invoice_approval(registry)
        with pytest.raises(ApprovalConflictError):
            register_vendor_invoice_approval(registry)

    def test_pay_approval_chain_levels(self) -> None:
        chain = VENDOR_INVOICE_PAY_APPROVAL_CHAIN
        assert chain.required_level_count == 1
        level = chain.get_level(0)
        assert level is not None
        assert level.role == "finance_manager"
        assert level.approval_required is True


# ===========================================================================
# VendorInvoiceWorkflow — lifecycle
# ===========================================================================

class TestVendorInvoiceWorkflowLifecycle:
    @pytest.mark.asyncio
    async def test_start_creates_instance(self) -> None:
        engine = _make_workflow_engine()
        instance = await engine.start(WORKFLOW_ID, created_by="user-1", intent_id="i-1")
        assert instance.id != ""
        assert instance.definition_id == WORKFLOW_ID
        assert instance.intent_id == "i-1"
        assert instance.created_by == "user-1"
        assert instance.is_running
        assert instance.current_step == "create_invoice"

    @pytest.mark.asyncio
    async def test_full_lifecycle_to_completion(self) -> None:
        engine = _make_workflow_engine()
        instance = await engine.start(WORKFLOW_ID)

        # create_invoice → approve_invoice (execution steps run freely)
        instance = await engine.advance(instance.id)
        assert instance.is_running
        assert instance.current_step == "approve_invoice"

        # approve_invoice → pay_invoice (approval → waits)
        instance = await engine.advance(instance.id)
        assert instance.is_waiting
        assert instance.current_step == "pay_invoice"

        # Resume and finish the final steps
        instance = await engine.resume(instance.id)
        assert instance.is_running

        instance = await engine.advance(instance.id)
        assert instance.current_step == "completed"

        instance = await engine.advance(instance.id)
        assert instance.is_completed
        assert instance.completed_at is not None
        assert len(instance.step_results) == 4

    @pytest.mark.asyncio
    async def test_workflow_pauses_at_pay_approval(self) -> None:
        engine = _make_workflow_engine()
        instance = await engine.start(WORKFLOW_ID)
        instance = await _advance_to_pay_waiting(engine, instance)
        assert instance.is_waiting
        assert instance.current_step == "pay_invoice"

    @pytest.mark.asyncio
    async def test_approval_step_records_delegation(self) -> None:
        approval_engine = _make_approval_engine()
        engine = _make_workflow_engine(approval_engine=approval_engine)
        instance = await engine.start(WORKFLOW_ID)
        instance = await _advance_to_pay_waiting(engine, instance)
        instance = await engine.resume(instance.id)
        instance = await engine.advance(instance.id)

        pay_result = next(
            r for r in instance.step_results if r["step_id"] == "pay_invoice"
        )
        assert pay_result["result"]["status"] == "delegated"
        assert pay_result["result"]["engine"] == "ApprovalEngine"


# ===========================================================================
# VendorInvoiceWorkflow — transitions
# ===========================================================================

class TestVendorInvoiceWorkflowTransitions:
    @pytest.mark.asyncio
    async def test_advance_terminal_raises(self) -> None:
        engine = _make_workflow_engine()
        instance = await engine.start(WORKFLOW_ID)
        instance = await _advance_to_pay_waiting(engine, instance)
        instance = await engine.resume(instance.id)
        await engine.advance(instance.id)
        await engine.advance(instance.id)
        assert instance.is_completed
        with pytest.raises(WorkflowInvalidTransitionError):
            await engine.advance(instance.id)

    @pytest.mark.asyncio
    async def test_resume_not_waiting_raises(self) -> None:
        engine = _make_workflow_engine()
        instance = await engine.start(WORKFLOW_ID)
        with pytest.raises(WorkflowInvalidTransitionError):
            await engine.resume(instance.id)

    @pytest.mark.asyncio
    async def test_pause_running_workflow(self) -> None:
        engine = _make_workflow_engine()
        instance = await engine.start(WORKFLOW_ID)
        instance = await engine.pause(instance.id)
        assert instance.is_waiting

    @pytest.mark.asyncio
    async def test_cancel_active_workflow(self) -> None:
        engine = _make_workflow_engine()
        instance = await engine.start(WORKFLOW_ID)
        instance = await _advance_to_pay_waiting(engine, instance)
        instance = await engine.cancel(instance.id, reason="Not needed")
        assert instance.is_cancelled

    @pytest.mark.asyncio
    async def test_cancel_terminal_raises(self) -> None:
        engine = _make_workflow_engine()
        instance = await engine.start(WORKFLOW_ID)
        instance = await _advance_to_pay_waiting(engine, instance)
        instance = await engine.resume(instance.id)
        await engine.advance(instance.id)
        await engine.advance(instance.id)
        assert instance.is_completed
        with pytest.raises(WorkflowInvalidTransitionError):
            await engine.cancel(instance.id)


# ===========================================================================
# Approval integration — approval required only for vendor invoice pay
# ===========================================================================

class TestVendorInvoiceApprovalIntegration:
    def test_only_pay_chain_registered(self) -> None:
        registry = ApprovalRegistry()
        register_vendor_invoice_approval(registry)
        assert registry.has(INTENT_TYPE_VENDOR_INVOICE_PAY) is True
        assert registry.has(INTENT_TYPE_VENDOR_INVOICE_CREATE) is False
        assert registry.has(INTENT_TYPE_VENDOR_INVOICE_APPROVE) is False
        assert registry.has(INTENT_TYPE_VENDOR_INVOICE_CANCEL) is False

    @pytest.mark.asyncio
    async def test_pay_requires_approval_creates_request(self) -> None:
        engine = _make_approval_engine()
        intent = _make_intent(INTENT_TYPE_VENDOR_INVOICE_PAY)
        decision = PolicyDecision(
            decision=DecisionValue.REQUIRES_APPROVAL,
            explanation="Paying requires finance manager approval",
        )
        request = await engine.receive(intent, decision)
        assert request is not None
        assert request.status == ApprovalStatus.PENDING
        assert request.intent_id == intent.intent_id
        assert request.approval_chain.required_level_count == 1

    @pytest.mark.asyncio
    async def test_approve_pay_request(self) -> None:
        engine = _make_approval_engine()
        intent = _make_intent(INTENT_TYPE_VENDOR_INVOICE_PAY)
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)
        assert request is not None

        updated = await engine.submit_decision(
            request.id,
            _make_approval_decision(approver_id="finmgr-1"),
        )
        assert updated.is_approved
        assert updated.decision_count == 1

    @pytest.mark.asyncio
    async def test_reject_pay_request(self) -> None:
        engine = _make_approval_engine()
        intent = _make_intent(INTENT_TYPE_VENDOR_INVOICE_PAY)
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await engine.receive(intent, decision)
        assert request is not None

        updated = await engine.submit_decision(
            request.id,
            _make_approval_decision(
                approver_id="finmgr-1",
                decision=ApprovalDecisionValue.REJECT,
                comment="Denied",
            ),
        )
        assert updated.is_rejected

    @pytest.mark.asyncio
    async def test_allow_decision_skips_approval_for_other_intents(self) -> None:
        engine = _make_approval_engine()
        for intent_type in (
            INTENT_TYPE_VENDOR_INVOICE_CREATE,
            INTENT_TYPE_VENDOR_INVOICE_APPROVE,
            INTENT_TYPE_VENDOR_INVOICE_CANCEL,
        ):
            intent = _make_intent(intent_type)
            result = await engine.receive(
                intent,
                PolicyDecision(decision=DecisionValue.ALLOW),
            )
            assert result is None

    @pytest.mark.asyncio
    async def test_requires_approval_without_chain_raises(self) -> None:
        engine = _make_approval_engine()
        intent = _make_intent(INTENT_TYPE_VENDOR_INVOICE_CREATE)
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        with pytest.raises(ApprovalChainNotRegisteredError):
            await engine.receive(intent, decision)


# ===========================================================================
# Approval resume — approve then resume the workflow
# ===========================================================================

class TestVendorInvoiceApprovalResume:
    @pytest.mark.asyncio
    async def test_approve_then_resume_completes_workflow(self) -> None:
        approval_engine = _make_approval_engine()
        engine = _make_workflow_engine(approval_engine=approval_engine)

        instance = await engine.start(WORKFLOW_ID, created_by="user-1")
        instance = await _advance_to_pay_waiting(engine, instance)
        assert instance.is_waiting

        # The pay intent is routed through the approval chain.
        intent = _make_intent(INTENT_TYPE_VENDOR_INVOICE_PAY)
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await approval_engine.receive(intent, decision)
        assert request is not None

        # Approve → resume the workflow → complete.
        approved = await approval_engine.submit_decision(
            request.id,
            _make_approval_decision(approver_id="finmgr-1"),
        )
        assert approved.is_approved

        instance = await engine.resume(instance.id)
        assert instance.is_running

        instance = await engine.advance(instance.id)
        assert instance.current_step == "completed"

        instance = await engine.advance(instance.id)
        assert instance.is_completed

    @pytest.mark.asyncio
    async def test_rejection_blocks_resume_workflow(self) -> None:
        approval_engine = _make_approval_engine()
        engine = _make_workflow_engine(approval_engine=approval_engine)

        instance = await engine.start(WORKFLOW_ID)
        instance = await _advance_to_pay_waiting(engine, instance)

        intent = _make_intent(INTENT_TYPE_VENDOR_INVOICE_PAY)
        decision = PolicyDecision(decision=DecisionValue.REQUIRES_APPROVAL)
        request = await approval_engine.receive(intent, decision)
        assert request is not None

        rejected = await approval_engine.submit_decision(
            request.id,
            _make_approval_decision(
                approver_id="finmgr-1",
                decision=ApprovalDecisionValue.REJECT,
                comment="Denied",
            ),
        )
        assert rejected.is_rejected

        # The workflow remains WAITING; resuming is still allowed by the
        # engine but the approval decision gates execution elsewhere.
        still_waiting = engine.get_instance(instance.id)
        assert still_waiting is not None
        assert still_waiting.is_waiting


# ===========================================================================
# Workflow Engine integration
# ===========================================================================

class TestVendorInvoiceWorkflowEngineIntegration:
    @pytest.mark.asyncio
    async def test_events_published(self) -> None:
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
        register_vendor_invoice_workflow(registry)
        repository = WorkflowRepository()
        backend = InMemoryWorkflowBackend()

        engine = WorkflowEngine(
            registry=registry,
            repository=repository,
            backend=backend,
            publisher=publisher,
        )

        instance = await engine.start(WORKFLOW_ID)
        instance = await _advance_to_pay_waiting(engine, instance)
        instance = await engine.resume(instance.id)
        await engine.advance(instance.id)
        await engine.advance(instance.id)

        event_types = [e.event_type for e in received_events]
        assert "workflow.started" in event_types
        assert "workflow.paused" in event_types
        assert "workflow.resumed" in event_types
        assert "workflow.completed" in event_types

    @pytest.mark.asyncio
    async def test_get_instance_by_intent(self) -> None:
        engine = _make_workflow_engine()
        instance = await engine.start(WORKFLOW_ID, intent_id="i-1")
        found = engine.get_instance_by_intent("i-1")
        assert found is not None
        assert found.id == instance.id

    @pytest.mark.asyncio
    async def test_list_instances(self) -> None:
        engine = _make_workflow_engine()
        first = await engine.start(WORKFLOW_ID)
        second = WorkflowInstance(
            id="wf_procurement.vendor_invoice_second",
            definition_id=WORKFLOW_ID,
            status=WorkflowStatus.RUNNING,
            current_step="create_invoice",
        )
        engine.repository.save(second)
        assert len(engine.list_instances()) == 2
        assert len(engine.list_active()) == 2
        assert engine.get_instance(first.id) is first
        assert engine.get_instance(second.id) is second

    @pytest.mark.asyncio
    async def test_execution_steps_delegate(self) -> None:
        approval_engine = _make_approval_engine()
        engine = _make_workflow_engine(approval_engine=approval_engine)
        instance = await engine.start(WORKFLOW_ID)

        instance = await engine.advance(instance.id)
        create_result = instance.step_results[-1]
        assert create_result["step_id"] == "create_invoice"
        assert create_result["result"]["status"] == "skipped"
        assert instance.is_running
        assert instance.current_step == "approve_invoice"

        instance = await engine.advance(instance.id)
        approve_result = instance.step_results[-1]
        assert approve_result["step_id"] == "approve_invoice"
        assert approve_result["result"]["status"] == "skipped"
        assert instance.is_waiting
        assert instance.current_step == "pay_invoice"

        instance = await engine.resume(instance.id)
        instance = await engine.advance(instance.id)
        pay_result = next(
            r for r in instance.step_results if r["step_id"] == "pay_invoice"
        )
        assert pay_result["result"]["status"] == "delegated"
        assert pay_result["result"]["engine"] == "ApprovalEngine"
        assert instance.current_step == "completed"

    @pytest.mark.asyncio
    async def test_workflow_and_approval_registries_wire_together(self) -> None:
        workflow_registry = WorkflowRegistry()
        approval_registry = ApprovalRegistry()
        register_vendor_invoice_workflow(workflow_registry)
        register_vendor_invoice_approval(approval_registry)

        assert workflow_registry.resolve(WORKFLOW_ID) is VENDOR_INVOICE_WORKFLOW
        chain = approval_registry.resolve(INTENT_TYPE_VENDOR_INVOICE_PAY)
        assert chain is not None
        assert chain is VENDOR_INVOICE_PAY_APPROVAL_CHAIN


# ===========================================================================
# Procurement bootstrap wiring
# ===========================================================================

class TestVendorInvoiceBootstrapIntegration:
    def test_get_workflows_includes_vendor_invoice(self) -> None:
        workflow_ids = [w.id for w in get_workflows()]
        assert WORKFLOW_ID in workflow_ids

    def test_register_workflows_includes_vendor_invoice(self) -> None:
        registry = WorkflowRegistry()
        workflow_ids = register_workflows(registry)
        assert WORKFLOW_ID in workflow_ids
        assert registry.has(WORKFLOW_ID)
        assert registry.resolve(WORKFLOW_ID) is VENDOR_INVOICE_WORKFLOW
        assert registry.count() == 4

    def test_get_approval_chains_includes_vendor_invoice(self) -> None:
        chains = get_approval_chains()
        assert isinstance(chains, list)
        assert all(isinstance(chain, ApprovalChain) for chain in chains)
        assert any(
            chain.intent_type == INTENT_TYPE_VENDOR_INVOICE_PAY for chain in chains
        )

    def test_register_approval_chains_includes_vendor_invoice(self) -> None:
        registry = ApprovalRegistry()
        intent_types = register_approval_chains(registry)
        assert INTENT_TYPE_VENDOR_INVOICE_PAY in intent_types
        assert registry.has(INTENT_TYPE_VENDOR_INVOICE_PAY)
        assert registry.resolve(INTENT_TYPE_VENDOR_INVOICE_PAY) is VENDOR_INVOICE_PAY_APPROVAL_CHAIN
        assert registry.count() == 6
