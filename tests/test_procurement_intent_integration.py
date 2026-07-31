"""Tests for Procurement Intent Integration (Sprint 4.1 M1).

Covers:
- Procurement supplier creation intent domain events
- SupplierCompanyNameRule and SupplierApprovalRequiredRule policy rules
- SupplierCreateHandler
- Full pipeline integration (intent → policy → approval → execution)
- Audit trail verification
"""

from __future__ import annotations

import pytest

from app.capabilities.procurement.application.intent_handler import (
    ExecutionResult,
    SupplierCreateHandler,
)
from app.capabilities.procurement.domain.entities import (
    Supplier,
    SupplierStatus,
)
from app.capabilities.procurement.events.domain_events import (
    ProcurementSupplierCreated,
    ProcurementSupplierCreateFailed,
    ProcurementSupplierCreateRequested,
)
from app.capabilities.procurement.policy.supplier_approval_required_rule import (
    SupplierApprovalRequiredRule,
)
from app.capabilities.procurement.policy.supplier_company_name_rule import (
    SupplierCompanyNameRule,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.services.supplier_service import SupplierService
from app.core.approval.chain import ApprovalChain, ApprovalLevel
from app.core.approval.engine import ApprovalEngine
from app.core.approval.registry import ApprovalRegistry
from app.core.approval.repository import ApprovalRepository
from app.core.approval.request import ApprovalDecision, ApprovalDecisionValue
from app.core.audit.service import AuditService
from app.core.events.bus import EventBus
from app.core.events.domain import DomainEvent
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.events.serializer import EventSerializer
from app.core.intent.engine import IntentEngine
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.models import Intent
from app.core.intent.processor import IntentProcessor
from app.core.intent.repository import IntentRepository
from app.core.intent.state_machine import IntentStateMachine
from app.core.policy.context import PolicyContext
from app.core.policy.decision import DecisionValue, PolicyDecision
from app.core.policy.engine import PolicyEngine
from app.core.policy.registry import PolicyRegistry
from app.core.policy.result import RuleStatus

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def event_bus() -> EventBus:
    return EventBus()


@pytest.fixture
def intent_repo() -> IntentRepository:
    return IntentRepository()


@pytest.fixture
def audit_service() -> AuditService:
    return AuditService()


@pytest.fixture
def event_registry() -> EventRegistry:
    return EventRegistry()


@pytest.fixture
def domain_publisher(event_bus: EventBus, event_registry: EventRegistry) -> DomainEventPublisher:
    serializer = EventSerializer(registry=event_registry)
    return DomainEventPublisher(event_bus=event_bus, serializer=serializer)


@pytest.fixture
def intent_engine(
    event_bus: EventBus,
    audit_service: AuditService,
    intent_repo: IntentRepository,
    domain_publisher: DomainEventPublisher,
) -> IntentEngine:
    return IntentEngine(
        event_bus=event_bus,
        audit_service=audit_service,
        repository=intent_repo,
        publisher=domain_publisher,
    )


@pytest.fixture
def intent_processor(
    event_bus: EventBus,
    audit_service: AuditService,
    intent_repo: IntentRepository,
    domain_publisher: DomainEventPublisher,
) -> IntentProcessor:
    return IntentProcessor(
        event_bus=event_bus,
        audit_service=audit_service,
        repository=intent_repo,
        publisher=domain_publisher,
    )


@pytest.fixture
def intent_state_machine(
    event_bus: EventBus,
    intent_repo: IntentRepository,
) -> IntentStateMachine:
    return IntentStateMachine(event_bus=event_bus, repository=intent_repo)


@pytest.fixture
def policy_registry() -> PolicyRegistry:
    return PolicyRegistry()


@pytest.fixture
def policy_engine(
    policy_registry: PolicyRegistry,
    event_bus: EventBus,
    domain_publisher: DomainEventPublisher,
) -> PolicyEngine:
    return PolicyEngine(
        registry=policy_registry,
        event_bus=event_bus,
        publisher=domain_publisher,
    )


@pytest.fixture
def supplier_repo() -> SupplierRepository:
    return SupplierRepository()


@pytest.fixture
def supplier_service(supplier_repo: SupplierRepository) -> SupplierService:
    return SupplierService(supplier_repo=supplier_repo)


@pytest.fixture
def intent_handler(
    supplier_service: SupplierService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> SupplierCreateHandler:
    return SupplierCreateHandler(
        supplier_service=supplier_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def approval_registry() -> ApprovalRegistry:
    registry = ApprovalRegistry()
    registry.register(
        ApprovalChain(
            intent_type="procurement.supplier.create",
            levels=(
                ApprovalLevel(level=0, role="procurement_manager", approval_required=True),
            ),
            description="Test approval chain",
        )
    )
    return registry


@pytest.fixture
def approval_engine(
    approval_registry: ApprovalRegistry,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> ApprovalEngine:
    return ApprovalEngine(
        registry=approval_registry,
        repository=ApprovalRepository(),
        publisher=domain_publisher,
        audit_service=audit_service,
    )


def _make_intent(
    *,
    intent_type: str = "procurement.supplier.create",
    status: IntentStatus = IntentStatus.DRAFT,
    company_name: str = "Acme Corp",
    email: str = "info@acme.com",
    credit_limit: str = "0",
    payment_terms: str = "net_30",
    created_by: str = "user-1",
) -> Intent:
    """Create a supplier creation Intent for testing."""
    return Intent(
        intent_type=intent_type,
        description="Test supplier creation",
        source=IntentSource.USER,
        status=status,
        priority=IntentPriority.NORMAL,
        created_by=created_by,
        tenant_id="t-1",
        action_payload={
            "company_name": company_name,
            "email": email,
            "credit_limit": credit_limit,
            "payment_terms": payment_terms,
        },
        metadata={"request_source": "test"},
    )


# ===========================================================================
# 1. Domain Events
# ===========================================================================


class TestProcurementSupplierCreateRequested:
    """Tests for the ProcurementSupplierCreateRequested event."""

    def test_is_domain_event(self):
        assert issubclass(ProcurementSupplierCreateRequested, DomainEvent)

    def test_event_type(self):
        e = ProcurementSupplierCreateRequested()
        assert e.event_type == "procurement.supplier.create.requested"

    def test_frozen(self):
        e = ProcurementSupplierCreateRequested(intent_id="i1")
        with pytest.raises(AttributeError):
            e.intent_id = "other"  # type: ignore[misc]

    def test_fields(self):
        e = ProcurementSupplierCreateRequested(
            intent_id="i-1",
            company_name="Acme",
            email="info@acme.com",
            credit_limit=50000.0,
            payment_terms="net_60",
            aggregate_type="procurement",
            aggregate_id="Acme",
        )
        assert e.intent_id == "i-1"
        assert e.company_name == "Acme"
        assert e.email == "info@acme.com"
        assert e.credit_limit == 50000.0
        assert e.payment_terms == "net_60"
        assert e.aggregate_type == "procurement"
        assert e.aggregate_id == "Acme"

    def test_defaults(self):
        e = ProcurementSupplierCreateRequested()
        assert e.intent_id == ""
        assert e.company_name == ""
        assert e.credit_limit == 0.0
        assert e.payment_terms == ""


class TestProcurementSupplierCreated:
    """Tests for the ProcurementSupplierCreated event."""

    def test_is_domain_event(self):
        assert issubclass(ProcurementSupplierCreated, DomainEvent)

    def test_event_type(self):
        e = ProcurementSupplierCreated()
        assert e.event_type == "procurement.supplier.created"

    def test_frozen(self):
        e = ProcurementSupplierCreated(intent_id="i1")
        with pytest.raises(AttributeError):
            e.intent_id = "other"  # type: ignore[misc]

    def test_fields(self):
        e = ProcurementSupplierCreated(
            intent_id="i-1",
            supplier_id="s-1",
            company_name="Acme",
            status="active",
        )
        assert e.intent_id == "i-1"
        assert e.supplier_id == "s-1"
        assert e.company_name == "Acme"
        assert e.status == "active"


class TestProcurementSupplierCreateFailed:
    """Tests for the ProcurementSupplierCreateFailed event."""

    def test_is_domain_event(self):
        assert issubclass(ProcurementSupplierCreateFailed, DomainEvent)

    def test_event_type(self):
        e = ProcurementSupplierCreateFailed()
        assert e.event_type == "procurement.supplier.create.failed"

    def test_frozen(self):
        e = ProcurementSupplierCreateFailed(intent_id="i1")
        with pytest.raises(AttributeError):
            e.intent_id = "other"  # type: ignore[misc]

    def test_fields(self):
        e = ProcurementSupplierCreateFailed(
            intent_id="i-1",
            company_name="Acme",
            error="Supplier already exists",
        )
        assert e.intent_id == "i-1"
        assert e.company_name == "Acme"
        assert e.error == "Supplier already exists"


# ===========================================================================
# 2. Policy Rules
# ===========================================================================


class TestSupplierCompanyNameRule:
    """Tests for the SupplierCompanyNameRule policy rule."""

    def test_name(self):
        assert SupplierCompanyNameRule().name == "supplier_company_name"

    def test_priority(self):
        assert SupplierCompanyNameRule().priority == 60

    def test_no_intent_warns(self):
        rule = SupplierCompanyNameRule()
        ctx = PolicyContext(intent=None)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.WARNING

    def test_non_supplier_intent_skipped(self):
        rule = SupplierCompanyNameRule()
        intent = _make_intent(intent_type="order.create")
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.SKIPPED

    def test_missing_company_name_fails(self):
        rule = SupplierCompanyNameRule()
        intent = Intent(
            intent_type="procurement.supplier.create",
            action_payload={"email": "info@acme.com"},
        )
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.FAIL
        assert "company_name" in result.message

    def test_no_repo_skipped(self):
        rule = SupplierCompanyNameRule()
        intent = _make_intent(company_name="Acme")
        ctx = PolicyContext(intent=intent, configuration={})
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.SKIPPED
        assert "supplier_repo" in result.message

    def test_unique_name_passes(self):
        rule = SupplierCompanyNameRule()
        repo = SupplierRepository()
        intent = _make_intent(company_name="Acme")
        ctx = PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.PASS
        assert "available" in result.message

    def test_duplicate_name_fails(self):
        rule = SupplierCompanyNameRule()
        repo = SupplierRepository()
        repo._repo._entities["s1"] = Supplier(company_name="Acme Corp")
        intent = _make_intent(company_name="acme corp")
        ctx = PolicyContext(intent=intent, configuration={"supplier_repo": repo})
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.FAIL
        assert "already exists" in result.message


class TestSupplierApprovalRequiredRule:
    """Tests for the SupplierApprovalRequiredRule policy rule."""

    def test_name(self):
        assert SupplierApprovalRequiredRule().name == "supplier_approval_required"

    def test_priority(self):
        assert SupplierApprovalRequiredRule().priority == 70

    def test_no_intent_skipped(self):
        rule = SupplierApprovalRequiredRule()
        ctx = PolicyContext(intent=None)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.SKIPPED

    def test_non_supplier_intent_skipped(self):
        rule = SupplierApprovalRequiredRule()
        intent = _make_intent(intent_type="order.create")
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.SKIPPED

    def test_low_credit_passes(self):
        rule = SupplierApprovalRequiredRule()
        intent = _make_intent(credit_limit="50000", payment_terms="net_30")
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.PASS

    def test_high_credit_warns(self):
        rule = SupplierApprovalRequiredRule()
        intent = _make_intent(credit_limit="200000", payment_terms="net_30")
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.WARNING
        assert "credit_limit" in result.message

    def test_net_90_warns(self):
        rule = SupplierApprovalRequiredRule()
        intent = _make_intent(credit_limit="0", payment_terms="net_90")
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.WARNING
        assert "payment_terms" in result.message

    def test_custom_threshold(self):
        rule = SupplierApprovalRequiredRule()
        intent = _make_intent(credit_limit="1000", payment_terms="net_30")
        ctx = PolicyContext(
            intent=intent,
            configuration={"credit_limit_threshold": 500.0},
        )
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.WARNING


# ===========================================================================
# 3. SupplierCreateHandler
# ===========================================================================


class TestSupplierCreateHandler:
    """Tests for the SupplierCreateHandler."""

    @pytest.mark.asyncio
    async def test_successful_creation(
        self,
        intent_handler: SupplierCreateHandler,
        supplier_service: SupplierService,
        audit_service: AuditService,
    ):
        intent = _make_intent(company_name="Acme Corp", email="info@acme.com")
        decision = PolicyDecision(decision=DecisionValue.ALLOW)

        result = await intent_handler.handle(intent, decision)

        assert result.success is True
        assert result.supplier_id != ""
        assert result.company_name == "Acme Corp"
        assert result.status == "active"

        supplier = await supplier_service.get(result.supplier_id)
        assert supplier.status == SupplierStatus.ACTIVE

        started = audit_service.query(action="procurement.supplier.create.execution.started")
        completed = audit_service.query(action="procurement.supplier.create.execution.completed")
        assert len(started) >= 1
        assert len(completed) >= 1

    @pytest.mark.asyncio
    async def test_publishes_created_event(
        self,
        intent_handler: SupplierCreateHandler,
        event_bus: EventBus,
    ):
        published: list[str] = []

        def handler(event):
            published.append(event.event_type)

        event_bus.subscribe("procurement.supplier.created", handler)

        intent = _make_intent(company_name="Event Corp")
        decision = PolicyDecision(decision=DecisionValue.ALLOW)
        await intent_handler.handle(intent, decision)

        assert published == ["procurement.supplier.created"]

    @pytest.mark.asyncio
    async def test_failed_creation_duplicate(
        self,
        intent_handler: SupplierCreateHandler,
        supplier_service: SupplierService,
        event_bus: EventBus,
    ):
        await supplier_service.create(company_name="Acme Corp")

        published: list[str] = []

        def handler(event):
            published.append(event.event_type)

        event_bus.subscribe("procurement.supplier.create.failed", handler)

        intent = _make_intent(company_name="acme corp")
        decision = PolicyDecision(decision=DecisionValue.ALLOW)
        result = await intent_handler.handle(intent, decision)

        assert result.success is False
        assert "already exists" in result.error
        assert published == ["procurement.supplier.create.failed"]

    @pytest.mark.asyncio
    async def test_failed_creation_validation_error(
        self,
        intent_handler: SupplierCreateHandler,
        audit_service: AuditService,
    ):
        intent = _make_intent(company_name="Neg Corp", credit_limit="-5")
        decision = PolicyDecision(decision=DecisionValue.ALLOW)

        result = await intent_handler.handle(intent, decision)

        assert result.success is False
        assert "negative" in result.error.lower()
        assert audit_service.query(action="procurement.supplier.create.execution.failed")

    @pytest.mark.asyncio
    async def test_handler_with_none_publisher(
        self,
        supplier_service: SupplierService,
        audit_service: AuditService,
    ):
        handler = SupplierCreateHandler(
            supplier_service=supplier_service,
            publisher=None,
            audit_service=audit_service,
        )
        intent = _make_intent(company_name="No Publisher Co")
        decision = PolicyDecision(decision=DecisionValue.ALLOW)
        result = await handler.handle(intent, decision)
        assert result.success is True
        assert result.status == "active"


class TestExecutionResult:
    """Tests for the ExecutionResult dataclass."""

    def test_defaults(self):
        r = ExecutionResult()
        assert r.success is False
        assert r.capability == ""
        assert r.errors == ()

    def test_frozen(self):
        r = ExecutionResult(success=True)
        with pytest.raises(AttributeError):
            r.success = False  # type: ignore[misc]


# ===========================================================================
# 4. Integration: Full pipeline
# ===========================================================================


class TestCreateSupplierPipelineIntegration:
    """Integration tests for the supplier creation intent pipeline."""

    @pytest.mark.asyncio
    async def test_full_pipeline_success(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        policy_registry: PolicyRegistry,
        intent_handler: SupplierCreateHandler,
        supplier_repo: SupplierRepository,
    ):
        policy_registry.register(SupplierCompanyNameRule())
        policy_registry.register(SupplierApprovalRequiredRule())

        intent = await intent_engine.create_intent(
            intent_type="procurement.supplier.create",
            description="Integration supplier",
            source=IntentSource.USER,
            created_by="test-user",
            action_payload={
                "company_name": "Integration Co",
                "email": "info@integration.com",
                "credit_limit": "0",
                "payment_terms": "net_30",
            },
            metadata={"request_source": "test"},
        )

        sm_result = await intent_state_machine.transition(intent, "submit")
        assert sm_result.success

        validation = await intent_processor.process(intent)
        assert validation.is_valid

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"supplier_repo": supplier_repo},
        )
        assert decision.is_allowed

        await intent_state_machine.transition(intent, "approve")
        await intent_state_machine.transition(intent, "execute")

        handler_result = await intent_handler.handle(intent, decision)
        assert handler_result.success
        assert handler_result.status == "active"

        await intent_state_machine.transition(intent, "complete")

        persisted = await intent_engine.repository.get_by_id_required(intent.intent_id)
        assert persisted.status == IntentStatus.COMPLETED

        supplier = await supplier_repo.get_by_company_name("Integration Co")
        assert supplier is not None
        assert supplier.status == SupplierStatus.ACTIVE

    @pytest.mark.asyncio
    async def test_full_pipeline_duplicate_denied(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        policy_registry: PolicyRegistry,
        intent_handler: SupplierCreateHandler,
        supplier_repo: SupplierRepository,
    ):
        policy_registry.register(SupplierCompanyNameRule())
        policy_registry.register(SupplierApprovalRequiredRule())
        await supplier_repo.add(Supplier(company_name="Acme Corp"))

        intent = await intent_engine.create_intent(
            intent_type="procurement.supplier.create",
            description="Duplicate supplier",
            source=IntentSource.USER,
            created_by="test-user",
            action_payload={
                "company_name": "acme corp",
                "email": "info@acme.com",
                "credit_limit": "0",
                "payment_terms": "net_30",
            },
            metadata={},
        )

        await intent_state_machine.transition(intent, "submit")
        validation = await intent_processor.process(intent)
        assert validation.is_valid

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"supplier_repo": supplier_repo},
        )
        assert decision.is_denied

        await intent_state_machine.transition(intent, "reject", payload={"reason": decision.explanation})

        persisted = await intent_engine.repository.get_by_id_required(intent.intent_id)
        assert persisted.status == IntentStatus.REJECTED

    @pytest.mark.asyncio
    async def test_full_pipeline_requires_approval(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        policy_registry: PolicyRegistry,
        intent_handler: SupplierCreateHandler,
        approval_engine: ApprovalEngine,
        supplier_repo: SupplierRepository,
    ):
        policy_registry.register(SupplierCompanyNameRule())
        policy_registry.register(SupplierApprovalRequiredRule())

        intent = await intent_engine.create_intent(
            intent_type="procurement.supplier.create",
            description="High value supplier",
            source=IntentSource.USER,
            created_by="test-user",
            action_payload={
                "company_name": "Premium Suppliers Inc",
                "email": "premium@example.com",
                "credit_limit": "250000.0",
                "payment_terms": "net_30",
            },
            metadata={},
        )

        await intent_state_machine.transition(intent, "submit")
        validation = await intent_processor.process(intent)
        assert validation.is_valid

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"supplier_repo": supplier_repo},
        )
        assert decision.requires_approval

        approval_request = await approval_engine.receive(
            intent,
            decision,
            correlation_id=intent.intent_id,
            tenant_id=intent.tenant_id,
            user_id="test-user",
        )
        assert approval_request is not None
        assert approval_request.is_pending

        # supplier is not created before approval
        assert await supplier_repo.get_by_company_name("Premium Suppliers Inc") is None

        updated = await approval_engine.submit_decision(
            approval_request.id,
            ApprovalDecision(
                approver_id="manager-1",
                decision=ApprovalDecisionValue.APPROVE,
                comment="approved",
            ),
        )
        assert updated.is_approved

        await intent_state_machine.transition(intent, "approve")
        await intent_state_machine.transition(intent, "execute")

        handler_result = await intent_handler.handle(intent, decision)
        assert handler_result.success

        supplier = await supplier_repo.get_by_company_name("Premium Suppliers Inc")
        assert supplier is not None
        assert supplier.status == SupplierStatus.ACTIVE

    @pytest.mark.asyncio
    async def test_full_pipeline_audit_trail(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        policy_registry: PolicyRegistry,
        intent_handler: SupplierCreateHandler,
        audit_service: AuditService,
        supplier_repo: SupplierRepository,
    ):
        policy_registry.register(SupplierCompanyNameRule())
        policy_registry.register(SupplierApprovalRequiredRule())

        intent = await intent_engine.create_intent(
            intent_type="procurement.supplier.create",
            description="Audit supplier",
            source=IntentSource.USER,
            created_by="audit-user",
            action_payload={
                "company_name": "Audit Co",
                "email": "audit@example.com",
                "credit_limit": "0",
                "payment_terms": "net_30",
            },
            metadata={},
        )

        await intent_state_machine.transition(intent, "submit")
        await intent_processor.process(intent)
        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"supplier_repo": supplier_repo},
        )
        await intent_state_machine.transition(intent, "approve")
        await intent_state_machine.transition(intent, "execute")
        await intent_handler.handle(intent, decision)
        await intent_state_machine.transition(intent, "complete")

        all_entries = audit_service.get_recent(limit=50)
        actions = [e.action for e in all_entries]
        assert any("intent" in a for a in actions)
        assert any(a == "procurement.supplier.create.execution.completed" for a in actions)

    @pytest.mark.asyncio
    async def test_pipeline_event_publishing(
        self,
        intent_engine: IntentEngine,
        event_bus: EventBus,
    ):
        published: list[str] = []

        def on_requested(event):
            published.append(event.event_type)

        def on_created(event):
            published.append(event.event_type)

        event_bus.subscribe("procurement.supplier.create.requested", on_requested)
        event_bus.subscribe("procurement.supplier.created", on_created)

        intent_engine.publisher.publish(
            ProcurementSupplierCreateRequested(
                intent_id="i-test",
                company_name="Acme",
                email="info@acme.com",
                credit_limit=100.0,
                payment_terms="net_30",
                aggregate_type="procurement",
                aggregate_id="Acme",
            )
        )

        intent_engine.publisher.publish(
            ProcurementSupplierCreated(
                intent_id="i-test",
                supplier_id="s-test",
                company_name="Acme",
                status="active",
                aggregate_type="procurement",
                aggregate_id="s-test",
            )
        )

        assert published == [
            "procurement.supplier.create.requested",
            "procurement.supplier.created",
        ]

    @pytest.mark.asyncio
    async def test_full_pipeline_via_execution_engine(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        policy_registry: PolicyRegistry,
        supplier_repo: SupplierRepository,
        domain_publisher: DomainEventPublisher,
        audit_service: AuditService,
    ):
        from app.core.execution.engine import ExecutionEngine
        from app.core.execution.registry import ExecutionRegistry

        policy_registry.register(SupplierCompanyNameRule())
        policy_registry.register(SupplierApprovalRequiredRule())

        handler = SupplierCreateHandler(
            supplier_service=SupplierService(supplier_repo=supplier_repo),
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        execution_registry = ExecutionRegistry()
        execution_registry.register(handler)
        execution_engine = ExecutionEngine(
            registry=execution_registry,
            publisher=domain_publisher,
            audit_service=audit_service,
        )

        intent = await intent_engine.create_intent(
            intent_type="procurement.supplier.create",
            description="Engine supplier",
            source=IntentSource.USER,
            created_by="test-user",
            action_payload={
                "company_name": "Engine Co",
                "email": "engine@example.com",
                "credit_limit": "0",
                "payment_terms": "net_30",
            },
            metadata={},
        )

        await intent_state_machine.transition(intent, "submit")
        await intent_processor.process(intent)
        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"supplier_repo": supplier_repo},
        )
        await intent_state_machine.transition(intent, "approve")
        await intent_state_machine.transition(intent, "execute")

        result = await execution_engine.execute(
            intent,
            decision,
            configuration={"supplier_repo": supplier_repo},
        )
        assert result.success is True
        assert result.output["company_name"] == "Engine Co"
        assert result.output["status"] == "active"

        supplier = await supplier_repo.get_by_company_name("Engine Co")
        assert supplier is not None
        assert supplier.status == SupplierStatus.ACTIVE
