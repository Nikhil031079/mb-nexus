"""Tests for Inventory Intent Integration (Sprint 3 M2).

Covers:
- Inventory intent domain events
- ProductExistsRule policy rule
- InventoryIntentHandler
- Full pipeline integration (adjust_stock endpoint)
- Audit trail verification
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from app.capabilities.inventory.application.intent_handler import ExecutionResult, InventoryIntentHandler
from app.capabilities.inventory.domain.entities import (
    AdjustmentReason,
    InventoryItem,
    Product,
    ProductStatus,
)
from app.capabilities.inventory.events.domain_events import (
    InventoryStockAdjusted,
    InventoryStockAdjustmentFailed,
    InventoryStockAdjustmentRequested,
)
from app.capabilities.inventory.policy.product_exists_rule import ProductExistsRule
from app.capabilities.inventory.repositories.product_repo import ProductRepository
from app.capabilities.inventory.repositories.stock_repo import (
    InventoryItemRepository,
    StockAdjustmentRepository,
    StockMovementRepository,
)
from app.capabilities.inventory.services.stock_service import StockService
from app.core.audit.service import AuditService
from app.core.events.bus import EventBus
from app.core.events.domain import DomainEvent
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.events.serializer import EventSerializer
from app.core.intent.enums import IntentPriority, IntentSource, IntentStatus
from app.core.intent.engine import IntentEngine
from app.core.intent.models import Intent
from app.core.intent.processor import IntentProcessor
from app.core.intent.repository import IntentRepository
from app.core.intent.state_machine import IntentStateMachine
from app.core.policy.context import PolicyContext
from app.core.policy.decision import DecisionValue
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
def stock_service() -> StockService:
    return StockService(
        item_repo=InventoryItemRepository(),
        movement_repo=StockMovementRepository(),
        adjustment_repo=StockAdjustmentRepository(),
    )


@pytest.fixture
def product_repo() -> ProductRepository:
    return ProductRepository()


@pytest.fixture
def intent_handler(
    stock_service: StockService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> InventoryIntentHandler:
    return InventoryIntentHandler(
        stock_service=stock_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


def _make_intent(
    *,
    intent_type: str = "inventory.stock_adjustment",
    status: IntentStatus = IntentStatus.DRAFT,
    product_id: str = "prod-001",
    quantity: str = "50",
    reason: str = "correction",
    notes: str = "",
    created_by: str = "user-1",
) -> Intent:
    """Create an Intent for testing."""
    return Intent(
        intent_type=intent_type,
        description="Test stock adjustment",
        source=IntentSource.USER,
        status=status,
        priority=IntentPriority.NORMAL,
        created_by=created_by,
        tenant_id="t-1",
        action_payload={
            "product_id": product_id,
            "quantity": quantity,
            "adjustment_type": "stock_adjust",
            "reason": reason,
            "notes": notes,
        },
        metadata={"request_source": "test"},
    )


# ===========================================================================
# 1. Domain Events
# ===========================================================================


class TestInventoryStockAdjustmentRequested:
    """Tests for the InventoryStockAdjustmentRequested event."""

    def test_is_domain_event(self):
        assert issubclass(InventoryStockAdjustmentRequested, DomainEvent)

    def test_event_type(self):
        e = InventoryStockAdjustmentRequested()
        assert e.event_type == "inventory.stock_adjustment.requested"

    def test_frozen(self):
        e = InventoryStockAdjustmentRequested(intent_id="i1", product_id="p1")
        with pytest.raises(AttributeError):
            e.intent_id = "other"  # type: ignore[misc]

    def test_fields(self):
        e = InventoryStockAdjustmentRequested(
            intent_id="i-1",
            product_id="p-1",
            quantity=25.0,
            adjustment_type="stock_adjust",
            reason="correction",
            aggregate_type="inventory",
            aggregate_id="p-1",
        )
        assert e.intent_id == "i-1"
        assert e.product_id == "p-1"
        assert e.quantity == 25.0
        assert e.adjustment_type == "stock_adjust"
        assert e.reason == "correction"
        assert e.aggregate_type == "inventory"
        assert e.aggregate_id == "p-1"

    def test_defaults(self):
        e = InventoryStockAdjustmentRequested()
        assert e.intent_id == ""
        assert e.product_id == ""
        assert e.quantity == 0.0
        assert e.adjustment_type == ""
        assert e.reason == ""


class TestInventoryStockAdjusted:
    """Tests for the InventoryStockAdjusted event."""

    def test_is_domain_event(self):
        assert issubclass(InventoryStockAdjusted, DomainEvent)

    def test_event_type(self):
        e = InventoryStockAdjusted()
        assert e.event_type == "inventory.stock_adjustment.adjusted"

    def test_frozen(self):
        e = InventoryStockAdjusted(intent_id="i1")
        with pytest.raises(AttributeError):
            e.intent_id = "other"  # type: ignore[misc]

    def test_fields(self):
        e = InventoryStockAdjusted(
            intent_id="i-1",
            product_id="p-1",
            previous_quantity=10.0,
            new_quantity=50.0,
            adjustment_id="adj-1",
        )
        assert e.intent_id == "i-1"
        assert e.product_id == "p-1"
        assert e.previous_quantity == 10.0
        assert e.new_quantity == 50.0
        assert e.adjustment_id == "adj-1"


class TestInventoryStockAdjustmentFailed:
    """Tests for the InventoryStockAdjustmentFailed event."""

    def test_is_domain_event(self):
        assert issubclass(InventoryStockAdjustmentFailed, DomainEvent)

    def test_event_type(self):
        e = InventoryStockAdjustmentFailed()
        assert e.event_type == "inventory.stock_adjustment.failed"

    def test_frozen(self):
        e = InventoryStockAdjustmentFailed(intent_id="i1")
        with pytest.raises(AttributeError):
            e.intent_id = "other"  # type: ignore[misc]

    def test_fields(self):
        e = InventoryStockAdjustmentFailed(
            intent_id="i-1",
            product_id="p-1",
            error="Product not found",
        )
        assert e.intent_id == "i-1"
        assert e.product_id == "p-1"
        assert e.error == "Product not found"


# ===========================================================================
# 2. ProductExistsRule
# ===========================================================================


class TestProductExistsRule:
    """Tests for the ProductExistsRule policy rule."""

    def test_name(self):
        rule = ProductExistsRule()
        assert rule.name == "product_exists"

    def test_priority(self):
        rule = ProductExistsRule()
        assert rule.priority == 60

    def test_no_intent_warns(self):
        rule = ProductExistsRule()
        ctx = PolicyContext(intent=None)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.WARNING

    def test_non_stock_adjustment_skipped(self):
        rule = ProductExistsRule()
        intent = _make_intent(intent_type="order.create")
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.SKIPPED

    def test_no_product_id_fails(self):
        rule = ProductExistsRule()
        intent = Intent(
            intent_type="inventory.stock_adjustment",
            action_payload={"quantity": "10"},
        )
        ctx = PolicyContext(intent=intent)
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.FAIL
        assert "product_id" in result.message

    def test_no_repo_skipped(self):
        rule = ProductExistsRule()
        intent = _make_intent(product_id="prod-001")
        ctx = PolicyContext(intent=intent, configuration={})
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.SKIPPED
        assert "product_repo" in result.message

    def test_product_exists_passes(self):
        rule = ProductExistsRule()
        product = Product(sku="SKU1", name="Test Product", id="prod-001")
        repo = ProductRepository()
        repo._repo._entities["prod-001"] = product
        intent = _make_intent(product_id="prod-001")
        ctx = PolicyContext(intent=intent, configuration={"product_repo": repo})
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.PASS
        assert "exists" in result.message

    def test_product_not_exists_fails(self):
        rule = ProductExistsRule()
        repo = ProductRepository()
        intent = _make_intent(product_id="nonexistent")
        ctx = PolicyContext(intent=intent, configuration={"product_repo": repo})
        result = rule.evaluate(ctx)
        assert result.status == RuleStatus.FAIL
        assert "does not exist" in result.message


# ===========================================================================
# 3. InventoryIntentHandler
# ===========================================================================


class TestInventoryIntentHandler:
    """Tests for the InventoryIntentHandler."""

    @pytest.mark.asyncio
    async def test_successful_adjustment(
        self,
        intent_handler: InventoryIntentHandler,
        stock_service: StockService,
        audit_service: AuditService,
    ):
        product_id = "prod-001"
        await stock_service.get_or_create_item(product_id, low_stock_level=5.0, reorder_level=10.0)
        intent = _make_intent(product_id=product_id, quantity="50", reason="correction")
        from app.core.policy.decision import PolicyDecision

        decision = PolicyDecision(decision=DecisionValue.ALLOW)

        result = await intent_handler.handle(intent, decision)

        assert result.success is True
        assert result.product_id == product_id
        assert result.new_quantity == 50.0
        assert result.adjustment_id != ""

        audit_entries = audit_service.query(action="inventory.intent")
        assert len(audit_entries) >= 2
        assert any(e.action == "inventory.intent.execution.started" for e in audit_entries)
        assert any(e.action == "inventory.intent.execution.completed" for e in audit_entries)

    @pytest.mark.asyncio
    async def test_failed_adjustment_negative_quantity(
        self,
        intent_handler: InventoryIntentHandler,
        audit_service: AuditService,
    ):
        intent = _make_intent(product_id="prod-001", quantity="-5", reason="correction")
        from app.core.policy.decision import PolicyDecision

        decision = PolicyDecision(decision=DecisionValue.ALLOW)

        result = await intent_handler.handle(intent, decision)

        assert result.success is False
        assert result.error != ""
        assert audit_service.query(action="inventory.intent.execution.failed")

    @pytest.mark.asyncio
    async def test_publishes_adjusted_event(
        self,
        intent_handler: InventoryIntentHandler,
        stock_service: StockService,
        event_bus: EventBus,
    ):
        product_id = "prod-002"
        await stock_service.get_or_create_item(product_id, low_stock_level=5.0, reorder_level=10.0)
        intent = _make_intent(product_id=product_id, quantity="30", reason="correction")

        published_event_types: list[str] = []

        def handler(event):
            published_event_types.append(event.event_type)

        event_bus.subscribe("inventory.stock_adjustment.adjusted", handler)

        from app.core.policy.decision import PolicyDecision

        decision = PolicyDecision(decision=DecisionValue.ALLOW)
        await intent_handler.handle(intent, decision)

        assert len(published_event_types) == 1
        assert published_event_types[0] == "inventory.stock_adjustment.adjusted"

    @pytest.mark.asyncio
    async def test_publishes_failed_event_on_error(
        self,
        intent_handler: InventoryIntentHandler,
        event_bus: EventBus,
    ):
        intent = _make_intent(product_id="prod-err", quantity="-10", reason="correction")

        published_event_types: list[str] = []

        def handler(event):
            published_event_types.append(event.event_type)

        event_bus.subscribe("inventory.stock_adjustment.failed", handler)

        from app.core.policy.decision import PolicyDecision

        decision = PolicyDecision(decision=DecisionValue.ALLOW)
        await intent_handler.handle(intent, decision)

        assert len(published_event_types) == 1
        assert published_event_types[0] == "inventory.stock_adjustment.failed"

    @pytest.mark.asyncio
    async def test_handler_with_none_publisher(self, stock_service: StockService, audit_service: AuditService):
        handler = InventoryIntentHandler(
            stock_service=stock_service,
            publisher=None,
            audit_service=audit_service,
        )
        intent = _make_intent(product_id="prod-001", quantity="5", reason="correction")
        await stock_service.get_or_create_item("prod-001", low_stock_level=5.0, reorder_level=10.0)

        from app.core.policy.decision import PolicyDecision

        decision = PolicyDecision(decision=DecisionValue.ALLOW)
        result = await handler.handle(intent, decision)
        assert result.success is True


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
# 4. Integration: Full pipeline via API endpoint
# ===========================================================================


class TestAdjustStockPipelineIntegration:
    """Integration tests for the stock adjustment intent pipeline."""

    @pytest.mark.asyncio
    async def test_full_pipeline_success(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        intent_handler: InventoryIntentHandler,
        policy_registry: PolicyRegistry,
        stock_service: StockService,
        product_repo: ProductRepository,
    ):
        product = Product(sku="SKU-INT-1", name="Integration Product", id="prod-int-1")
        await product_repo.add(product)
        policy_registry.register(ProductExistsRule())

        intent = await intent_engine.create_intent(
            intent_type="inventory.stock_adjustment",
            description="Integration test adjustment",
            source=IntentSource.USER,
            created_by="test-user",
            action_payload={
                "product_id": "prod-int-1",
                "quantity": "100",
                "adjustment_type": "stock_adjust",
                "reason": "correction",
                "notes": "integration test",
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
            configuration={"product_repo": product_repo},
        )
        assert decision.is_allowed

        approve_result = await intent_state_machine.transition(intent, "approve")
        assert approve_result.success

        exec_result = await intent_state_machine.transition(intent, "execute")
        assert exec_result.success

        handler_result = await intent_handler.handle(intent, decision)
        assert handler_result.success
        assert handler_result.new_quantity == 100.0

        complete_result = await intent_state_machine.transition(intent, "complete")
        assert complete_result.success

        persisted = await intent_repo_get(intent_engine, intent.intent_id)
        assert persisted.status == IntentStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_full_pipeline_product_not_found(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        intent_handler: InventoryIntentHandler,
        policy_registry: PolicyRegistry,
        product_repo: ProductRepository,
    ):
        policy_registry.register(ProductExistsRule())

        intent = await intent_engine.create_intent(
            intent_type="inventory.stock_adjustment",
            description="Test missing product",
            source=IntentSource.USER,
            created_by="test-user",
            action_payload={
                "product_id": "nonexistent",
                "quantity": "10",
                "adjustment_type": "stock_adjust",
                "reason": "correction",
            },
            metadata={},
        )

        await intent_state_machine.transition(intent, "submit")
        validation = await intent_processor.process(intent)
        assert validation.is_valid

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"product_repo": product_repo},
        )
        assert decision.is_denied

        reject_result = await intent_state_machine.transition(intent, "reject", payload={"reason": decision.explanation})
        assert reject_result.success

        persisted = await intent_repo_get(intent_engine, intent.intent_id)
        assert persisted.status == IntentStatus.REJECTED

    @pytest.mark.asyncio
    async def test_full_pipeline_audit_trail(
        self,
        intent_engine: IntentEngine,
        intent_processor: IntentProcessor,
        intent_state_machine: IntentStateMachine,
        policy_engine: PolicyEngine,
        intent_handler: InventoryIntentHandler,
        policy_registry: PolicyRegistry,
        audit_service: AuditService,
        stock_service: StockService,
        product_repo: ProductRepository,
    ):
        product = Product(sku="SKU-AUD", name="Audit Product", id="prod-aud")
        await product_repo.add(product)
        policy_registry.register(ProductExistsRule())

        intent = await intent_engine.create_intent(
            intent_type="inventory.stock_adjustment",
            description="Audit test",
            source=IntentSource.USER,
            created_by="audit-user",
            action_payload={
                "product_id": "prod-aud",
                "quantity": "25",
                "adjustment_type": "stock_adjust",
                "reason": "cycle_count",
            },
            metadata={},
        )

        await intent_state_machine.transition(intent, "submit")
        await intent_processor.process(intent)
        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            configuration={"product_repo": product_repo},
        )
        await intent_state_machine.transition(intent, "approve")
        await intent_state_machine.transition(intent, "execute")
        await intent_handler.handle(intent, decision)
        await intent_state_machine.transition(intent, "complete")

        all_entries = audit_service.get_recent(limit=50)
        intent_entries = [e for e in all_entries if e.resource_id == intent.intent_id or e.user_id == "audit-user"]
        actions = [e.action for e in intent_entries]
        assert "intent.created" in actions or any("intent" in a for a in actions)

    @pytest.mark.asyncio
    async def test_pipeline_event_publishing(
        self,
        intent_engine: IntentEngine,
        event_bus: EventBus,
    ):
        published: list[str] = []

        def on_requested(event):
            published.append(event.event_type)

        def on_adjusted(event):
            published.append(event.event_type)

        event_bus.subscribe("inventory.stock_adjustment.requested", on_requested)
        event_bus.subscribe("inventory.stock_adjustment.adjusted", on_adjusted)

        intent_engine.publisher.publish(
            InventoryStockAdjustmentRequested(
                intent_id="i-test",
                product_id="p-test",
                quantity=10.0,
                adjustment_type="stock_adjust",
                reason="test",
                aggregate_type="inventory",
                aggregate_id="p-test",
            )
        )

        intent_engine.publisher.publish(
            InventoryStockAdjusted(
                intent_id="i-test",
                product_id="p-test",
                previous_quantity=5.0,
                new_quantity=10.0,
                adjustment_id="adj-test",
                aggregate_type="inventory",
                aggregate_id="p-test",
            )
        )

        assert len(published) == 2
        assert published[0] == "inventory.stock_adjustment.requested"
        assert published[1] == "inventory.stock_adjustment.adjusted"


# ===========================================================================
# 5. Existing API tests (via TestClient)
# ===========================================================================


class TestAdjustStockAPIPipeline:
    """Tests for the stock adjustment endpoint with intent pipeline."""

    @pytest.mark.asyncio
    async def test_adjust_stock_via_api(self):
        from app.capabilities.inventory.api import routes
        from app.capabilities.inventory.services.inventory_service import InventoryService
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient

        svc = InventoryService()
        product = await svc.products.create(sku="API-SKU", name="API Product")
        await svc.stock.get_or_create_item(product.id, low_stock_level=5.0, reorder_level=10.0)

        routes.set_service(svc)
        routes._intent_engine = None
        routes._intent_processor = None
        routes._intent_state_machine = None
        routes._policy_engine = None
        routes._intent_handler = None
        routes._event_bus = None
        routes._intent_repo = None
        routes._policy_registry = None

        app = FastAPI()
        app.include_router(routes.router)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/api/v1/inventory/stock/{product.id}/adjust",
                json={
                    "new_quantity": 75,
                    "reason": "cycle_count",
                    "user_id": "api-user",
                    "notes": "API integration test",
                },
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["product_id"] == product.id
        assert body["data"]["new_quantity"] == 75.0
        assert "intent_id" in body["data"]

    @pytest.mark.asyncio
    async def test_adjust_stock_missing_quantity(self):
        from app.capabilities.inventory.api import routes
        from app.capabilities.inventory.services.inventory_service import InventoryService
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient

        svc = InventoryService()
        product = await svc.products.create(sku="MISS-Q", name="Missing Qty")
        routes.set_service(svc)
        routes._intent_engine = None
        routes._intent_processor = None
        routes._intent_state_machine = None
        routes._policy_engine = None
        routes._intent_handler = None
        routes._event_bus = None
        routes._intent_repo = None
        routes._policy_registry = None

        app = FastAPI()
        app.include_router(routes.router)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                f"/api/v1/inventory/stock/{product.id}/adjust",
                json={"reason": "correction"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is False
        assert "new_quantity" in body["error"] or "Missing" in body["error"]

    @pytest.mark.asyncio
    async def test_adjust_stock_product_not_found_via_api(self):
        from app.capabilities.inventory.api import routes
        from app.capabilities.inventory.services.inventory_service import InventoryService
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient

        svc = InventoryService()
        routes.set_service(svc)
        routes._intent_engine = None
        routes._intent_processor = None
        routes._intent_state_machine = None
        routes._policy_engine = None
        routes._intent_handler = None
        routes._event_bus = None
        routes._intent_repo = None
        routes._policy_registry = None

        app = FastAPI()
        app.include_router(routes.router)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/inventory/stock/nonexistent-product/adjust",
                json={"new_quantity": 10, "reason": "correction"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is False


# ===========================================================================
# Helpers
# ===========================================================================


async def intent_repo_get(engine: IntentEngine, intent_id: str) -> Intent:
    return await engine.repository.get_by_id_required(intent_id)
