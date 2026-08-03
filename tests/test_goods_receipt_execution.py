"""Tests for Goods Receipt Execution Integration (Sprint 4.1 M5 Phase 2).

Covers:
- The four goods receipt execution handlers (create / receive / complete / cancel)
- Goods receipt handler registration via ExecutionRegistry
- Full pipeline integration (intent → policy → execution)
- Domain event publishing and audit trail verification
"""

from __future__ import annotations

import json

import pytest

from app.capabilities.procurement.application.goods_receipt_handler import (
    GoodsReceiptCancelHandler,
    GoodsReceiptCompleteHandler,
    GoodsReceiptCreateHandler,
    GoodsReceiptReceiveHandler,
)
from app.capabilities.procurement.application.registration import (
    get_grn_handlers,
    register_grn_handlers,
)
from app.capabilities.procurement.domain.entities import Supplier, SupplierStatus, Warehouse
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.intents import (
    GOODS_RECEIPT_INTENT_TYPES,
    INTENT_TYPE_GOODS_RECEIPT_CANCEL,
    INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
    INTENT_TYPE_GOODS_RECEIPT_CREATE,
    INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
)
from app.capabilities.procurement.policy.registration import register_grn_rules
from app.capabilities.procurement.repositories.goods_receipt_repo import (
    GoodsReceiptRepository,
)
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.repositories.warehouse_repo import WarehouseRepository
from app.capabilities.procurement.services.goods_receipt_service import (
    GoodsReceiptService,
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

TODAY = "2026-01-15"


def _grn_item(
    po_item_id: str = "po-item-1",
    product_id: str = "prod-1",
    received: float = 10.0,
) -> dict:
    """A serialized goods receipt line item payload."""
    return {
        "po_item_id": po_item_id,
        "product_id": product_id,
        "description": "Widget",
        "quantity_ordered": 10.0,
        "quantity_received": received,
        "quantity_accepted": received,
        "quantity_rejected": 0.0,
        "unit": "ea",
    }


# ---------------------------------------------------------------------------
# Intent builders
# ---------------------------------------------------------------------------


def _create_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "supplier_id": "sup-1",
        "warehouse_id": "wh-1",
        "received_date": TODAY,
        "remarks": "",
        "items": json.dumps([_grn_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.goods_receipt.create", payload)


def _receive_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "grn_id": "grn-1",
        "grn_number": "GRN-20260115-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.goods_receipt.receive", payload)


def _complete_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "grn_id": "grn-1",
        "grn_number": "GRN-20260115-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.goods_receipt.complete", payload)


def _cancel_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "grn_id": "grn-1",
        "grn_number": "GRN-20260115-0001",
        "reason": "wrong goods received",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.goods_receipt.cancel", payload)


def _make_intent(
    intent_type: str,
    payload: dict[str, str],
    *,
    created_by: str = "user-1",
) -> Intent:
    """Create a typed goods receipt Intent for testing."""
    return Intent(
        intent_type=intent_type,
        description="Test goods receipt intent",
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
def grn_repo() -> GoodsReceiptRepository:
    return GoodsReceiptRepository()


@pytest.fixture
def po_repo() -> PurchaseOrderRepository:
    return PurchaseOrderRepository()


@pytest.fixture
def supplier_repo() -> SupplierRepository:
    return SupplierRepository()


@pytest.fixture
def warehouse_repo() -> WarehouseRepository:
    return WarehouseRepository()


@pytest.fixture
def grn_service(
    grn_repo: GoodsReceiptRepository,
    po_repo: PurchaseOrderRepository,
    supplier_repo: SupplierRepository,
    warehouse_repo: WarehouseRepository,
) -> GoodsReceiptService:
    return GoodsReceiptService(
        grn_repo=grn_repo,
        po_repo=po_repo,
        supplier_repo=supplier_repo,
        warehouse_repo=warehouse_repo,
    )


@pytest.fixture
def create_handler(
    grn_service: GoodsReceiptService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> GoodsReceiptCreateHandler:
    return GoodsReceiptCreateHandler(
        grn_service=grn_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def receive_handler(
    grn_service: GoodsReceiptService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> GoodsReceiptReceiveHandler:
    return GoodsReceiptReceiveHandler(
        grn_service=grn_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def complete_handler(
    grn_service: GoodsReceiptService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> GoodsReceiptCompleteHandler:
    return GoodsReceiptCompleteHandler(
        grn_service=grn_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def cancel_handler(
    grn_service: GoodsReceiptService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> GoodsReceiptCancelHandler:
    return GoodsReceiptCancelHandler(
        grn_service=grn_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def reference_data(grn_service: GoodsReceiptService) -> tuple[str, str, str]:
    """Seed an active supplier, active warehouse, and issued PO; return their IDs."""
    supplier_id, po_id, po_item_id = _seed_reference(grn_service)
    return supplier_id, po_id, po_item_id


# ===========================================================================
# 1. Execution handlers
# ===========================================================================


@pytest.mark.asyncio
class TestGoodsReceiptCreateHandler:
    async def test_successful_creation(
        self,
        create_handler: GoodsReceiptCreateHandler,
        grn_service: GoodsReceiptService,
        audit_service: AuditService,
        reference_data: tuple[str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id = reference_data
        intent = _create_intent(
            po_id=po_id,
            supplier_id=supplier_id,
            items=json.dumps([_grn_item(po_item_id=po_item_id)]),
        )
        result = await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "draft"
        assert result.output["grn_number"].startswith("GRN-")

        grn = await grn_service.grn_repo.get_by_id(result.output["grn_id"])
        assert grn is not None
        assert grn.is_draft
        assert grn.po_id == po_id

        started = audit_service.query(action="procurement.goods_receipt.create.execution.started")
        completed = audit_service.query(
            action="procurement.goods_receipt.create.execution.completed"
        )
        assert len(started) >= 1
        assert len(completed) >= 1

    async def test_publishes_created_event(
        self,
        create_handler: GoodsReceiptCreateHandler,
        event_bus: EventBus,
        reference_data: tuple[str, str, str],
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.goods_receipt.created", handler)

        supplier_id, po_id, po_item_id = reference_data
        intent = _create_intent(
            po_id=po_id,
            supplier_id=supplier_id,
            items=json.dumps([_grn_item(po_item_id=po_item_id)]),
        )
        await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert published == ["procurement.goods_receipt.created"]

    async def test_failed_creation_over_receipt(
        self,
        create_handler: GoodsReceiptCreateHandler,
        event_bus: EventBus,
        audit_service: AuditService,
        reference_data: tuple[str, str, str],
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.goods_receipt.create.failed", handler)

        supplier_id, po_id, po_item_id = reference_data
        intent = _create_intent(
            po_id=po_id,
            supplier_id=supplier_id,
            items=json.dumps([_grn_item(po_item_id=po_item_id, received=11.0)]),
        )
        result = await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.goods_receipt.create.failed"]
        assert audit_service.query(action="procurement.goods_receipt.create.execution.failed")

    async def test_handler_with_none_publisher(
        self,
        grn_service: GoodsReceiptService,
        audit_service: AuditService,
        reference_data: tuple[str, str, str],
    ) -> None:
        handler = GoodsReceiptCreateHandler(
            grn_service=grn_service,
            publisher=None,
            audit_service=audit_service,
        )
        supplier_id, po_id, po_item_id = reference_data
        intent = _create_intent(
            po_id=po_id,
            supplier_id=supplier_id,
            items=json.dumps([_grn_item(po_item_id=po_item_id)]),
        )
        result = await handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))
        assert result.success is True

    async def test_intent_type(self) -> None:
        assert GoodsReceiptCreateHandler().intent_type == INTENT_TYPE_GOODS_RECEIPT_CREATE


@pytest.mark.asyncio
class TestGoodsReceiptReceiveHandler:
    async def _make_draft(
        self,
        create_handler: GoodsReceiptCreateHandler,
        reference_data: tuple[str, str, str],
    ) -> str:
        supplier_id, po_id, po_item_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                items=json.dumps([_grn_item(po_item_id=po_item_id)]),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        return created.output["grn_id"]

    async def test_receive(
        self,
        create_handler: GoodsReceiptCreateHandler,
        receive_handler: GoodsReceiptReceiveHandler,
        grn_service: GoodsReceiptService,
        event_bus: EventBus,
        reference_data: tuple[str, str, str],
    ) -> None:
        grn_id = await self._make_draft(create_handler, reference_data)

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.goods_receipt.received", handler)

        intent = _receive_intent(grn_id=grn_id)
        result = await receive_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "received"
        assert result.output["grn_id"] == grn_id
        assert published == ["procurement.goods_receipt.received"]

        grn = await grn_service.grn_repo.get_by_id(grn_id)
        assert grn is not None
        assert grn.is_received

    async def test_failed_receive_missing_grn(
        self,
        receive_handler: GoodsReceiptReceiveHandler,
        event_bus: EventBus,
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.goods_receipt.receive.failed", handler)

        intent = _receive_intent(grn_id="missing")
        result = await receive_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.goods_receipt.receive.failed"]

    async def test_failed_receive_wrong_state(
        self,
        create_handler: GoodsReceiptCreateHandler,
        receive_handler: GoodsReceiptReceiveHandler,
        reference_data: tuple[str, str, str],
    ) -> None:
        grn_id = await self._make_draft(create_handler, reference_data)
        await receive_handler.handle(
            _receive_intent(grn_id=grn_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        result = await receive_handler.handle(
            _receive_intent(grn_id=grn_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        assert result.success is False

    async def test_intent_type(self) -> None:
        assert GoodsReceiptReceiveHandler().intent_type == INTENT_TYPE_GOODS_RECEIPT_RECEIVE


@pytest.mark.asyncio
class TestGoodsReceiptCompleteHandler:
    async def test_complete(
        self,
        create_handler: GoodsReceiptCreateHandler,
        receive_handler: GoodsReceiptReceiveHandler,
        complete_handler: GoodsReceiptCompleteHandler,
        grn_service: GoodsReceiptService,
        event_bus: EventBus,
        reference_data: tuple[str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                items=json.dumps([_grn_item(po_item_id=po_item_id)]),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        grn_id = created.output["grn_id"]
        await receive_handler.handle(
            _receive_intent(grn_id=grn_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.goods_receipt.completed", handler)

        intent = _complete_intent(grn_id=grn_id)
        result = await complete_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "completed"
        assert published == ["procurement.goods_receipt.completed"]

        grn = await grn_service.grn_repo.get_by_id(grn_id)
        assert grn is not None
        assert grn.is_completed

    async def test_failed_complete_draft(
        self,
        create_handler: GoodsReceiptCreateHandler,
        complete_handler: GoodsReceiptCompleteHandler,
        event_bus: EventBus,
        reference_data: tuple[str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                items=json.dumps([_grn_item(po_item_id=po_item_id)]),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        grn_id = created.output["grn_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.goods_receipt.complete.failed", handler)

        intent = _complete_intent(grn_id=grn_id)
        result = await complete_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.goods_receipt.complete.failed"]

    async def test_intent_type(self) -> None:
        assert GoodsReceiptCompleteHandler().intent_type == INTENT_TYPE_GOODS_RECEIPT_COMPLETE


@pytest.mark.asyncio
class TestGoodsReceiptCancelHandler:
    async def test_cancel_from_draft(
        self,
        create_handler: GoodsReceiptCreateHandler,
        cancel_handler: GoodsReceiptCancelHandler,
        grn_service: GoodsReceiptService,
        event_bus: EventBus,
        reference_data: tuple[str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                items=json.dumps([_grn_item(po_item_id=po_item_id)]),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        grn_id = created.output["grn_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.goods_receipt.cancelled", handler)

        intent = _cancel_intent(grn_id=grn_id)
        result = await cancel_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "cancelled"
        assert result.output["reason"] == "wrong goods received"
        assert published == ["procurement.goods_receipt.cancelled"]

        grn = await grn_service.grn_repo.get_by_id(grn_id)
        assert grn is not None
        assert grn.is_cancelled

    async def test_cancel_from_received(
        self,
        create_handler: GoodsReceiptCreateHandler,
        receive_handler: GoodsReceiptReceiveHandler,
        cancel_handler: GoodsReceiptCancelHandler,
        reference_data: tuple[str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                items=json.dumps([_grn_item(po_item_id=po_item_id)]),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        grn_id = created.output["grn_id"]
        await receive_handler.handle(
            _receive_intent(grn_id=grn_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        result = await cancel_handler.handle(
            _cancel_intent(grn_id=grn_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        assert result.success is True
        assert result.output["status"] == "cancelled"

    async def test_failed_cancel_completed(
        self,
        create_handler: GoodsReceiptCreateHandler,
        receive_handler: GoodsReceiptReceiveHandler,
        complete_handler: GoodsReceiptCompleteHandler,
        cancel_handler: GoodsReceiptCancelHandler,
        event_bus: EventBus,
        reference_data: tuple[str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                items=json.dumps([_grn_item(po_item_id=po_item_id)]),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        grn_id = created.output["grn_id"]
        await receive_handler.handle(
            _receive_intent(grn_id=grn_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        await complete_handler.handle(
            _complete_intent(grn_id=grn_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.goods_receipt.cancel.failed", handler)

        intent = _cancel_intent(grn_id=grn_id)
        result = await cancel_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.goods_receipt.cancel.failed"]

    async def test_intent_type(self) -> None:
        assert GoodsReceiptCancelHandler().intent_type == INTENT_TYPE_GOODS_RECEIPT_CANCEL


# ===========================================================================
# 2. Handler registration
# ===========================================================================


class TestGoodsReceiptHandlerRegistration:
    def test_get_grn_handlers_returns_four_sorted(self) -> None:
        handlers = get_grn_handlers()
        assert len(handlers) == 4
        assert [h.priority for h in handlers] == sorted(h.priority for h in handlers)
        assert {h.intent_type for h in handlers} == set(GOODS_RECEIPT_INTENT_TYPES)

    def test_register_grn_handlers(self) -> None:
        registry = ExecutionRegistry()
        intent_types = register_grn_handlers(registry)
        assert len(intent_types) == 4
        assert registry.count() == 4
        assert set(intent_types) == set(GOODS_RECEIPT_INTENT_TYPES)
        for intent_type in intent_types:
            assert registry.has(intent_type)
            assert registry.resolve(intent_type) is not None

    def test_duplicate_registration_raises(self) -> None:
        registry = ExecutionRegistry()
        register_grn_handlers(registry)
        with pytest.raises(ExecutionHandlerConflictError):
            registry.register(GoodsReceiptCreateHandler())

    def test_all_handlers_exported(self) -> None:
        from app.capabilities.procurement import application as application_pkg

        for cls in (
            GoodsReceiptCreateHandler,
            GoodsReceiptReceiveHandler,
            GoodsReceiptCompleteHandler,
            GoodsReceiptCancelHandler,
        ):
            assert getattr(application_pkg.goods_receipt_handler, cls.__name__) is cls


# ===========================================================================
# 3. Full pipeline integration (intent → policy → execution)
# ===========================================================================


@pytest.mark.asyncio
class TestGoodsReceiptPipelineIntegration:
    @pytest.fixture
    def policy_registry(self) -> PolicyRegistry:
        registry = PolicyRegistry()
        register_grn_rules(registry)
        return registry

    async def _run_intent(
        self,
        *,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        execution_engine: ExecutionEngine,
        config: dict[str, object],
        intent_type: str,
        description: str,
        action_payload: dict[str, str],
    ):
        intent = await intent_engine.create_intent(
            intent_type=intent_type,
            description=description,
            source=IntentSource.USER,
            created_by="user-1",
            action_payload=action_payload,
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
        await intent_state_machine.transition(intent, "complete")
        return intent, result

    async def test_create_receive_complete_pipeline(
        self,
        policy_registry: PolicyRegistry,
        grn_service: GoodsReceiptService,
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
        register_grn_handlers(
            execution_registry,
            grn_service=grn_service,
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        execution_engine = ExecutionEngine(
            registry=execution_registry,
            publisher=domain_publisher,
            audit_service=audit_service,
        )

        supplier_id, po_id, po_item_id = _seed_reference(grn_service)

        config: dict[str, object] = {
            "po_repo": grn_service.po_repo,
            "supplier_repo": grn_service.supplier_repo,
            "grn_repo": grn_service.grn_repo,
        }

        _, create_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.goods_receipt.create",
            description="Create goods receipt",
            action_payload={
                "po_id": po_id,
                "supplier_id": supplier_id,
                "warehouse_id": "wh-1",
                "received_date": TODAY,
                "items": json.dumps([_grn_item(po_item_id=po_item_id)]),
            },
        )
        assert create_result.output["status"] == "draft"
        grn_id = create_result.output["grn_id"]

        _, receive_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.goods_receipt.receive",
            description="Receive goods receipt",
            action_payload={"grn_id": grn_id},
        )
        assert receive_result.output["status"] == "received"

        _, complete_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.goods_receipt.complete",
            description="Complete goods receipt",
            action_payload={"grn_id": grn_id},
        )
        assert complete_result.output["status"] == "completed"

        grn = await grn_service.grn_repo.get_by_id(grn_id)
        assert grn is not None
        assert grn.is_completed

        actions = [e.action for e in audit_service.get_recent(limit=100)]
        assert any(
            a == "procurement.goods_receipt.complete.execution.completed" for a in actions
        )

    async def test_create_then_cancel_pipeline(
        self,
        policy_registry: PolicyRegistry,
        grn_service: GoodsReceiptService,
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
        register_grn_handlers(
            execution_registry,
            grn_service=grn_service,
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        execution_engine = ExecutionEngine(
            registry=execution_registry,
            publisher=domain_publisher,
            audit_service=audit_service,
        )

        supplier_id, po_id, po_item_id = _seed_reference(grn_service)

        config: dict[str, object] = {
            "po_repo": grn_service.po_repo,
            "supplier_repo": grn_service.supplier_repo,
            "grn_repo": grn_service.grn_repo,
        }

        _, create_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.goods_receipt.create",
            description="Create goods receipt",
            action_payload={
                "po_id": po_id,
                "supplier_id": supplier_id,
                "warehouse_id": "wh-1",
                "received_date": TODAY,
                "items": json.dumps([_grn_item(po_item_id=po_item_id)]),
            },
        )
        grn_id = create_result.output["grn_id"]

        _, cancel_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.goods_receipt.cancel",
            description="Cancel goods receipt",
            action_payload={"grn_id": grn_id, "reason": "no longer required"},
        )
        assert cancel_result.output["status"] == "cancelled"

        grn = await grn_service.grn_repo.get_by_id(grn_id)
        assert grn is not None
        assert grn.is_cancelled


def _seed_reference(grn_service: GoodsReceiptService) -> tuple[str, str, str]:
    """Seed an active supplier, active warehouse, and issued PO for the given service."""
    supplier = Supplier(company_name="Acme Corp", status=SupplierStatus.ACTIVE)
    grn_service.supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
    warehouse = Warehouse(name="Main Warehouse", code="MAIN", id="wh-1")
    grn_service.warehouse_repo._repo._entities[warehouse.id] = warehouse  # type: ignore[attr-defined]
    po_item = PurchaseOrderItem(
        product_id="prod-1",
        description="Widget",
        quantity=10.0,
        unit_price=5.0,
    )
    po = PurchaseOrder(
        po_number="PO-20260101-0001",
        supplier_id=supplier.id,
        status=PurchaseOrderStatus.ISSUED,
        items=[po_item],
    )
    grn_service.po_repo._repo._entities[po.id] = po  # type: ignore[attr-defined]
    return supplier.id, po.id, po_item.id
