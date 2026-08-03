"""Tests for Vendor Invoice Execution Integration (Sprint 4.1 M6 Phase 2).

Covers:
- The four vendor invoice execution handlers (create / approve / pay / cancel)
- Vendor invoice handler registration via ExecutionRegistry
- Full pipeline integration (intent → policy → execution)
- Domain event publishing and audit trail verification
"""

from __future__ import annotations

import json

import pytest

from app.capabilities.procurement.application.registration import (
    get_vendor_invoice_handlers,
    register_vendor_invoice_handlers,
)
from app.capabilities.procurement.application.vendor_invoice_handler import (
    VendorInvoiceApproveHandler,
    VendorInvoiceCancelHandler,
    VendorInvoiceCreateHandler,
    VendorInvoicePayHandler,
)
from app.capabilities.procurement.domain.entities import Supplier, SupplierStatus
from app.capabilities.procurement.domain.goods_receipt import (
    GoodsReceipt,
    GoodsReceiptStatus,
)
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_VENDOR_INVOICE_APPROVE,
    INTENT_TYPE_VENDOR_INVOICE_CANCEL,
    INTENT_TYPE_VENDOR_INVOICE_CREATE,
    INTENT_TYPE_VENDOR_INVOICE_PAY,
    VENDOR_INVOICE_INTENT_TYPES,
)
from app.capabilities.procurement.policy.registration import (
    register_vendor_invoice_rules,
)
from app.capabilities.procurement.repositories.goods_receipt_repo import (
    GoodsReceiptRepository,
)
from app.capabilities.procurement.repositories.purchase_order_repo import (
    PurchaseOrderRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.repositories.vendor_invoice_repo import (
    VendorInvoiceRepository,
)
from app.capabilities.procurement.services.vendor_invoice_service import (
    VendorInvoiceService,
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


def _inv_item(
    po_item_id: str = "po-item-1",
    product_id: str = "prod-1",
    quantity: float = 10.0,
    unit_price: float = 5.0,
    tax_rate: float = 10.0,
) -> dict:
    """A serialized vendor invoice line item payload."""
    return {
        "po_item_id": po_item_id,
        "product_id": product_id,
        "description": "Widget",
        "quantity": quantity,
        "unit_price": unit_price,
        "tax_rate": tax_rate,
        "remarks": "",
    }


# ---------------------------------------------------------------------------
# Intent builders
# ---------------------------------------------------------------------------


def _create_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "po_id": "po-1",
        "supplier_id": "sup-1",
        "grn_id": "grn-1",
        "invoice_date": TODAY,
        "due_date": "2026-02-15",
        "currency": "USD",
        "discounts": "0",
        "remarks": "",
        "items": json.dumps([_inv_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.vendor_invoice.create", payload)


def _approve_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "invoice_id": "inv-1",
        "invoice_number": "INV-20260115-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.vendor_invoice.approve", payload)


def _pay_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "invoice_id": "inv-1",
        "invoice_number": "INV-20260115-0001",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.vendor_invoice.pay", payload)


def _cancel_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "invoice_id": "inv-1",
        "invoice_number": "INV-20260115-0001",
        "reason": "duplicate invoice",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.vendor_invoice.cancel", payload)


def _make_intent(
    intent_type: str,
    payload: dict[str, str],
    *,
    created_by: str = "user-1",
) -> Intent:
    """Create a typed vendor invoice Intent for testing."""
    return Intent(
        intent_type=intent_type,
        description="Test vendor invoice intent",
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
def invoice_repo() -> VendorInvoiceRepository:
    return VendorInvoiceRepository()


@pytest.fixture
def po_repo() -> PurchaseOrderRepository:
    return PurchaseOrderRepository()


@pytest.fixture
def supplier_repo() -> SupplierRepository:
    return SupplierRepository()


@pytest.fixture
def grn_repo() -> GoodsReceiptRepository:
    return GoodsReceiptRepository()


@pytest.fixture
def invoice_service(
    invoice_repo: VendorInvoiceRepository,
    po_repo: PurchaseOrderRepository,
    supplier_repo: SupplierRepository,
    grn_repo: GoodsReceiptRepository,
) -> VendorInvoiceService:
    return VendorInvoiceService(
        invoice_repo=invoice_repo,
        po_repo=po_repo,
        supplier_repo=supplier_repo,
        grn_repo=grn_repo,
    )


@pytest.fixture
def create_handler(
    invoice_service: VendorInvoiceService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> VendorInvoiceCreateHandler:
    return VendorInvoiceCreateHandler(
        invoice_service=invoice_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def approve_handler(
    invoice_service: VendorInvoiceService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> VendorInvoiceApproveHandler:
    return VendorInvoiceApproveHandler(
        invoice_service=invoice_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def pay_handler(
    invoice_service: VendorInvoiceService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> VendorInvoicePayHandler:
    return VendorInvoicePayHandler(
        invoice_service=invoice_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def cancel_handler(
    invoice_service: VendorInvoiceService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> VendorInvoiceCancelHandler:
    return VendorInvoiceCancelHandler(
        invoice_service=invoice_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def reference_data(invoice_service: VendorInvoiceService) -> tuple[str, str, str, str]:
    """Seed an active supplier, issued PO, and received GRN; return their IDs."""
    supplier_id, po_id, po_item_id, grn_id = _seed_reference(invoice_service)
    return supplier_id, po_id, po_item_id, grn_id


# ===========================================================================
# 1. Execution handlers
# ===========================================================================


@pytest.mark.asyncio
class TestVendorInvoiceCreateHandler:
    async def test_successful_creation(
        self,
        create_handler: VendorInvoiceCreateHandler,
        invoice_service: VendorInvoiceService,
        audit_service: AuditService,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id, grn_id = reference_data
        intent = _create_intent(
            po_id=po_id,
            supplier_id=supplier_id,
            grn_id=grn_id,
            items=json.dumps(
                [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
            ),
        )
        result = await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "draft"
        assert result.output["invoice_number"].startswith("INV-")

        invoice = await invoice_service.invoice_repo.get_by_id(result.output["invoice_id"])
        assert invoice is not None
        assert invoice.is_draft
        assert invoice.po_id == po_id
        assert invoice.grn_id == grn_id

        started = audit_service.query(action="procurement.vendor_invoice.create.execution.started")
        completed = audit_service.query(
            action="procurement.vendor_invoice.create.execution.completed"
        )
        assert len(started) >= 1
        assert len(completed) >= 1

    async def test_publishes_created_event(
        self,
        create_handler: VendorInvoiceCreateHandler,
        event_bus: EventBus,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.vendor_invoice.created", handler)

        supplier_id, po_id, po_item_id, grn_id = reference_data
        intent = _create_intent(
            po_id=po_id,
            supplier_id=supplier_id,
            grn_id=grn_id,
            items=json.dumps(
                [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
            ),
        )
        await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert published == ["procurement.vendor_invoice.created"]

    async def test_failed_creation_over_ordered_quantity(
        self,
        create_handler: VendorInvoiceCreateHandler,
        event_bus: EventBus,
        audit_service: AuditService,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.vendor_invoice.create.failed", handler)

        supplier_id, po_id, po_item_id, grn_id = reference_data
        intent = _create_intent(
            po_id=po_id,
            supplier_id=supplier_id,
            grn_id=grn_id,
            items=json.dumps(
                [_inv_item(po_item_id=po_item_id, product_id="prod-1", quantity=11.0)]
            ),
        )
        result = await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.vendor_invoice.create.failed"]
        assert audit_service.query(action="procurement.vendor_invoice.create.execution.failed")

    async def test_handler_with_none_publisher(
        self,
        invoice_service: VendorInvoiceService,
        audit_service: AuditService,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        handler = VendorInvoiceCreateHandler(
            invoice_service=invoice_service,
            publisher=None,
            audit_service=audit_service,
        )
        supplier_id, po_id, po_item_id, grn_id = reference_data
        intent = _create_intent(
            po_id=po_id,
            supplier_id=supplier_id,
            grn_id=grn_id,
            items=json.dumps(
                [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
            ),
        )
        result = await handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))
        assert result.success is True

    async def test_intent_type(self) -> None:
        assert VendorInvoiceCreateHandler().intent_type == INTENT_TYPE_VENDOR_INVOICE_CREATE


@pytest.mark.asyncio
class TestVendorInvoiceApproveHandler:
    async def _make_draft(
        self,
        create_handler: VendorInvoiceCreateHandler,
        reference_data: tuple[str, str, str, str],
    ) -> str:
        supplier_id, po_id, po_item_id, grn_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                grn_id=grn_id,
                items=json.dumps(
                    [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
                ),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        return created.output["invoice_id"]

    async def test_approve(
        self,
        create_handler: VendorInvoiceCreateHandler,
        approve_handler: VendorInvoiceApproveHandler,
        invoice_service: VendorInvoiceService,
        event_bus: EventBus,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        invoice_id = await self._make_draft(create_handler, reference_data)

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.vendor_invoice.approved", handler)

        intent = _approve_intent(invoice_id=invoice_id)
        result = await approve_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "approved"
        assert result.output["invoice_id"] == invoice_id
        assert published == ["procurement.vendor_invoice.approved"]

        invoice = await invoice_service.invoice_repo.get_by_id(invoice_id)
        assert invoice is not None
        assert invoice.is_approved

    async def test_failed_approve_missing_invoice(
        self,
        approve_handler: VendorInvoiceApproveHandler,
        event_bus: EventBus,
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.vendor_invoice.approve.failed", handler)

        intent = _approve_intent(invoice_id="missing")
        result = await approve_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.vendor_invoice.approve.failed"]

    async def test_failed_approve_wrong_state(
        self,
        create_handler: VendorInvoiceCreateHandler,
        approve_handler: VendorInvoiceApproveHandler,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        invoice_id = await self._make_draft(create_handler, reference_data)
        await approve_handler.handle(
            _approve_intent(invoice_id=invoice_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        result = await approve_handler.handle(
            _approve_intent(invoice_id=invoice_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        assert result.success is False

    async def test_intent_type(self) -> None:
        assert VendorInvoiceApproveHandler().intent_type == INTENT_TYPE_VENDOR_INVOICE_APPROVE


@pytest.mark.asyncio
class TestVendorInvoicePayHandler:
    async def test_pay(
        self,
        create_handler: VendorInvoiceCreateHandler,
        approve_handler: VendorInvoiceApproveHandler,
        pay_handler: VendorInvoicePayHandler,
        invoice_service: VendorInvoiceService,
        event_bus: EventBus,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id, grn_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                grn_id=grn_id,
                items=json.dumps(
                    [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
                ),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        invoice_id = created.output["invoice_id"]
        await approve_handler.handle(
            _approve_intent(invoice_id=invoice_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.vendor_invoice.paid", handler)

        intent = _pay_intent(invoice_id=invoice_id)
        result = await pay_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "paid"
        assert published == ["procurement.vendor_invoice.paid"]

        invoice = await invoice_service.invoice_repo.get_by_id(invoice_id)
        assert invoice is not None
        assert invoice.is_paid

    async def test_failed_pay_draft(
        self,
        create_handler: VendorInvoiceCreateHandler,
        pay_handler: VendorInvoicePayHandler,
        event_bus: EventBus,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id, grn_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                grn_id=grn_id,
                items=json.dumps(
                    [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
                ),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        invoice_id = created.output["invoice_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.vendor_invoice.pay.failed", handler)

        intent = _pay_intent(invoice_id=invoice_id)
        result = await pay_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.vendor_invoice.pay.failed"]

    async def test_intent_type(self) -> None:
        assert VendorInvoicePayHandler().intent_type == INTENT_TYPE_VENDOR_INVOICE_PAY


@pytest.mark.asyncio
class TestVendorInvoiceCancelHandler:
    async def test_cancel_from_draft(
        self,
        create_handler: VendorInvoiceCreateHandler,
        cancel_handler: VendorInvoiceCancelHandler,
        invoice_service: VendorInvoiceService,
        event_bus: EventBus,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id, grn_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                grn_id=grn_id,
                items=json.dumps(
                    [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
                ),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        invoice_id = created.output["invoice_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.vendor_invoice.cancelled", handler)

        intent = _cancel_intent(invoice_id=invoice_id)
        result = await cancel_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "cancelled"
        assert result.output["reason"] == "duplicate invoice"
        assert published == ["procurement.vendor_invoice.cancelled"]

        invoice = await invoice_service.invoice_repo.get_by_id(invoice_id)
        assert invoice is not None
        assert invoice.is_cancelled

    async def test_cancel_from_approved(
        self,
        create_handler: VendorInvoiceCreateHandler,
        approve_handler: VendorInvoiceApproveHandler,
        cancel_handler: VendorInvoiceCancelHandler,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id, grn_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                grn_id=grn_id,
                items=json.dumps(
                    [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
                ),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        invoice_id = created.output["invoice_id"]
        await approve_handler.handle(
            _approve_intent(invoice_id=invoice_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        result = await cancel_handler.handle(
            _cancel_intent(invoice_id=invoice_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        assert result.success is True
        assert result.output["status"] == "cancelled"

    async def test_failed_cancel_paid(
        self,
        create_handler: VendorInvoiceCreateHandler,
        approve_handler: VendorInvoiceApproveHandler,
        pay_handler: VendorInvoicePayHandler,
        cancel_handler: VendorInvoiceCancelHandler,
        event_bus: EventBus,
        reference_data: tuple[str, str, str, str],
    ) -> None:
        supplier_id, po_id, po_item_id, grn_id = reference_data
        created = await create_handler.handle(
            _create_intent(
                po_id=po_id,
                supplier_id=supplier_id,
                grn_id=grn_id,
                items=json.dumps(
                    [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
                ),
            ),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        invoice_id = created.output["invoice_id"]
        await approve_handler.handle(
            _approve_intent(invoice_id=invoice_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        await pay_handler.handle(
            _pay_intent(invoice_id=invoice_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.vendor_invoice.cancel.failed", handler)

        intent = _cancel_intent(invoice_id=invoice_id)
        result = await cancel_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.vendor_invoice.cancel.failed"]

    async def test_intent_type(self) -> None:
        assert VendorInvoiceCancelHandler().intent_type == INTENT_TYPE_VENDOR_INVOICE_CANCEL


# ===========================================================================
# 2. Handler registration
# ===========================================================================


class TestVendorInvoiceHandlerRegistration:
    def test_get_vendor_invoice_handlers_returns_four_sorted(self) -> None:
        handlers = get_vendor_invoice_handlers()
        assert len(handlers) == 4
        assert [h.priority for h in handlers] == sorted(h.priority for h in handlers)
        assert {h.intent_type for h in handlers} == set(VENDOR_INVOICE_INTENT_TYPES)

    def test_register_vendor_invoice_handlers(self) -> None:
        registry = ExecutionRegistry()
        intent_types = register_vendor_invoice_handlers(registry)
        assert len(intent_types) == 4
        assert registry.count() == 4
        assert set(intent_types) == set(VENDOR_INVOICE_INTENT_TYPES)
        for intent_type in intent_types:
            assert registry.has(intent_type)
            assert registry.resolve(intent_type) is not None

    def test_duplicate_registration_raises(self) -> None:
        registry = ExecutionRegistry()
        register_vendor_invoice_handlers(registry)
        with pytest.raises(ExecutionHandlerConflictError):
            registry.register(VendorInvoiceCreateHandler())

    def test_all_handlers_exported(self) -> None:
        from app.capabilities.procurement import application as application_pkg

        for cls in (
            VendorInvoiceCreateHandler,
            VendorInvoiceApproveHandler,
            VendorInvoicePayHandler,
            VendorInvoiceCancelHandler,
        ):
            assert getattr(application_pkg.vendor_invoice_handler, cls.__name__) is cls


# ===========================================================================
# 3. Full pipeline integration (intent → policy → execution)
# ===========================================================================


@pytest.mark.asyncio
class TestVendorInvoicePipelineIntegration:
    @pytest.fixture
    def policy_registry(self) -> PolicyRegistry:
        registry = PolicyRegistry()
        register_vendor_invoice_rules(registry)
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

    async def test_create_approve_pay_pipeline(
        self,
        policy_registry: PolicyRegistry,
        invoice_service: VendorInvoiceService,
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
        register_vendor_invoice_handlers(
            execution_registry,
            invoice_service=invoice_service,
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        execution_engine = ExecutionEngine(
            registry=execution_registry,
            publisher=domain_publisher,
            audit_service=audit_service,
        )

        supplier_id, po_id, po_item_id, grn_id = _seed_reference(invoice_service)

        config: dict[str, object] = {
            "po_repo": invoice_service.po_repo,
            "supplier_repo": invoice_service.supplier_repo,
            "grn_repo": invoice_service.grn_repo,
            "invoice_repo": invoice_service.invoice_repo,
        }

        _, create_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.vendor_invoice.create",
            description="Create vendor invoice",
            action_payload={
                "po_id": po_id,
                "supplier_id": supplier_id,
                "grn_id": grn_id,
                "invoice_date": TODAY,
                "due_date": "2026-02-15",
                "currency": "USD",
                "discounts": "0",
                "remarks": "",
                "items": json.dumps(
                    [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
                ),
            },
        )
        assert create_result.output["status"] == "draft"
        invoice_id = create_result.output["invoice_id"]

        _, approve_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.vendor_invoice.approve",
            description="Approve vendor invoice",
            action_payload={"invoice_id": invoice_id},
        )
        assert approve_result.output["status"] == "approved"

        _, pay_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.vendor_invoice.pay",
            description="Pay vendor invoice",
            action_payload={"invoice_id": invoice_id},
        )
        assert pay_result.output["status"] == "paid"

        invoice = await invoice_service.invoice_repo.get_by_id(invoice_id)
        assert invoice is not None
        assert invoice.is_paid

        actions = [e.action for e in audit_service.get_recent(limit=100)]
        assert any(
            a == "procurement.vendor_invoice.pay.execution.completed" for a in actions
        )

    async def test_create_then_cancel_pipeline(
        self,
        policy_registry: PolicyRegistry,
        invoice_service: VendorInvoiceService,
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
        register_vendor_invoice_handlers(
            execution_registry,
            invoice_service=invoice_service,
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        execution_engine = ExecutionEngine(
            registry=execution_registry,
            publisher=domain_publisher,
            audit_service=audit_service,
        )

        supplier_id, po_id, po_item_id, grn_id = _seed_reference(invoice_service)

        config: dict[str, object] = {
            "po_repo": invoice_service.po_repo,
            "supplier_repo": invoice_service.supplier_repo,
            "grn_repo": invoice_service.grn_repo,
            "invoice_repo": invoice_service.invoice_repo,
        }

        _, create_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.vendor_invoice.create",
            description="Create vendor invoice",
            action_payload={
                "po_id": po_id,
                "supplier_id": supplier_id,
                "grn_id": grn_id,
                "invoice_date": TODAY,
                "due_date": "2026-02-15",
                "currency": "USD",
                "discounts": "0",
                "remarks": "",
                "items": json.dumps(
                    [_inv_item(po_item_id=po_item_id, product_id="prod-1")]
                ),
            },
        )
        invoice_id = create_result.output["invoice_id"]

        _, cancel_result = await self._run_intent(
            intent_engine=intent_engine,
            intent_processor=intent_processor,
            intent_state_machine=intent_state_machine,
            policy_engine=policy_engine,
            execution_engine=execution_engine,
            config=config,
            intent_type="procurement.vendor_invoice.cancel",
            description="Cancel vendor invoice",
            action_payload={"invoice_id": invoice_id, "reason": "duplicate invoice"},
        )
        assert cancel_result.output["status"] == "cancelled"

        invoice = await invoice_service.invoice_repo.get_by_id(invoice_id)
        assert invoice is not None
        assert invoice.is_cancelled


def _seed_reference(invoice_service: VendorInvoiceService) -> tuple[str, str, str, str]:
    """Seed an active supplier, issued PO, and received GRN for the given service."""
    supplier = Supplier(company_name="Acme Corp", status=SupplierStatus.ACTIVE)
    invoice_service.supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]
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
    invoice_service.po_repo._repo._entities[po.id] = po  # type: ignore[attr-defined]
    grn = GoodsReceipt(
        grn_number="GRN-20260115-0001",
        po_id=po.id,
        supplier_id=supplier.id,
        warehouse_id="wh-1",
        status=GoodsReceiptStatus.RECEIVED,
    )
    invoice_service.grn_repo._repo._entities[grn.id] = grn  # type: ignore[attr-defined]
    return supplier.id, po.id, po_item.id, grn.id
