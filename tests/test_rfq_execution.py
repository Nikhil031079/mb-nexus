"""Tests for RFQ Execution Integration (Sprint 4.1 M3 Phase 2 Part B).

Covers:
- RFQService lifecycle operations (create / issue / submit / award)
- The four RFQ execution handlers
- RFQ handler registration via ExecutionRegistry
- Full pipeline integration (intent → policy → execution)
- Domain event publishing and audit trail verification
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from app.capabilities.procurement.application.registration import (
    get_rfq_handlers,
    register_rfq_handlers,
)
from app.capabilities.procurement.application.rfq_handler import (
    RFQAwardHandler,
    RFQCreateHandler,
    RFQIssueHandler,
    SupplierQuotationSubmitHandler,
)
from app.capabilities.procurement.domain.entities import (
    PurchaseRequisition,
    PurchaseRequisitionStatus,
    Supplier,
    SupplierStatus,
)
from app.capabilities.procurement.domain.exceptions import (
    DuplicateSupplierQuotationError,
    InvalidRFQStateError,
    RFQNotFoundError,
    RFQValidationError,
    SupplierQuotationValidationError,
)
from app.capabilities.procurement.domain.rfq_entities import (
    RFQItem,
    RFQStatus,
    SupplierQuotationItem,
    SupplierQuotationStatus,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_RFQ_AWARD,
    INTENT_TYPE_RFQ_CREATE,
    INTENT_TYPE_RFQ_ISSUE,
    INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT,
    RFQ_INTENT_TYPES,
)
from app.capabilities.procurement.policy.registration import register_rfq_rules
from app.capabilities.procurement.repositories.purchase_requisition_repo import (
    PurchaseRequisitionRepository,
)
from app.capabilities.procurement.repositories.rfq_repo import RFQRepository
from app.capabilities.procurement.repositories.supplier_quotation_repo import (
    SupplierQuotationRepository,
)
from app.capabilities.procurement.repositories.supplier_repo import SupplierRepository
from app.capabilities.procurement.services.rfq_service import RFQService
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

TODAY = date.today()
TOMORROW = (TODAY + timedelta(days=1)).isoformat()
FUTURE = (TODAY + timedelta(days=10)).isoformat()
PAST = (TODAY - timedelta(days=5)).isoformat()


def _rfq_item(product_id: str = "prod-1", quantity: float = 10.0, price: float = 5.0) -> dict:
    """A serialized RFQ line item payload."""
    return {
        "product_id": product_id,
        "description": "Widget",
        "quantity": quantity,
        "unit": "ea",
        "estimated_price": price,
    }


def _qtn_item(product_id: str = "prod-1", quantity: float = 10.0, price: float = 4.0) -> dict:
    """A serialized supplier quotation line item payload."""
    return {
        "product_id": product_id,
        "description": "Widget",
        "quantity": quantity,
        "quoted_price": price,
        "discount": 0.0,
        "tax": 0.0,
    }


# ---------------------------------------------------------------------------
# Intent builders
# ---------------------------------------------------------------------------


def _create_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "purchase_requisition_id": "pr-1",
        "title": "RFQ for widgets",
        "description": "Monthly widget supply",
        "issue_date": TOMORROW,
        "closing_date": FUTURE,
        "currency": "USD",
        "remarks": "",
        "items": json.dumps([_rfq_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.rfq.create", payload)


def _issue_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "rfq_id": "rfq-1",
        "rfq_number": "RFQ-20260101-0001",
        "issue_date": TOMORROW,
        "closing_date": FUTURE,
        "supplier_ids": json.dumps(["sup-1"]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.rfq.issue", payload)


def _submit_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "rfq_id": "rfq-1",
        "supplier_id": "sup-1",
        "quotation_number": "QTN-20260101-0001",
        "submission_date": TODAY.isoformat(),
        "currency": "USD",
        "delivery_days": "30",
        "payment_terms": "net_30",
        "total_amount": "40.0",
        "items": json.dumps([_qtn_item()]),
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.supplier_quotation.submit", payload)


def _award_intent(**overrides: object) -> Intent:
    payload: dict[str, str] = {
        "rfq_id": "rfq-1",
        "rfq_number": "RFQ-20260101-0001",
        "quotation_id": "qtn-1",
        "supplier_id": "sup-1",
        "total_amount": "37.8",
        "remarks": "",
    }
    for key, value in overrides.items():
        payload[key] = str(value)
    return _make_intent("procurement.rfq.award", payload)


def _make_intent(
    intent_type: str,
    payload: dict[str, str],
    *,
    created_by: str = "user-1",
) -> Intent:
    """Create a typed RFQ Intent for testing."""
    return Intent(
        intent_type=intent_type,
        description="Test RFQ intent",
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
def rfq_repo() -> RFQRepository:
    return RFQRepository()


@pytest.fixture
def quotation_repo() -> SupplierQuotationRepository:
    return SupplierQuotationRepository()


@pytest.fixture
def rfq_service(
    rfq_repo: RFQRepository,
    quotation_repo: SupplierQuotationRepository,
) -> RFQService:
    return RFQService(rfq_repo=rfq_repo, quotation_repo=quotation_repo)


@pytest.fixture
def create_handler(
    rfq_service: RFQService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> RFQCreateHandler:
    return RFQCreateHandler(
        rfq_service=rfq_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def issue_handler(
    rfq_service: RFQService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> RFQIssueHandler:
    return RFQIssueHandler(
        rfq_service=rfq_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def submit_handler(
    rfq_service: RFQService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> SupplierQuotationSubmitHandler:
    return SupplierQuotationSubmitHandler(
        rfq_service=rfq_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


@pytest.fixture
def award_handler(
    rfq_service: RFQService,
    domain_publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> RFQAwardHandler:
    return RFQAwardHandler(
        rfq_service=rfq_service,
        publisher=domain_publisher,
        audit_service=audit_service,
    )


# ===========================================================================
# 1. RFQService lifecycle operations
# ===========================================================================


@pytest.mark.asyncio
class TestRFQServiceLifecycle:
    async def test_create_rfq_persists_draft(
        self,
        rfq_service: RFQService,
        rfq_repo: RFQRepository,
    ) -> None:
        rfq = await rfq_service.create_rfq(
            purchase_requisition_id="pr-1",
            title="Widgets",
            issue_date=TOMORROW,
            closing_date=FUTURE,
            items=[RFQItem.from_dict(_rfq_item())],
        )
        assert rfq.status == RFQStatus.DRAFT
        assert rfq.rfq_number.startswith("RFQ-")
        assert (await rfq_repo.get_by_id(rfq.id)).id == rfq.id
        assert rfq.item_count == 1

    async def test_create_rfq_rejects_bad_dates(self, rfq_service: RFQService) -> None:
        with pytest.raises(RFQValidationError):
            await rfq_service.create_rfq(
                purchase_requisition_id="pr-1",
                title="Widgets",
                issue_date=FUTURE,
                closing_date=PAST,
            )

    async def test_issue_rfq_transitions_to_issued(
        self,
        rfq_service: RFQService,
    ) -> None:
        rfq = await rfq_service.create_rfq(
            purchase_requisition_id="pr-1",
            title="Widgets",
            issue_date=TOMORROW,
            closing_date=FUTURE,
        )
        issued = await rfq_service.issue_rfq(rfq.id, issue_date=TOMORROW, closing_date=FUTURE)
        assert issued.status == RFQStatus.ISSUED
        assert issued.issue_date == date.fromisoformat(TOMORROW)

    async def test_issue_rfq_rejects_already_issued(self, rfq_service: RFQService) -> None:
        rfq = await rfq_service.create_rfq(
            purchase_requisition_id="pr-1",
            title="Widgets",
            issue_date=TOMORROW,
            closing_date=FUTURE,
        )
        await rfq_service.issue_rfq(rfq.id, issue_date=TOMORROW, closing_date=FUTURE)
        with pytest.raises(InvalidRFQStateError):
            await rfq_service.issue_rfq(rfq.id, issue_date=TOMORROW, closing_date=FUTURE)

    async def test_issue_rfq_missing_raises(self, rfq_service: RFQService) -> None:
        with pytest.raises(RFQNotFoundError):
            await rfq_service.issue_rfq("missing", issue_date=TOMORROW, closing_date=FUTURE)

    async def test_submit_quotation(self, rfq_service: RFQService) -> None:
        rfq = await rfq_service.create_rfq(
            purchase_requisition_id="pr-1",
            title="Widgets",
            issue_date=TOMORROW,
            closing_date=FUTURE,
        )
        quotation = await rfq_service.submit_supplier_quotation(
            rfq_id=rfq.id,
            supplier_id="sup-1",
            submission_date=TODAY.isoformat(),
            total_amount=40.0,
            items=[SupplierQuotationItem.from_dict(_qtn_item())],
        )
        assert quotation.status == SupplierQuotationStatus.SUBMITTED
        assert quotation.quotation_number.startswith("QTN-")
        assert quotation.item_count == 1

    async def test_submit_duplicate_quotation_fails(self, rfq_service: RFQService) -> None:
        rfq = await rfq_service.create_rfq(
            purchase_requisition_id="pr-1",
            title="Widgets",
            issue_date=TOMORROW,
            closing_date=FUTURE,
        )
        await rfq_service.submit_supplier_quotation(
            rfq_id=rfq.id,
            supplier_id="sup-1",
            submission_date=TODAY.isoformat(),
        )
        with pytest.raises(DuplicateSupplierQuotationError):
            await rfq_service.submit_supplier_quotation(
                rfq_id=rfq.id,
                supplier_id="sup-1",
                submission_date=TODAY.isoformat(),
            )

    async def test_award_rfq(self, rfq_service: RFQService) -> None:
        rfq = await rfq_service.create_rfq(
            purchase_requisition_id="pr-1",
            title="Widgets",
            issue_date=TOMORROW,
            closing_date=FUTURE,
        )
        quotation = await rfq_service.submit_supplier_quotation(
            rfq_id=rfq.id,
            supplier_id="sup-1",
            submission_date=TODAY.isoformat(),
            total_amount=40.0,
        )
        awarded, accepted = await rfq_service.award_rfq(rfq.id, quotation.id)
        assert awarded.status == RFQStatus.AWARDED
        assert accepted.status == SupplierQuotationStatus.ACCEPTED

    async def test_award_rfq_requires_matching_quotation(self, rfq_service: RFQService) -> None:
        rfq = await rfq_service.create_rfq(
            purchase_requisition_id="pr-1",
            title="Widgets",
            issue_date=TOMORROW,
            closing_date=FUTURE,
        )
        other = await rfq_service.create_rfq(
            purchase_requisition_id="pr-2",
            title="Other",
            issue_date=TOMORROW,
            closing_date=FUTURE,
        )
        quotation = await rfq_service.submit_supplier_quotation(
            rfq_id=other.id,
            supplier_id="sup-1",
            submission_date=TODAY.isoformat(),
        )
        with pytest.raises(SupplierQuotationValidationError):
            await rfq_service.award_rfq(rfq.id, quotation.id)


# ===========================================================================
# 2. Execution handlers
# ===========================================================================


@pytest.mark.asyncio
class TestRFQCreateHandler:
    async def test_successful_creation(
        self,
        create_handler: RFQCreateHandler,
        rfq_service: RFQService,
        audit_service: AuditService,
    ) -> None:
        intent = _create_intent()
        result = await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "draft"
        assert result.output["rfq_number"].startswith("RFQ-")

        rfq = await rfq_service._get_rfq(result.output["rfq_id"])  # type: ignore[attr-defined]
        assert rfq.is_draft

        started = audit_service.query(action="procurement.rfq.create.execution.started")
        completed = audit_service.query(action="procurement.rfq.create.execution.completed")
        assert len(started) >= 1
        assert len(completed) >= 1

    async def test_publishes_created_event(
        self,
        create_handler: RFQCreateHandler,
        event_bus: EventBus,
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.rfq.created", handler)

        intent = _create_intent()
        await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert published == ["procurement.rfq.created"]

    async def test_failed_creation_bad_dates(
        self,
        create_handler: RFQCreateHandler,
        event_bus: EventBus,
        audit_service: AuditService,
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.rfq.create.failed", handler)

        intent = _create_intent(issue_date=FUTURE, closing_date=PAST)
        result = await create_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.rfq.create.failed"]
        assert audit_service.query(action="procurement.rfq.create.execution.failed")

    async def test_handler_with_none_publisher(
        self,
        rfq_service: RFQService,
        audit_service: AuditService,
    ) -> None:
        handler = RFQCreateHandler(
            rfq_service=rfq_service,
            publisher=None,
            audit_service=audit_service,
        )
        intent = _create_intent()
        result = await handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))
        assert result.success is True

    async def test_intent_type(self) -> None:
        assert RFQCreateHandler().intent_type == INTENT_TYPE_RFQ_CREATE


@pytest.mark.asyncio
class TestRFQIssueHandler:
    async def test_issue(
        self,
        create_handler: RFQCreateHandler,
        issue_handler: RFQIssueHandler,
        rfq_service: RFQService,
        event_bus: EventBus,
    ) -> None:
        created = await create_handler.handle(_create_intent(), PolicyDecision(decision=DecisionValue.ALLOW))
        rfq_id = created.output["rfq_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.rfq.issued", handler)

        intent = _issue_intent(rfq_id=rfq_id, rfq_number=created.output["rfq_number"])
        result = await issue_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "issued"
        assert result.output["rfq_id"] == rfq_id
        assert published == ["procurement.rfq.issued"]

        rfq = await rfq_service._get_rfq(rfq_id)  # type: ignore[attr-defined]
        assert rfq.is_issued

    async def test_failed_issue_missing_rfq(
        self,
        issue_handler: RFQIssueHandler,
        event_bus: EventBus,
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.rfq.issue.failed", handler)

        intent = _issue_intent(rfq_id="missing")
        result = await issue_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.rfq.issue.failed"]

    async def test_failed_issue_wrong_state(
        self,
        create_handler: RFQCreateHandler,
        issue_handler: RFQIssueHandler,
    ) -> None:
        created = await create_handler.handle(_create_intent(), PolicyDecision(decision=DecisionValue.ALLOW))
        rfq_id = created.output["rfq_id"]
        await issue_handler.handle(
            _issue_intent(rfq_id=rfq_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        result = await issue_handler.handle(
            _issue_intent(rfq_id=rfq_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        assert result.success is False

    async def test_intent_type(self) -> None:
        assert RFQIssueHandler().intent_type == INTENT_TYPE_RFQ_ISSUE


@pytest.mark.asyncio
class TestSupplierQuotationSubmitHandler:
    async def test_submit(
        self,
        create_handler: RFQCreateHandler,
        submit_handler: SupplierQuotationSubmitHandler,
        rfq_service: RFQService,
        event_bus: EventBus,
    ) -> None:
        created = await create_handler.handle(_create_intent(), PolicyDecision(decision=DecisionValue.ALLOW))
        rfq_id = created.output["rfq_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.supplier_quotation.submitted", handler)

        intent = _submit_intent(rfq_id=rfq_id)
        result = await submit_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["rfq_id"] == rfq_id
        assert result.output["status"] == "submitted"
        assert published == ["procurement.supplier_quotation.submitted"]

        quotation = await rfq_service.quotation_repo.get_by_id(result.output["quotation_id"])
        assert quotation is not None
        assert quotation.is_submitted

    async def test_failed_submit_duplicate(
        self,
        create_handler: RFQCreateHandler,
        submit_handler: SupplierQuotationSubmitHandler,
        event_bus: EventBus,
    ) -> None:
        created = await create_handler.handle(_create_intent(), PolicyDecision(decision=DecisionValue.ALLOW))
        rfq_id = created.output["rfq_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.supplier_quotation.submit.failed", handler)

        await submit_handler.handle(
            _submit_intent(rfq_id=rfq_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        result = await submit_handler.handle(
            _submit_intent(rfq_id=rfq_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )

        assert result.success is False
        assert published == ["procurement.supplier_quotation.submit.failed"]

    async def test_intent_type(self) -> None:
        assert SupplierQuotationSubmitHandler().intent_type == INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT


@pytest.mark.asyncio
class TestRFQAwardHandler:
    async def test_award(
        self,
        create_handler: RFQCreateHandler,
        submit_handler: SupplierQuotationSubmitHandler,
        award_handler: RFQAwardHandler,
        rfq_service: RFQService,
        event_bus: EventBus,
    ) -> None:
        created = await create_handler.handle(_create_intent(), PolicyDecision(decision=DecisionValue.ALLOW))
        rfq_id = created.output["rfq_id"]
        submitted = await submit_handler.handle(
            _submit_intent(rfq_id=rfq_id),
            PolicyDecision(decision=DecisionValue.ALLOW),
        )
        quotation_id = submitted.output["quotation_id"]

        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.rfq.awarded", handler)

        intent = _award_intent(rfq_id=rfq_id, quotation_id=quotation_id)
        result = await award_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is True
        assert result.output["status"] == "awarded"
        assert result.output["quotation_id"] == quotation_id
        assert published == ["procurement.rfq.awarded"]

        rfq = await rfq_service._get_rfq(rfq_id)  # type: ignore[attr-defined]
        assert rfq.is_awarded

    async def test_failed_award_missing_quotation(
        self,
        award_handler: RFQAwardHandler,
        event_bus: EventBus,
    ) -> None:
        published: list[str] = []

        def handler(event) -> None:
            published.append(event.event_type)

        event_bus.subscribe("procurement.rfq.award.failed", handler)

        intent = _award_intent(rfq_id="rfq-1", quotation_id="missing")
        result = await award_handler.handle(intent, PolicyDecision(decision=DecisionValue.ALLOW))

        assert result.success is False
        assert published == ["procurement.rfq.award.failed"]

    async def test_intent_type(self) -> None:
        assert RFQAwardHandler().intent_type == INTENT_TYPE_RFQ_AWARD


# ===========================================================================
# 3. Handler registration
# ===========================================================================


class TestRFQHandlerRegistration:
    def test_get_rfq_handlers_returns_six_sorted(self) -> None:
        handlers = get_rfq_handlers()
        assert len(handlers) == 6
        assert [h.priority for h in handlers] == sorted(h.priority for h in handlers)
        assert {h.intent_type for h in handlers} == set(RFQ_INTENT_TYPES)

    def test_register_rfq_handlers(self) -> None:
        registry = ExecutionRegistry()
        intent_types = register_rfq_handlers(registry)
        assert len(intent_types) == 6
        assert registry.count() == 6
        assert set(intent_types) == set(RFQ_INTENT_TYPES)
        for intent_type in intent_types:
            assert registry.has(intent_type)
            assert registry.resolve(intent_type) is not None

    def test_duplicate_registration_raises(self) -> None:
        registry = ExecutionRegistry()
        register_rfq_handlers(registry)
        with pytest.raises(ExecutionHandlerConflictError):
            registry.register(RFQCreateHandler())

    def test_all_handlers_exported(self) -> None:
        from app.capabilities.procurement import application as application_pkg

        for cls in (
            RFQCreateHandler,
            RFQIssueHandler,
            SupplierQuotationSubmitHandler,
            RFQAwardHandler,
        ):
            assert getattr(application_pkg.rfq_handler, cls.__name__) is cls


# ===========================================================================
# 4. Full pipeline integration (intent → policy → execution)
# ===========================================================================


@pytest.mark.asyncio
class TestRFQPipelineIntegration:
    @pytest.fixture
    def policy_registry(self) -> PolicyRegistry:
        registry = PolicyRegistry()
        register_rfq_rules(registry)
        return registry

    async def test_create_issue_submit_award_pipeline(
        self,
        policy_registry: PolicyRegistry,
        rfq_service: RFQService,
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
        register_rfq_handlers(
            execution_registry,
            rfq_service=rfq_service,
            publisher=domain_publisher,
            audit_service=audit_service,
        )
        execution_engine = ExecutionEngine(
            registry=execution_registry,
            publisher=domain_publisher,
            audit_service=audit_service,
        )

        # Reference data: an approved purchase requisition and active suppliers.
        requisition_repo = PurchaseRequisitionRepository()
        requisition = PurchaseRequisition(
            pr_number="PR-1",
            status=PurchaseRequisitionStatus.APPROVED,
        )
        requisition_repo._repo._entities[requisition.id] = requisition  # type: ignore[attr-defined]

        supplier_repo = SupplierRepository()
        supplier = Supplier(company_name="Active Co", status=SupplierStatus.ACTIVE)
        supplier_repo._repo._entities[supplier.id] = supplier  # type: ignore[attr-defined]

        config: dict[str, object] = {
            "requisition_repo": requisition_repo,
            "supplier_repo": supplier_repo,
            "quotation_repo": rfq_service.quotation_repo,
        }

        # 1. Create the RFQ via the pipeline.
        create_intent = await intent_engine.create_intent(
            intent_type="procurement.rfq.create",
            description="Create RFQ",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={
                "purchase_requisition_id": requisition.id,
                "title": "Widgets",
                "issue_date": TOMORROW,
                "closing_date": FUTURE,
                "currency": "USD",
                "items": json.dumps([_rfq_item()]),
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
        rfq_id = create_result.output["rfq_id"]

        # 2. Issue the RFQ.
        issue_intent = await intent_engine.create_intent(
            intent_type="procurement.rfq.issue",
            description="Issue RFQ",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={
                "rfq_id": rfq_id,
                "issue_date": TOMORROW,
                "closing_date": FUTURE,
                "supplier_ids": json.dumps([supplier.id]),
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

        # 3. Submit a supplier quotation.
        submit_intent = await intent_engine.create_intent(
            intent_type="procurement.supplier_quotation.submit",
            description="Submit quotation",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={
                "rfq_id": rfq_id,
                "supplier_id": supplier.id,
                "submission_date": TODAY.isoformat(),
                "currency": "USD",
                "delivery_days": "30",
                "payment_terms": "net_30",
                "total_amount": "40.0",
                "items": json.dumps([_qtn_item()]),
            },
            metadata={"request_source": "test"},
        )
        await intent_state_machine.transition(submit_intent, "submit")
        assert (await intent_processor.process(submit_intent)).is_valid

        submit_decision = await policy_engine.evaluate(
            submit_intent,
            correlation_id=submit_intent.intent_id,
            configuration=config,
        )
        assert submit_decision.is_allowed

        await intent_state_machine.transition(submit_intent, "approve")
        await intent_state_machine.transition(submit_intent, "execute")
        submit_result = await execution_engine.execute(submit_intent, submit_decision, configuration=config)
        assert submit_result.success is True
        await intent_state_machine.transition(submit_intent, "complete")
        quotation_id = submit_result.output["quotation_id"]

        # 4. Award the RFQ.
        award_intent = await intent_engine.create_intent(
            intent_type="procurement.rfq.award",
            description="Award RFQ",
            source=IntentSource.USER,
            created_by="user-1",
            action_payload={
                "rfq_id": rfq_id,
                "quotation_id": quotation_id,
                "supplier_id": supplier.id,
            },
            metadata={"request_source": "test"},
        )
        await intent_state_machine.transition(award_intent, "submit")
        assert (await intent_processor.process(award_intent)).is_valid

        award_decision = await policy_engine.evaluate(
            award_intent,
            correlation_id=award_intent.intent_id,
            configuration=config,
        )
        assert award_decision.is_allowed

        await intent_state_machine.transition(award_intent, "approve")
        await intent_state_machine.transition(award_intent, "execute")
        award_result = await execution_engine.execute(award_intent, award_decision, configuration=config)
        assert award_result.success is True
        await intent_state_machine.transition(award_intent, "complete")
        assert award_result.output["status"] == "awarded"

        # 5. Final state checks.
        rfq = await rfq_service._get_rfq(rfq_id)  # type: ignore[attr-defined]
        assert rfq.is_awarded

        actions = [e.action for e in audit_service.get_recent(limit=100)]
        assert any(a == "procurement.rfq.award.execution.completed" for a in actions)
