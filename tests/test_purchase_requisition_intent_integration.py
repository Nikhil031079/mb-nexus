"""Tests for Purchase Requisition Intent Integration (Sprint 4.1 M2).

Covers:
- Requisition domain events
- The six requisition policy rules
- Requisition intent handlers (create / update / submit / cancel)
- Full pipeline integration (intent → policy → approval → execution)
- Audit trail verification
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from app.capabilities.procurement.application.requisition_handler import (
    PurchaseRequisitionCancelHandler,
    PurchaseRequisitionCreateHandler,
    PurchaseRequisitionSubmitHandler,
    PurchaseRequisitionUpdateHandler,
)
from app.capabilities.procurement.domain.entities import (
    Department,
    PurchaseRequisitionStatus,
    Warehouse,
)
from app.capabilities.procurement.events.domain_events import (
    ProcurementRequisitionApproved,
    ProcurementRequisitionCreated,
)
from app.capabilities.procurement.policy.department_exists_rule import DepartmentExistsRule
from app.capabilities.procurement.policy.positive_quantity_rule import PositiveQuantityRule
from app.capabilities.procurement.policy.product_exists_rule import ProductExistsRule
from app.capabilities.procurement.policy.required_date_rule import RequiredDateRule
from app.capabilities.procurement.policy.requisition_approval_required_rule import (
    RequisitionApprovalRequiredRule,
)
from app.capabilities.procurement.policy.warehouse_exists_rule import WarehouseExistsRule
from app.capabilities.procurement.repositories.department_repo import DepartmentRepository
from app.capabilities.procurement.repositories.purchase_requisition_repo import (
    PurchaseRequisitionRepository,
)
from app.capabilities.procurement.repositories.warehouse_repo import WarehouseRepository
from app.capabilities.procurement.services.purchase_requisition_service import (
    PurchaseRequisitionService,
)
from app.core.approval.chain import ApprovalChain, ApprovalLevel
from app.core.approval.engine import ApprovalEngine
from app.core.approval.registry import ApprovalRegistry
from app.core.approval.repository import ApprovalRepository
from app.core.approval.request import ApprovalDecision, ApprovalDecisionValue
from app.core.audit.service import AuditService
from app.core.events.bus import EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.events.serializer import EventSerializer
from app.core.execution.engine import ExecutionEngine
from app.core.execution.registry import ExecutionRegistry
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

FUTURE = (date.today() + timedelta(days=10)).isoformat()


class _ProductRepo:
    """Minimal product reference repo matching the policy rule contract."""

    def __init__(self) -> None:
        from app.core.repositories.base import InMemoryRepository

        self._repo = InMemoryRepository()
        self._repo._entities["prod-1"] = type("P", (), {"id": "prod-1"})()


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
def requisition_repo() -> PurchaseRequisitionRepository:
    return PurchaseRequisitionRepository()


@pytest.fixture
def department_repo() -> DepartmentRepository:
    repo = DepartmentRepository()
    dept = Department(name="IT")
    repo._repo._entities[dept.id] = dept  # type: ignore[attr-defined]
    return repo


@pytest.fixture
def warehouse_repo() -> WarehouseRepository:
    repo = WarehouseRepository()
    wh = Warehouse(name="Main")
    repo._repo._entities[wh.id] = wh  # type: ignore[attr-defined]
    return repo


@pytest.fixture
def product_repo() -> _ProductRepo:
    return _ProductRepo()


@pytest.fixture
def requisition_service(
    requisition_repo: PurchaseRequisitionRepository,
    department_repo: DepartmentRepository,
    warehouse_repo: WarehouseRepository,
) -> PurchaseRequisitionService:
    return PurchaseRequisitionService(
        requisition_repo=requisition_repo,
        department_repo=department_repo,
        warehouse_repo=warehouse_repo,
    )


@pytest.fixture
def create_handler(
    requisition_service: PurchaseRequisitionService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> PurchaseRequisitionCreateHandler:
    return PurchaseRequisitionCreateHandler(
        requisition_service=requisition_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def update_handler(
    requisition_service: PurchaseRequisitionService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> PurchaseRequisitionUpdateHandler:
    return PurchaseRequisitionUpdateHandler(
        requisition_service=requisition_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def submit_handler(
    requisition_service: PurchaseRequisitionService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> PurchaseRequisitionSubmitHandler:
    return PurchaseRequisitionSubmitHandler(
        requisition_service=requisition_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def cancel_handler(
    requisition_service: PurchaseRequisitionService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> PurchaseRequisitionCancelHandler:
    return PurchaseRequisitionCancelHandler(
        requisition_service=requisition_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def approval_registry() -> ApprovalRegistry:
    registry = ApprovalRegistry()
    registry.register(
        ApprovalChain(
            intent_type="procurement.requisition.submit",
            levels=(
                ApprovalLevel(level=0, role="employee", approval_required=True),
                ApprovalLevel(level=1, role="department_manager", approval_required=True),
                ApprovalLevel(level=2, role="purchase_manager", approval_required=True),
            ),
            description="Test requisition approval chain",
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


def _item_dict(
    product_id: str = "prod-1",
    quantity: float = 5.0,
    price: float = 10.0,
    tax: float = 0.0,
) -> dict:
    return {
        "product_id": product_id,
        "description": "Widget",
        "quantity": quantity,
        "unit": "ea",
        "estimated_price": price,
        "tax": tax,
    }


def _make_intent(
    *,
    intent_type: str = "procurement.requisition.create",
    status: IntentStatus = IntentStatus.DRAFT,
    department_id: str = "dept-1",
    warehouse_id: str = "wh-1",
    items: list[dict] | None = None,
    required_date: str = FUTURE,
    requisition_id: str = "",
    reason: str = "",
    created_by: str = "user-1",
    total_amount: str = "",
) -> Intent:
    """Create a purchase requisition Intent for testing."""
    payload: dict[str, str] = {
        "requestor_id": created_by,
        "department_id": department_id,
        "warehouse_id": warehouse_id,
        "items": json.dumps(items if items is not None else [_item_dict()]),
        "priority": "medium",
        "required_date": required_date,
        "currency": "USD",
        "remarks": "",
    }
    if requisition_id:
        payload["requisition_id"] = requisition_id
    if reason:
        payload["reason"] = reason
    if total_amount:
        payload["total_amount"] = total_amount
    return Intent(
        intent_type=intent_type,
        description="Test purchase requisition",
        source=IntentSource.USER,
        status=status,
        priority=IntentPriority.NORMAL,
        created_by=created_by,
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


def _register_requisition_rules(registry: PolicyRegistry) -> None:
    registry.register(DepartmentExistsRule())
    registry.register(WarehouseExistsRule())
    registry.register(ProductExistsRule())
    registry.register(PositiveQuantityRule())
    registry.register(RequiredDateRule())
    registry.register(RequisitionApprovalRequiredRule())


def _requisition_config(
    department_repo: DepartmentRepository,
    warehouse_repo: WarehouseRepository,
    product_repo: _ProductRepo,
) -> dict:
    return {
        "department_repo": department_repo,
        "warehouse_repo": warehouse_repo,
        "product_repo": product_repo,
    }


# ===========================================================================
# 1. Policy rules
# ===========================================================================


class TestRequisitionPolicyRules:
    def test_all_rules_self_filter_by_intent_type(self) -> None:
        intent = _make_intent(intent_type="procurement.supplier.create")
        for rule in (
            DepartmentExistsRule(),
            WarehouseExistsRule(),
            ProductExistsRule(),
            PositiveQuantityRule(),
            RequiredDateRule(),
            RequisitionApprovalRequiredRule(),
        ):
            assert rule.evaluate(PolicyContext(intent=intent)).status == RuleStatus.SKIPPED

    def test_create_intent_passes_with_reference_data(
        self,
        department_repo: DepartmentRepository,
        warehouse_repo: WarehouseRepository,
        product_repo: _ProductRepo,
    ) -> None:
        intent = _make_intent(
            department_id=next(iter(department_repo._repo._entities)),  # type: ignore[attr-defined]
            warehouse_id=next(iter(warehouse_repo._repo._entities)),  # type: ignore[attr-defined]
        )
        config = _requisition_config(department_repo, warehouse_repo, product_repo)
        for rule in (
            DepartmentExistsRule(),
            WarehouseExistsRule(),
            ProductExistsRule(),
            PositiveQuantityRule(),
            RequiredDateRule(),
        ):
            result = rule.evaluate(PolicyContext(intent=intent, configuration=config))
            assert result.status == RuleStatus.PASS, rule.name
        approval_rule = RequisitionApprovalRequiredRule().evaluate(
            PolicyContext(intent=intent, configuration=config)
        )
        assert approval_rule.status == RuleStatus.SKIPPED

    def test_submit_intent_requires_approval(self) -> None:
        intent = _make_intent(intent_type="procurement.requisition.submit", requisition_id="r-1")
        result = RequisitionApprovalRequiredRule().evaluate(PolicyContext(intent=intent))
        assert result.status == RuleStatus.WARNING


# ===========================================================================
# 2. Handlers
# ===========================================================================


@pytest.mark.asyncio
class TestPurchaseRequisitionCreateHandler:
    @pytest.mark.asyncio
    async def test_successful_creation(
        self,
        create_handler: PurchaseRequisitionCreateHandler,
        requisition_service: PurchaseRequisitionService,
        audit_service: AuditService,
    ) -> None:
        intent = _make_intent()
        decision = PolicyDecision(decision=DecisionValue.ALLOW)

        result = await create_handler.handle(intent, decision)

        assert result.success is True
        assert result.output["requisition_id"] != ""
        assert result.output["status"] == "draft"
        assert result.output["total_amount"] == 50.0

        requisition = await requisition_service.get(result.output["requisition_id"])
        assert requisition.status == PurchaseRequisitionStatus.DRAFT

        started = audit_service.query(action="procurement.requisition.create.execution.started")
        completed = audit_service.query(action="procurement.requisition.create.execution.completed")
        assert len(started) >= 1
        assert len(completed) >= 1

    @pytest.mark.asyncio
    async def test_publishes_created_event(
        self,
        create_handler: PurchaseRequisitionCreateHandler,
        event_bus: EventBus,
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.requisition.created", handler)

        intent = _make_intent()
        await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert published == ["procurement.requisition.created"]

    @pytest.mark.asyncio
    async def test_failed_creation_empty_items(
        self,
        create_handler: PurchaseRequisitionCreateHandler,
        event_bus: EventBus,
        audit_service: AuditService,
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.requisition.create.failed", handler)

        intent = _make_intent(items=[])
        result = await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.requisition.create.failed"]
        assert audit_service.query(action="procurement.requisition.create.execution.failed")

    @pytest.mark.asyncio
    async def test_handler_with_none_publisher(
        self,
        requisition_service: PurchaseRequisitionService,
        audit_service: AuditService,
    ) -> None:
        handler = PurchaseRequisitionCreateHandler(
            requisition_service=requisition_service,
            publisher=None,
            audit_service=audit_service,
        )
        intent = _make_intent()
        result = await handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))
        assert result.success is True


@pytest.mark.asyncio
class TestPurchaseRequisitionUpdateHandler:
    @pytest.mark.asyncio
    async def test_update_draft(
        self,
        create_handler: PurchaseRequisitionCreateHandler,
        update_handler: PurchaseRequisitionUpdateHandler,
    ) -> None:
        created = await create_handler.handle(_make_intent(), PolicyDecision(decision=DecisionValue.ALLOW))
        requisition_id = created.output["requisition_id"]

        intent = _make_intent(
            intent_type="procurement.requisition.update",
            requisition_id=requisition_id,
            items=[_item_dict(quantity=3.0, price=20.0)],
        )
        result = await update_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "draft"


@pytest.mark.asyncio
class TestPurchaseRequisitionSubmitHandler:
    @pytest.mark.asyncio
    async def test_submit_drives_to_approved(
        self,
        create_handler: PurchaseRequisitionCreateHandler,
        submit_handler: PurchaseRequisitionSubmitHandler,
        requisition_service: PurchaseRequisitionService,
        event_bus: EventBus,
    ) -> None:
        created = await create_handler.handle(_make_intent(), PolicyDecision(decision=DecisionValue.ALLOW))
        requisition_id = created.output["requisition_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.requisition.approved", handler)

        intent = _make_intent(
            intent_type="procurement.requisition.submit",
            requisition_id=requisition_id,
        )
        result = await submit_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "approved"
        assert published == ["procurement.requisition.approved"]

        requisition = await requisition_service.get(requisition_id)
        assert requisition.status == PurchaseRequisitionStatus.APPROVED


@pytest.mark.asyncio
class TestPurchaseRequisitionCancelHandler:
    @pytest.mark.asyncio
    async def test_cancel(
        self,
        create_handler: PurchaseRequisitionCreateHandler,
        cancel_handler: PurchaseRequisitionCancelHandler,
        requisition_service: PurchaseRequisitionService,
        event_bus: EventBus,
    ) -> None:
        created = await create_handler.handle(_make_intent(), PolicyDecision(decision=DecisionValue.ALLOW))
        requisition_id = created.output["requisition_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.requisition.cancelled", handler)

        intent = _make_intent(
            intent_type="procurement.requisition.cancel",
            requisition_id=requisition_id,
            reason="no longer needed",
        )
        result = await cancel_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "cancelled"
        assert published == ["procurement.requisition.cancelled"]

        requisition = await requisition_service.get(requisition_id)
        assert requisition.status == PurchaseRequisitionStatus.CANCELLED


# ===========================================================================
# 3. Full pipeline integration
# ===========================================================================


@pytest.mark.asyncio
class TestRequisitionPipelineIntegration:
    @pytest.mark.asyncio
    async def test_create_pipeline_success(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        policy_registry: PolicyRegistry,
        requisition_service: PurchaseRequisitionService,
        department_repo: DepartmentRepository,
        warehouse_repo: WarehouseRepository,
        product_repo: _ProductRepo,
        domain_publisher: DomainEventPublisher,
        audit_service: AuditService,
    ) -> None:
        _register_requisition_rules(policy_registry)
        config = _requisition_config(department_repo, warehouse_repo, product_repo)

        handler = PurchaseRequisitionCreateHandler(
            requisition_service=requisition_service,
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

        dept_id = next(iter(department_repo._repo._entities))  # type: ignore[attr-defined]
        wh_id = next(iter(warehouse_repo._repo._entities))  # type: ignore[attr-defined]

        intent = await intent_engine.create_intent(
            intent_type="procurement.requisition.create",
            description="Integration requisition",
            source=IntentSource.USER,
            created_by="test-user",
            action_payload={
                "requestor_id": "test-user",
                "department_id": dept_id,
                "warehouse_id": wh_id,
                "items": json.dumps([_item_dict()]),
                "priority": "medium",
                "required_date": FUTURE,
                "currency": "USD",
                "remarks": "",
            },
            metadata={"request_source": "test"},
        )

        await intent_state_machine.transition(intent, "submit")
        assert (await intent_processor.process(intent)).is_valid

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration=config,
        )
        assert decision.is_allowed

        await intent_state_machine.transition(intent, "approve")
        await intent_state_machine.transition(intent, "execute")
        result = await execution_engine.execute(intent, decision, configuration=config)
        assert result.success is True
        assert result.output["status"] == "draft"
        await intent_state_machine.transition(intent, "complete")

        requisition = await requisition_service.get(result.output["requisition_id"])
        assert requisition.status == PurchaseRequisitionStatus.DRAFT

    @pytest.mark.asyncio
    async def test_submit_pipeline_requires_approval_then_approves(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        policy_registry: PolicyRegistry,
        requisition_service: PurchaseRequisitionService,
        department_repo: DepartmentRepository,
        warehouse_repo: WarehouseRepository,
        product_repo: _ProductRepo,
        domain_publisher: DomainEventPublisher,
        audit_service: AuditService,
        approval_engine: ApprovalEngine,
    ) -> None:
        _register_requisition_rules(policy_registry)
        config = _requisition_config(department_repo, warehouse_repo, product_repo)

        create_handler = PurchaseRequisitionCreateHandler(
            requisition_service=requisition_service,
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        submit_handler = PurchaseRequisitionSubmitHandler(
            requisition_service=requisition_service,
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        execution_registry = ExecutionRegistry()
        execution_registry.register(create_handler)
        execution_registry.register(submit_handler)
        execution_engine = ExecutionEngine(
            registry=execution_registry,
            publisher=domain_publisher,
            audit_service=audit_service,
        )

        dept_id = next(iter(department_repo._repo._entities))  # type: ignore[attr-defined]
        wh_id = next(iter(warehouse_repo._repo._entities))  # type: ignore[attr-defined]

        # 1. Create the draft via the pipeline
        create_intent = await intent_engine.create_intent(
            intent_type="procurement.requisition.create",
            description="Requisition for approval",
            source=IntentSource.USER,
            created_by="emp-1",
            action_payload={
                "requestor_id": "emp-1",
                "department_id": dept_id,
                "warehouse_id": wh_id,
                "items": json.dumps([_item_dict(quantity=100, price=100.0)]),
                "priority": "high",
                "required_date": FUTURE,
                "currency": "USD",
                "remarks": "",
            },
            metadata={"request_source": "test"},
        )
        await intent_state_machine.transition(create_intent, "submit")
        assert (await intent_processor.process(create_intent)).is_valid
        create_decision = await policy_engine.evaluate(
            create_intent,
            correlation_id=create_intent.intent_id,
            configuration=config,
        )
        assert create_decision.is_allowed
        await intent_state_machine.transition(create_intent, "approve")
        await intent_state_machine.transition(create_intent, "execute")
        create_result = await execution_engine.execute(create_intent, create_decision, configuration=config)
        assert create_result.success is True
        await intent_state_machine.transition(create_intent, "complete")
        requisition_id = create_result.output["requisition_id"]
        assert (await requisition_service.get(requisition_id)).is_draft

        # 2. Submit → policy requires approval
        submit_intent = await intent_engine.create_intent(
            intent_type="procurement.requisition.submit",
            description="Submit requisition",
            source=IntentSource.USER,
            created_by="emp-1",
            action_payload={"requisition_id": requisition_id},
            metadata={"request_source": "test"},
        )
        await intent_state_machine.transition(submit_intent, "submit")
        assert (await intent_processor.process(submit_intent)).is_valid

        submit_decision = await policy_engine.evaluate(
            submit_intent,
            correlation_id=submit_intent.intent_id,
            configuration=config,
        )
        assert submit_decision.requires_approval

        approval_request = await approval_engine.receive(
            submit_intent,
            submit_decision,
            correlation_id=submit_intent.intent_id,
            tenant_id=submit_intent.tenant_id,
            user_id="emp-1",
        )
        assert approval_request is not None
        assert approval_request.is_pending

        # Requisition must not be approved before the chain completes
        assert (await requisition_service.get(requisition_id)).is_draft

        # 3. Approve all three levels
        for approver in ("emp-1", "dept-manager-1", "purchase-manager-1"):
            updated = await approval_engine.submit_decision(
                approval_request.id,
                ApprovalDecision(
                    approver_id=approver,
                    decision=ApprovalDecisionValue.APPROVE,
                    comment="ok",
                ),
            )
        assert updated.is_approved

        # 4. Resume execution → requisition approved
        await intent_state_machine.transition(submit_intent, "approve")
        await intent_state_machine.transition(submit_intent, "execute")
        exec_result = await execution_engine.execute(
            submit_intent,
            submit_decision,
            configuration=config,
        )
        assert exec_result.success is True
        assert exec_result.output["status"] == "approved"
        await intent_state_machine.transition(submit_intent, "complete")

        requisition = await requisition_service.get(requisition_id)
        assert requisition.status == PurchaseRequisitionStatus.APPROVED

        # 5. Audit trail contains the execution completion
        actions = [e.action for e in audit_service.get_recent(limit=50)]
        assert any(a == "procurement.requisition.submit.execution.completed" for a in actions)

    @pytest.mark.asyncio
    async def test_event_publishing(
        self,
        intent_engine: IntentEngine,
        event_bus: EventBus,
    ) -> None:
        published: list[str] = []

        def on_created(event) -> None:
            published.append(event.event_type)

        def on_approved(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.requisition.created", on_created)
        event_bus.subscribe("procurement.requisition.approved", on_approved)

        intent_engine.publisher.publish(
            ProcurementRequisitionCreated(
                intent_id="i-1",
                requisition_id="r-1",
                pr_number="PR-1",
                requestor_id="u1",
                status="draft",
                total_amount=50.0,
                aggregate_type="procurement",
                aggregate_id="r-1",
            )
        )
        intent_engine.publisher.publish(
            ProcurementRequisitionApproved(
                intent_id="i-1",
                requisition_id="r-1",
                pr_number="PR-1",
                status="approved",
                aggregate_type="procurement",
                aggregate_id="r-1",
            )
        )

        assert published == [
            "procurement.requisition.created",
            "procurement.requisition.approved",
        ]
