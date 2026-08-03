"""Tests for Purchase Order Execution Integration (Sprint 4.1 M4 Phase 2).

Covers:
- The four purchase order execution handlers (create / issue / cancel / close)
- Purchase order handler registration via ExecutionRegistry
- Full pipeline integration (intent → policy → execution)
- Domain event publishing and audit trail verification
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from app.capabilities.procurement.application.purchase_order_handler import (
    PurchaseOrderCancelHandler,
    PurchaseOrderCloseHandler,
    PurchaseOrderCreateHandler,
    PurchaseOrderIssueHandler,
)
from app.capabilities.procurement.application.registration import (
    get_po_handlers,
    register_po_handlers,
)
from app.capabilities.procurement.domain.entities import Supplier, SupplierStatus
from app.capabilities.procurement.domain.rfq_entities import (
    SupplierQuotation,
    SupplierQuotationStatus,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_PURCHASE_ORDER_CANCEL,
    INTENT_TYPE_PURCHASE_ORDER_CLOSE,
    INTENT_TYPE_PURCHASE_ORDER_CREATE,
    INTENT_TYPE_PURCHASE_ORDER_ISSUE,
    PURCHASE_ORDER_INTENT_TYPES,
)
from app.capabilities.procurement.policy.registration import register_po_rules
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.supplier_quotation_repo import (
    SupplierQuotationRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.services.purchase_order_service import (
    PurchaseOrderService,
)
from app.core.audit.service import AuditService
from app.core.events.bus import EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.events.serializer import EventSerializer
from app.core.execution.engine import ExecutionEngine
from app.core.execution.exceptions import ExecutionHandlerConflictError
from app.core.execution.registry import ExecutionRegistry
from app.core.intent.engine import IntentEngine
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.models import Intent
from app.core.intent.processor import IntentProcessor
from app.core.intent.repository import IntentRepository
from app.core.intent.state_machine import IntentStateMachine
from app.core.policy.decision import DecisionValue, PolicyDecision
from app.core.policy.engine import PolicyEngine
from app.core.policy.registry import PolicyRegistry

TODAY = date.today().isoformat()
FUTURE = (date.today() + timedelta(days=10)).isoformat()


def _po_item(product_id: str = "prod-1", quantity: float = 10.0, price: float = 5.0) -> dict:
    """A serialized purchase order line item payload."""
    return {
        "product_id": product_id,
        "description": "Widget",
        "quantity": quantity,
        "unit": "ea",
        "unit_price": price,
        "discount": 0.0,
        "tax": 0.0,
    }


def _supplier(repo: SupplierRepository) -> Supplier:
    sup = Supplier(company_name="Acme Corp", status=SupplierStatus.ACTIVE)
    repo._repo._entities[sup.id] = sup  # type: ignore[attr-defined]
    return sup


def _quotation(repo: SupplierQuotationRepository, supplier_id: str) -> SupplierQuotation:
    q = SupplierQuotation(
        rfq_id="rfq-1",
        supplier_id=supplier_id,
        quotation_number="QTN-1",
        status=SupplierQuotationStatus.ACCEPTED,
    )
    repo._repo._entities[q.id] = q  # type: ignore[attr-defined]
    return q


# ---------------------------------------------------------------------------
# Intent builders
# ---------------------------------------------------------------------------


def _create_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "supplier_id": "sup-1",
        "purchase_requisition_id": "pr-1",
        "rfq_id": "rfq-1",
        "quotation_id": "qtn-1",
        "order_date": TODAY,
        "expected_delivery": FUTURE,
        "currency": "USD",
        "remarks": "",
        "items": json.dumps([_po_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.purchase_order.create", payload)


def _issue_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "po_number": "PO-20260101-0001",
        "order_date": TODAY,
        "expected_delivery": FUTURE,
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.purchase_order.issue", payload)


def _cancel_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "po_number": "PO-20260101-0001",
        "reason": "duplicate order",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.purchase_order.cancel", payload)


def _close_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "po_number": "PO-20260101-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.purchase_order.close", payload)


def _make_intent(
    intent_type: str,
    payload: dict[str, str],
    *,
    created_by: str = "user-1",
) -> Intent:
    """Create a typed purchase order Intent for testing."""
    return Intent(
        intent_type=intent_type,
        description="Test purchase order intent",
        source=IntentSource.USER,
        status=IntentStatus.DRAFT,
        priority=IntentPriority.NORMAL,
        created_by=created_by,
        tenant_id="t-1",
        action_payload=payload,
        metadata={"request_source": "test"},
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def event_bus() -> EventBus:
    return EventBus()


@pytest.fixture
def event_registry() -> EventRegistry:
    return EventRegistry()


@pytest.fixture
def domain_publisher(event_bus: EventBus, event_registry: EventRegistry) -> DomainEventPublisher:
    serializer = EventSerializer(registry=event_registry)
    return DomainEventPublisher(event_bus=event_bus, serializer=serializer)


@pytest.fixture
def audit_service() -> AuditService:
    return AuditService()


@pytest.fixture
def po_repo() -> PurchaseOrderRepository:
    return PurchaseOrderRepository()


@pytest.fixture
def supplier_repo() -> SupplierRepository:
    return SupplierRepository()


@pytest.fixture
def quotation_repo() -> SupplierQuotationRepository:
    return SupplierQuotationRepository()


@pytest.fixture
def po_service(
    po_repo: PurchaseOrderRepository,
    supplier_repo: SupplierRepository,
    quotation_repo: SupplierQuotationRepository,
) -> PurchaseOrderService:
    return PurchaseOrderService(
        po_repo=po_repo,
        supplier_repo=supplier_repo,
        quotation_repo=quotation_repo,
    )


@pytest.fixture
def create_handler(
    po_service: PurchaseOrderService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> PurchaseOrderCreateHandler:
    return PurchaseOrderCreateHandler(
        po_service=po_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def issue_handler(
    po_service: PurchaseOrderService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> PurchaseOrderIssueHandler:
    return PurchaseOrderIssueHandler(
        po_service=po_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def cancel_handler(
    po_service: PurchaseOrderService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> PurchaseOrderCancelHandler:
    return PurchaseOrderCancelHandler(
        po_service=po_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def close_handler(
    po_service: PurchaseOrderService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> PurchaseOrderCloseHandler:
    return PurchaseOrderCloseHandler(
        po_service=po_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def reference_data(po_service: PurchaseOrderService) -> tuple[str, str]:
    """Seed an active supplier and accepted quotation; return their IDs."""
    supplier = _supplier(po_service.supplier_repo)
    quotation = _quotation(po_service.quotation_repo, supplier.id)
    return supplier.id, quotation.id


# ===========================================================================
# 1. Execution handlers
# ===========================================================================


@pytest.mark.asyncio
class TestPurchaseOrderCreateHandler:
    async def test_successful_creation(
        self,
        create_handler: PurchaseOrderCreateHandler,
        po_service: PurchaseOrderService,
        audit_service: AuditService,
        reference_data: tuple[str, str],
    ) -> None:
        supplier_id, quotation_id = reference_data
        intent = _create_intent(supplier_id=supplier_id, quotation_id=quotation_id)
        result = await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "draft"
        assert result.output["po_number"].startswith("PO-")

        po = await po_service.po_repo.get_by_id(result.output["po_id"])
        assert po is not None
        assert po.is_draft

        started = audit_service.query(action="procurement.purchase_order.create.execution.started")
        completed = audit_service.query(
            action="procurement.purchase_order.create.execution.completed"
        )
        assert len(started) >= 1
        assert len(completed) >= 1

    async def test_publishes_created_event(
        self,
        create_handler: PurchaseOrderCreateHandler,
        event_bus: EventBus,
        reference_data: tuple[str, str],
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.purchase_order.created", handler)

        supplier_id, quotation_id = reference_data
        intent = _create_intent(supplier_id=supplier_id, quotation_id=quotation_id)
        await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert published == ["procurement.purchase_order.created"]

    async def test_failed_creation_bad_dates(
        self,
        create_handler: PurchaseOrderCreateHandler,
        event_bus: EventBus,
        audit_service: AuditService,
        reference_data: tuple[str, str],
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.purchase_order.create.failed", handler)

        supplier_id, quotation_id = reference_data
        intent = _create_intent(
            supplier_id=supplier_id,
            quotation_id=quotation_id,
            order_date=FUTURE,
            expected_delivery=TODAY,
        )
        result = await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.purchase_order.create.failed"]
        assert audit_service.query(action="procurement.purchase_order.create.execution.failed")

    async def test_handler_with_none_publisher(
        self,
        po_service: PurchaseOrderService,
        audit_service: AuditService,
        reference_data: tuple[str, str],
    ) -> None:
        handler = PurchaseOrderCreateHandler(
            po_service=po_service,
            publisher=None,
            audit_service=audit_service,
        )
        supplier_id, quotation_id = reference_data
        intent = _create_intent(supplier_id=supplier_id, quotation_id=quotation_id)
        result = await handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))
        assert result.success is True

    async def test_intent_type(self) -> None:
        assert PurchaseOrderCreateHandler().intent_type == INTENT_TYPE_PURCHASE_ORDER_CREATE


@pytest.mark.asyncio
class TestPurchaseOrderIssueHandler:
    async def test_issue(
        self,
        create_handler: PurchaseOrderCreateHandler,
        issue_handler: PurchaseOrderIssueHandler,
        po_service: PurchaseOrderService,
        event_bus: EventBus,
        reference_data: tuple[str, str],
    ) -> None:
        supplier_id, quotation_id = reference_data
        created = await create_handler.handle(
            _create_intent(supplier_id=supplier_id, quotation_id=quotation_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        po_id = created.output["po_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.purchase_order.issued", handler)

        intent = _issue_intent(po_id=po_id, po_number=created.output["po_number"])
        result = await issue_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "issued"
        assert result.output["po_id"] == po_id
        assert published == ["procurement.purchase_order.issued"]

        po = await po_service.po_repo.get_by_id(po_id)
        assert po is not None
        assert po.is_issued

    async def test_failed_issue_missing_po(
        self,
        issue_handler: PurchaseOrderIssueHandler,
        event_bus: EventBus,
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.purchase_order.issue.failed", handler)

        intent = _issue_intent(po_id="missing")
        result = await issue_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.purchase_order.issue.failed"]

    async def test_failed_issue_wrong_state(
        self,
        create_handler: PurchaseOrderCreateHandler,
        issue_handler: PurchaseOrderIssueHandler,
        reference_data: tuple[str, str],
    ) -> None:
        supplier_id, quotation_id = reference_data
        created = await create_handler.handle(
            _create_intent(supplier_id=supplier_id, quotation_id=quotation_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        po_id = created.output["po_id"]
        await issue_handler.handle(
            _issue_intent(po_id=po_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        result = await issue_handler.handle(
            _issue_intent(po_id=po_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        assert result.success is False

    async def test_intent_type(self) -> None:
        assert PurchaseOrderIssueHandler().intent_type == INTENT_TYPE_PURCHASE_ORDER_ISSUE


@pytest.mark.asyncio
class TestPurchaseOrderCancelHandler:
    async def test_cancel(
        self,
        create_handler: PurchaseOrderCreateHandler,
        issue_handler: PurchaseOrderIssueHandler,
        cancel_handler: PurchaseOrderCancelHandler,
        po_service: PurchaseOrderService,
        event_bus: EventBus,
        reference_data: tuple[str, str],
    ) -> None:
        supplier_id, quotation_id = reference_data
        created = await create_handler.handle(
            _create_intent(supplier_id=supplier_id, quotation_id=quotation_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        po_id = created.output["po_id"]
        await issue_handler.handle(
            _issue_intent(po_id=po_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.purchase_order.cancelled", handler)

        intent = _cancel_intent(po_id=po_id, po_number=created.output["po_number"])
        result = await cancel_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "cancelled"
        assert result.output["reason"] == "duplicate order"
        assert published == ["procurement.purchase_order.cancelled"]

        po = await po_service.po_repo.get_by_id(po_id)
        assert po is not None
        assert po.is_cancelled

    async def test_failed_cancel_closed(
        self,
        create_handler: PurchaseOrderCreateHandler,
        issue_handler: PurchaseOrderIssueHandler,
        close_handler: PurchaseOrderCloseHandler,
        cancel_handler: PurchaseOrderCancelHandler,
        event_bus: EventBus,
        reference_data: tuple[str, str],
    ) -> None:
        supplier_id, quotation_id = reference_data
        created = await create_handler.handle(
            _create_intent(supplier_id=supplier_id, quotation_id=quotation_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        po_id = created.output["po_id"]
        await issue_handler.handle(
            _issue_intent(po_id=po_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        await close_handler.handle(
            _close_intent(po_id=po_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.purchase_order.cancel.failed", handler)

        intent = _cancel_intent(po_id=po_id)
        result = await cancel_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.purchase_order.cancel.failed"]

    async def test_intent_type(self) -> None:
        assert PurchaseOrderCancelHandler().intent_type == INTENT_TYPE_PURCHASE_ORDER_CANCEL


@pytest.mark.asyncio
class TestPurchaseOrderCloseHandler:
    async def test_close(
        self,
        create_handler: PurchaseOrderCreateHandler,
        issue_handler: PurchaseOrderIssueHandler,
        close_handler: PurchaseOrderCloseHandler,
        po_service: PurchaseOrderService,
        event_bus: EventBus,
        reference_data: tuple[str, str],
    ) -> None:
        supplier_id, quotation_id = reference_data
        created = await create_handler.handle(
            _create_intent(supplier_id=supplier_id, quotation_id=quotation_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        po_id = created.output["po_id"]
        await issue_handler.handle(
            _issue_intent(po_id=po_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.purchase_order.closed", handler)

        intent = _close_intent(po_id=po_id, po_number=created.output["po_number"])
        result = await close_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "closed"
        assert published == ["procurement.purchase_order.closed"]

        po = await po_service.po_repo.get_by_id(po_id)
        assert po is not None
        assert po.is_closed

    async def test_failed_close_draft(
        self,
        create_handler: PurchaseOrderCreateHandler,
        close_handler: PurchaseOrderCloseHandler,
        event_bus: EventBus,
        reference_data: tuple[str, str],
    ) -> None:
        supplier_id, quotation_id = reference_data
        created = await create_handler.handle(
            _create_intent(supplier_id=supplier_id, quotation_id=quotation_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        po_id = created.output["po_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.purchase_order.close.failed", handler)

        intent = _close_intent(po_id=po_id)
        result = await close_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.purchase_order.close.failed"]

    async def test_intent_type(self) -> None:
        assert PurchaseOrderCloseHandler().intent_type == INTENT_TYPE_PURCHASE_ORDER_CLOSE


# ===========================================================================
# 2. Handler registration
# ===========================================================================


class TestPurchaseOrderHandlerRegistration:
    def test_get_po_handlers_returns_four_sorted(self) -> None:
        handlers = get_po_handlers()
        assert len(handlers) == 4
        assert [h.priority for h in handlers] == sorted(h.priority for h in handlers)
        assert {h.intent_type for h in handlers} == set(PURCHASE_ORDER_INTENT_TYPES)

    def test_register_po_handlers(self) -> None:
        registry = ExecutionRegistry()
        intent_types = register_po_handlers(registry)
        assert len(intent_types) == 4
        assert registry.count() == 4
        assert set(intent_types) == set(PURCHASE_ORDER_INTENT_TYPES)
        for intent_type in intent_types:
            assert registry.has(intent_type)
            assert registry.resolve(intent_type) is not None

    def test_duplicate_registration_raises(self) -> None:
        registry = ExecutionRegistry()
        register_po_handlers(registry)
        with pytest.raises(ExecutionHandlerConflictError):
            registry.register(PurchaseOrderCreateHandler())

    def test_all_handlers_exported(self) -> None:
        from app.capabilities.procurement import application as application_pkg

        for cls in (
            PurchaseOrderCreateHandler,
            PurchaseOrderIssueHandler,
            PurchaseOrderCancelHandler,
            PurchaseOrderCloseHandler,
        ):
            assert getattr(application_pkg.purchase_order_handler, cls.__name__) is cls


# ===========================================================================
# 3. Full pipeline integration (intent → policy → execution)
# ===========================================================================


@pytest.mark.asyncio
class TestPurchaseOrderPipelineIntegration:
    @pytest.fixture
    def policy_registry(self) -> PolicyRegistry:
        registry = PolicyRegistry()
        register_po_rules(registry)
        return registry

    async def test_create_issue_close_pipeline(
        self,
        policy_registry: PolicyRegistry,
        po_service: PurchaseOrderService,
        domain_publisher: DomainEventPublisher,
        audit_service: AuditService,
    ) -> None:
        intent_repo = IntentRepository()
        event_bus = EventBus()

        intent_engine = IntentEngine(
            event_bus=event_bus,
            audit_service=audit_service,
            repository=intent_repo,
            publisher=domain_publisher,
        )
        intent_processor = IntentProcessor(
            event_bus=event_bus,
            audit_service=audit_service,
            repository=intent_repo,
            publisher=domain_publisher,
        )
        intent_state_machine = IntentStateMachine(
            event_bus=event_bus,
            repository=intent_repo,
        )
        policy_engine = PolicyEngine(
            registry=policy_registry,
            event_bus=event_bus,
            publisher=domain_publisher,
        )
        execution_registry = ExecutionRegistry()
        register_po_handlers(
            execution_registry,
            po_service=po_service,
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        execution_engine = ExecutionEngine(
            registry=execution_registry,
            publisher=domain_publisher,
            audit_service=audit_service,
        )

        supplier_id, quotation_id = _seed_reference(po_service)

        config: dict[str, object] = {
            "supplier_repo": po_service.supplier_repo,
            "quotation_repo": po_service.quotation_repo,
            "po_repo": po_service.po_repo,
        }

        # 1. Create the purchase order via the pipeline.
        create_intent = await intent_engine.create_intent(
            intent_type="procurement.purchase_order.create",
            description="Create purchase order",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={
                "supplier_id": supplier_id,
                "purchase_requisition_id": "pr-1",
                "rfq_id": "rfq-1",
                "quotation_id": quotation_id,
                "order_date": TODAY,
                "expected_delivery": FUTURE,
                "currency": "USD",
                "items": json.dumps([_po_item()]),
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
        po_id = create_result.output["po_id"]

        # 2. Issue the purchase order.
        issue_intent = await intent_engine.create_intent(
            intent_type="procurement.purchase_order.issue",
            description="Issue purchase order",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={
                "po_id": po_id,
                "order_date": TODAY,
                "expected_delivery": FUTURE,
            },
            metadata={"request_source": "test"},
        )
        await intent_state_machine.transition(issue_intent, "submit")
        assert (await intent_processor.process(issue_intent)).is_valid

        issue_decision = await policy_engine.evaluate(
            issue_intent,
            correlation_id=issue_intent.intent_id,
            configuration=config,
        )
        assert issue_decision.is_allowed

        await intent_state_machine.transition(issue_intent, "approve")
        await intent_state_machine.transition(issue_intent, "execute")
        issue_result = await execution_engine.execute(issue_intent, issue_decision, configuration=config)
        assert issue_result.success is True
        await intent_state_machine.transition(issue_intent, "complete")
        assert issue_result.output["status"] == "issued"

        # 3. Close the purchase order.
        close_intent = await intent_engine.create_intent(
            intent_type="procurement.purchase_order.close",
            description="Close purchase order",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={"po_id": po_id},
            metadata={"request_source": "test"},
        )
        await intent_state_machine.transition(close_intent, "submit")
        assert (await intent_processor.process(close_intent)).is_valid

        close_decision = await policy_engine.evaluate(
            close_intent,
            correlation_id=close_intent.intent_id,
            configuration=config,
        )
        assert close_decision.is_allowed

        await intent_state_machine.transition(close_intent, "approve")
        await intent_state_machine.transition(close_intent, "execute")
        close_result = await execution_engine.execute(close_intent, close_decision, configuration=config)
        assert close_result.success is True
        await intent_state_machine.transition(close_intent, "complete")
        assert close_result.output["status"] == "closed"

        # 4. Final state checks.
        po = await po_service.po_repo.get_by_id(po_id)
        assert po is not None
        assert po.is_closed

        actions = [e.action for e in audit_service.get_recent(limit=100)]
        assert any(a == "procurement.purchase_order.close.execution.completed" for a in actions)

    async def test_create_then_cancel_pipeline(
        self,
        policy_registry: PolicyRegistry,
        po_service: PurchaseOrderService,
        domain_publisher: DomainEventPublisher,
        audit_service: AuditService,
    ) -> None:
        intent_repo = IntentRepository()
        event_bus = EventBus()

        intent_engine = IntentEngine(
            event_bus=event_bus,
            audit_service=audit_service,
            repository=intent_repo,
            publisher=domain_publisher,
        )
        intent_processor = IntentProcessor(
            event_bus=event_bus,
            audit_service=audit_service,
            repository=intent_repo,
            publisher=domain_publisher,
        )
        intent_state_machine = IntentStateMachine(
            event_bus=event_bus,
            repository=intent_repo,
        )
        policy_engine = PolicyEngine(
            registry=policy_registry,
            event_bus=event_bus,
            publisher=domain_publisher,
        )
        execution_registry = ExecutionRegistry()
        register_po_handlers(
            execution_registry,
            po_service=po_service,
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        execution_engine = ExecutionEngine(
            registry=execution_registry,
            publisher=domain_publisher,
            audit_service=audit_service,
        )

        supplier_id, quotation_id = _seed_reference(po_service)

        config: dict[str, object] = {
            "supplier_repo": po_service.supplier_repo,
            "quotation_repo": po_service.quotation_repo,
            "po_repo": po_service.po_repo,
        }

        create_intent = await intent_engine.create_intent(
            intent_type="procurement.purchase_order.create",
            description="Create purchase order",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={
                "supplier_id": supplier_id,
                "quotation_id": quotation_id,
                "items": json.dumps([_po_item()]),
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
        po_id = create_result.output["po_id"]

        # Issue then cancel — the PO must be issued first.
        issue_intent = await intent_engine.create_intent(
            intent_type="procurement.purchase_order.issue",
            description="Issue purchase order",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={
                "po_id": po_id,
                "order_date": TODAY,
                "expected_delivery": FUTURE,
            },
            metadata={"request_source": "test"},
        )
        await intent_state_machine.transition(issue_intent, "submit")
        assert (await intent_processor.process(issue_intent)).is_valid
        issue_decision = await policy_engine.evaluate(
            issue_intent,
            correlation_id=issue_intent.intent_id,
            configuration=config,
        )
        assert issue_decision.is_allowed
        await intent_state_machine.transition(issue_intent, "approve")
        await intent_state_machine.transition(issue_intent, "execute")
        issue_result = await execution_engine.execute(issue_intent, issue_decision, configuration=config)
        assert issue_result.success is True
        await intent_state_machine.transition(issue_intent, "complete")

        cancel_intent = await intent_engine.create_intent(
            intent_type="procurement.purchase_order.cancel",
            description="Cancel purchase order",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={"po_id": po_id, "reason": "no longer required"},
            metadata={"request_source": "test"},
        )
        await intent_state_machine.transition(cancel_intent, "submit")
        assert (await intent_processor.process(cancel_intent)).is_valid
        cancel_decision = await policy_engine.evaluate(
            cancel_intent,
            correlation_id=cancel_intent.intent_id,
            configuration=config,
        )
        assert cancel_decision.is_allowed
        await intent_state_machine.transition(cancel_intent, "approve")
        await intent_state_machine.transition(cancel_intent, "execute")
        cancel_result = await execution_engine.execute(cancel_intent, cancel_decision, configuration=config)
        assert cancel_result.success is True
        await intent_state_machine.transition(cancel_intent, "complete")
        assert cancel_result.output["status"] == "cancelled"

        po = await po_service.po_repo.get_by_id(po_id)
        assert po is not None
        assert po.is_cancelled


def _seed_reference(po_service: PurchaseOrderService) -> tuple[str, str]:
    """Seed an active supplier and accepted quotation for the given service."""
    supplier = Supplier(company_name="Acme Corp", status=SupplierStatus.ACTIVE)
    po_service.supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
    quotation = SupplierQuotation(
        rfq_id="rfq-1",
        supplier_id=supplier.id,
        quotation_number="QTN-1",
        status=SupplierQuotationStatus.ACCEPTED,
    )
    po_service.quotation_repo._repo._entities[quotation.id] = quotation  # type: ignore[attr-defined]
    return supplier.id, quotation.id
