"""API v1 Procurement endpoints.

RESTful endpoints for suppliers.

Supplier creation is routed through the Intent pipeline:
  Intent → Validation → Policy → Approval (if required) → Execution → Audit → Events
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter

from app.capabilities.inventory.repositories.product_repo import ProductRepository
from app.capabilities.procurement.bootstrap import register_procurement_capability
from app.capabilities.procurement.domain.entities import (
    PurchaseRequisitionStatus,
    Supplier,
    SupplierCategory,
    SupplierStatus,
)
from app.capabilities.procurement.domain.exceptions import ProcurementError
from app.capabilities.procurement.domain.goods_receipt import (
    GoodsReceipt,
    GoodsReceiptStatus,
)
from app.capabilities.procurement.domain.purchase_order import (
    PurchaseOrder,
    PurchaseOrderStatus,
)
from app.capabilities.procurement.domain.rfq_entities import RFQStatus
from app.capabilities.procurement.domain.vendor_invoice import (
    VendorInvoice,
    VendorInvoiceStatus,
)
from app.capabilities.procurement.events.domain_events import (
    ProcurementRequisitionCancelRequested,
    ProcurementRequisitionCreateRequested,
    ProcurementRequisitionSubmitRequested,
    ProcurementSupplierCreateRequested,
)
from app.capabilities.procurement.intents import (
    INTENT_TYPE_GOODS_RECEIPT_CANCEL,
    INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
    INTENT_TYPE_GOODS_RECEIPT_CREATE,
    INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
    INTENT_TYPE_PURCHASE_ORDER_CANCEL,
    INTENT_TYPE_PURCHASE_ORDER_CLOSE,
    INTENT_TYPE_PURCHASE_ORDER_CREATE,
    INTENT_TYPE_PURCHASE_ORDER_ISSUE,
    INTENT_TYPE_RFQ_AWARD,
    INTENT_TYPE_RFQ_CLOSE,
    INTENT_TYPE_RFQ_CREATE,
    INTENT_TYPE_RFQ_ISSUE,
    INTENT_TYPE_RFQ_UPDATE,
    INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT,
    INTENT_TYPE_VENDOR_INVOICE_APPROVE,
    INTENT_TYPE_VENDOR_INVOICE_CANCEL,
    INTENT_TYPE_VENDOR_INVOICE_CREATE,
    INTENT_TYPE_VENDOR_INVOICE_PAY,
)
from app.capabilities.procurement.services.procurement_service import ProcurementService
from app.capabilities.procurement.workflow.goods_receipt_workflow import (
    WORKFLOW_ID as GRN_WORKFLOW_ID,
)
from app.capabilities.procurement.workflow.purchase_order_workflow import (
    WORKFLOW_ID as PO_WORKFLOW_ID,
)
from app.capabilities.procurement.workflow.vendor_invoice_workflow import (
    WORKFLOW_ID as VENDOR_INVOICE_WORKFLOW_ID,
)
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
from app.core.intent.enums import IntentPriority, IntentSource
from app.core.intent.processor import IntentProcessor
from app.core.intent.repository import IntentRepository
from app.core.intent.state_machine import IntentStateMachine
from app.core.policy.decision import DecisionValue, PolicyDecision
from app.core.policy.engine import PolicyEngine
from app.core.policy.registry import PolicyRegistry
from app.core.workflow.backend import InMemoryWorkflowBackend
from app.core.workflow.engine import WorkflowEngine
from app.core.workflow.instance import WorkflowInstance
from app.core.workflow.registry import WorkflowRegistry
from app.core.workflow.repository import WorkflowRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/procurement", tags=["procurement"])

_service: ProcurementService | None = None

# Intent pipeline — shared across endpoints, lazily initialized.
_event_bus: EventBus | None = None
_intent_repo: IntentRepository | None = None
_intent_engine: IntentEngine | None = None
_intent_processor: IntentProcessor | None = None
_intent_state_machine: IntentStateMachine | None = None
_policy_registry: PolicyRegistry | None = None
_policy_engine: PolicyEngine | None = None
_execution_registry: ExecutionRegistry | None = None
_execution_engine: ExecutionEngine | None = None
_approval_registry: ApprovalRegistry | None = None
_approval_repository: ApprovalRepository | None = None
_approval_engine: ApprovalEngine | None = None

_product_repo: ProductRepository | None = None

_audit_service: AuditService | None = None

_workflow_registry: WorkflowRegistry | None = None
_workflow_repository: WorkflowRepository | None = None
_workflow_engine: WorkflowEngine | None = None


def get_service() -> ProcurementService:
    global _service
    if _service is None:
        _service = ProcurementService()
    return _service


def set_service(svc: ProcurementService) -> None:
    global _service
    _service = svc


def get_product_repo() -> ProductRepository:
    """Lazily initialize the shared product reference repository.

    The product repository is shared with the Inventory capability so
    requisition policy rules can validate referenced products.
    """
    global _product_repo
    if _product_repo is None:
        _product_repo = ProductRepository()
    return _product_repo


def _get_intent_pipeline() -> tuple[
    IntentEngine,
    IntentProcessor,
    IntentStateMachine,
    PolicyEngine,
    ExecutionEngine,
    ApprovalEngine,
]:
    """Lazily initialize and return the shared intent pipeline components."""
    global _event_bus, _intent_repo, _intent_engine, _intent_processor
    global _intent_state_machine, _policy_registry, _policy_engine
    global _execution_registry, _execution_engine
    global _approval_registry, _approval_repository, _approval_engine
    global _audit_service
    global _workflow_registry, _workflow_repository, _workflow_engine

    if _intent_engine is not None:
        return _intent_engine, _intent_processor, _intent_state_machine, _policy_engine, _execution_engine, _approval_engine

    _event_bus = EventBus()
    _intent_repo = IntentRepository()

    event_registry = EventRegistry()
    event_serializer = EventSerializer(registry=event_registry)
    domain_publisher = DomainEventPublisher(event_bus=_event_bus, serializer=event_serializer)

    audit = AuditService()
    _audit_service = audit

    _intent_engine = IntentEngine(
        event_bus=_event_bus,
        audit_service=audit,
        repository=_intent_repo,
        publisher=domain_publisher,
    )
    _intent_processor = IntentProcessor(
        event_bus=_event_bus,
        audit_service=audit,
        repository=_intent_repo,
        publisher=domain_publisher,
    )
    _intent_state_machine = IntentStateMachine(
        event_bus=_event_bus,
        repository=_intent_repo,
    )

    _policy_registry = PolicyRegistry()
    _execution_registry = ExecutionRegistry()
    _approval_registry = ApprovalRegistry()
    _workflow_registry = WorkflowRegistry()

    svc = get_service()
    register_procurement_capability(
        service=svc,
        publisher=domain_publisher,
        audit_service=audit,
        policy_registry=_policy_registry,
        execution_registry=_execution_registry,
        workflow_registry=_workflow_registry,
        approval_registry=_approval_registry,
        event_registry=event_registry,
    )

    _policy_engine = PolicyEngine(
        registry=_policy_registry,
        event_bus=_event_bus,
        publisher=domain_publisher,
    )

    _execution_engine = ExecutionEngine(
        registry=_execution_registry,
        publisher=domain_publisher,
        audit_service=audit,
    )

    _approval_repository = ApprovalRepository()
    _approval_engine = ApprovalEngine(
        registry=_approval_registry,
        repository=_approval_repository,
        publisher=domain_publisher,
        audit_service=audit,
    )

    _workflow_repository = WorkflowRepository()
    _workflow_engine = WorkflowEngine(
        registry=_workflow_registry,
        repository=_workflow_repository,
        backend=InMemoryWorkflowBackend(),
        publisher=domain_publisher,
        audit_service=audit,
        execution_engine=_execution_engine,
        approval_engine=_approval_engine,
    )

    return _intent_engine, _intent_processor, _intent_state_machine, _policy_engine, _execution_engine, _approval_engine


def _supplier_to_dict(supplier: Supplier) -> dict:
    """Serialize a supplier for API responses."""
    return {
        "id": supplier.id,
        "company_name": supplier.company_name,
        "legal_name": supplier.legal_name,
        "contact_name": supplier.contact_name,
        "email": supplier.email,
        "phone": supplier.phone,
        "website": supplier.website,
        "gst_number": supplier.gst_number,
        "tax_id": supplier.tax_id,
        "address": supplier.address,
        "city": supplier.city,
        "state": supplier.state,
        "country": supplier.country,
        "postal_code": supplier.postal_code,
        "currency": supplier.currency,
        "payment_terms": supplier.payment_terms,
        "credit_limit": supplier.credit_limit,
        "lead_time_days": supplier.lead_time_days,
        "category": supplier.category.value,
        "status": supplier.status.value,
        "is_certified": supplier.is_certified,
        "tags": supplier.tags,
    }


def _parse_status(raw: str | None) -> SupplierStatus | None:
    """Parse a status string into a SupplierStatus."""
    if not raw:
        return None
    try:
        return SupplierStatus(raw)
    except ValueError:
        return None


def _parse_category(raw: str | None) -> SupplierCategory | None:
    """Parse a category string into a SupplierCategory."""
    if not raw:
        return None
    try:
        return SupplierCategory(raw)
    except ValueError:
        return None


# =========================================================================
# Dashboard
# =========================================================================

@router.get("/dashboard")
async def get_dashboard() -> dict:
    svc = get_service()
    try:
        suppliers = await svc.suppliers.list_all()
        active = sum(1 for s in suppliers if s.status == SupplierStatus.ACTIVE)
        pending = sum(1 for s in suppliers if s.status == SupplierStatus.PENDING_APPROVAL)
        blacklisted = sum(1 for s in suppliers if s.status == SupplierStatus.BLACKLISTED)
        return {
            "success": True,
            "data": {
                "total_suppliers": len(suppliers),
                "active_suppliers": active,
                "pending_approval_suppliers": pending,
                "blacklisted_suppliers": blacklisted,
                "total_credit_limit": sum(s.credit_limit for s in suppliers),
            },
        }
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Suppliers
# =========================================================================

@router.get("/suppliers")
async def list_suppliers(status: str | None = None) -> dict:
    svc = get_service()
    try:
        if status is not None:
            status_enum = _parse_status(status)
            if status_enum is None:
                return {
                    "success": False,
                    "error": f"Invalid status '{status}'. Must be one of: "
                    + ", ".join(s.value for s in SupplierStatus),
                }
            suppliers = await svc.suppliers.list_by_status(status_enum)
        else:
            suppliers = await svc.suppliers.list_all()
        return {
            "success": True,
            "data": [_supplier_to_dict(s) for s in suppliers],
        }
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/suppliers")
async def create_supplier(request: dict) -> dict:
    """Create a supplier — routed through the Intent pipeline.

    Flow: Create Intent → Validate → Policy Evaluate → Approval (if required)
          → Execute → Audit
    """
    engine, processor, sm, policy_engine, execution_engine, approval_engine = _get_intent_pipeline()

    try:
        company_name = request["company_name"]
    except KeyError:
        return {"success": False, "error": "Missing required field: company_name"}

    user_id = request.get("user_id", "")

    payload: dict[str, str] = {
        "company_name": company_name,
        "legal_name": str(request.get("legal_name", "")),
        "contact_name": str(request.get("contact_name", "")),
        "email": str(request.get("email", "")),
        "phone": str(request.get("phone", "")),
        "website": str(request.get("website", "")),
        "gst_number": str(request.get("gst_number", "")),
        "tax_id": str(request.get("tax_id", "")),
        "address": str(request.get("address", "")),
        "city": str(request.get("city", "")),
        "state": str(request.get("state", "")),
        "country": str(request.get("country", "")),
        "postal_code": str(request.get("postal_code", "")),
        "currency": str(request.get("currency", "USD")),
        "payment_terms": str(request.get("payment_terms", "net_30")),
        "credit_limit": str(request.get("credit_limit", 0.0)),
        "lead_time_days": str(request.get("lead_time_days", 0)),
        "category": str(request.get("category", "product")),
        "is_certified": str(bool(request.get("is_certified", False))),
        "notes": str(request.get("notes", "")),
        "tags": ",".join(str(t) for t in request.get("tags", [])),
    }

    try:
        # 1. Create Intent (DRAFT)
        intent = await engine.create_intent(
            intent_type="procurement.supplier.create",
            description=f"Create supplier {company_name}",
            source=IntentSource.USER,
            created_by=user_id,
            priority=IntentPriority.NORMAL,
            action_payload=payload,
            metadata={"request_source": "api"},
        )

        # Publish create-requested event
        engine.publisher.publish(
            ProcurementSupplierCreateRequested(
                intent_id=intent.intent_id,
                company_name=company_name,
                email=payload["email"],
                credit_limit=float(payload["credit_limit"]),
                payment_terms=payload["payment_terms"],
                aggregate_type="procurement",
                aggregate_id=company_name,
            )
        )

        # 2. Transition DRAFT → PENDING
        await sm.transition(intent, "submit")

        # 3. Validate (IntentProcessor)
        validation_result = await processor.process(intent)
        if not validation_result.is_valid:
            await sm.transition(intent, "reject", payload={"reason": "validation_failed"})
            return {
                "success": False,
                "error": "Intent validation failed",
                "intent_id": intent.intent_id,
                "issues": [
                    {"code": i.code, "message": i.message, "severity": i.severity.value}
                    for i in validation_result.issues
                ],
            }

        # 4. Policy evaluation
        svc = get_service()
        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            tenant_id=intent.tenant_id,
            user_id=user_id,
            configuration={"supplier_repo": svc.supplier_repo},
        )

        if decision.is_denied:
            await sm.transition(intent, "reject", payload={"reason": decision.explanation})
            denied_reasons = "; ".join(r.message for r in decision.rule_results if r.failed)
            return {
                "success": False,
                "error": denied_reasons or decision.explanation,
                "intent_id": intent.intent_id,
            }

        # 5. Approval routing
        if decision.requires_approval:
            approval_request = await approval_engine.receive(
                intent,
                decision,
                correlation_id=intent.intent_id,
                tenant_id=intent.tenant_id,
                user_id=user_id,
            )
            if approval_request is not None:
                return {
                    "success": False,
                    "status": "requires_approval",
                    "approval_request_id": approval_request.id,
                    "intent_id": intent.intent_id,
                    "message": decision.explanation,
                }

        # 6. Transition PENDING → APPROVED → EXECUTING
        await sm.transition(intent, "approve")
        await sm.transition(intent, "execute")

        # 7. Execute via ExecutionEngine
        exec_result = await execution_engine.execute(
            intent,
            decision,
            configuration={"supplier_repo": svc.supplier_repo},
        )

        if exec_result.success:
            # 8a. Transition EXECUTING → COMPLETED
            await sm.transition(intent, "complete")
            return {
                "success": True,
                "data": {
                    "supplier_id": exec_result.output.get("supplier_id", ""),
                    "company_name": exec_result.output.get("company_name", ""),
                    "status": exec_result.output.get("status", ""),
                    "intent_id": intent.intent_id,
                },
            }
        else:
            # 8b. Transition EXECUTING → FAILED
            await sm.transition(intent, "fail")
            return {
                "success": False,
                "error": "; ".join(exec_result.errors),
                "intent_id": intent.intent_id,
            }

    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        logger.exception("Supplier creation pipeline error: company=%s", company_name)
        return {"success": False, "error": str(exc)}


@router.get("/suppliers/{supplier_id}")
async def get_supplier(supplier_id: str) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.get(supplier_id)
        return {"success": True, "data": _supplier_to_dict(supplier)}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.put("/suppliers/{supplier_id}")
async def update_supplier(supplier_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.update(
            supplier_id,
            company_name=request.get("company_name"),
            legal_name=request.get("legal_name"),
            contact_name=request.get("contact_name"),
            email=request.get("email"),
            phone=request.get("phone"),
            website=request.get("website"),
            gst_number=request.get("gst_number"),
            tax_id=request.get("tax_id"),
            address=request.get("address"),
            city=request.get("city"),
            state=request.get("state"),
            country=request.get("country"),
            postal_code=request.get("postal_code"),
            currency=request.get("currency"),
            payment_terms=request.get("payment_terms"),
            credit_limit=request.get("credit_limit"),
            lead_time_days=request.get("lead_time_days"),
            category=_parse_category(request.get("category")),
            is_certified=request.get("is_certified"),
            notes=request.get("notes"),
            tags=request.get("tags"),
            metadata=request.get("metadata"),
        )
        return {
            "success": True,
            "data": {"id": supplier.id, "company_name": supplier.company_name},
        }
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.delete("/suppliers/{supplier_id}")
async def delete_supplier(supplier_id: str) -> dict:
    svc = get_service()
    try:
        deleted = await svc.suppliers.delete(supplier_id)
        return {"success": deleted}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Supplier lifecycle
# =========================================================================

@router.post("/suppliers/{supplier_id}/activate")
async def activate_supplier(supplier_id: str) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.activate(supplier_id)
        return {"success": True, "data": {"id": supplier.id, "status": supplier.status.value}}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/suppliers/{supplier_id}/deactivate")
async def deactivate_supplier(supplier_id: str) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.deactivate(supplier_id)
        return {"success": True, "data": {"id": supplier.id, "status": supplier.status.value}}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/suppliers/{supplier_id}/blacklist")
async def blacklist_supplier(supplier_id: str) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.blacklist(supplier_id)
        return {"success": True, "data": {"id": supplier.id, "status": supplier.status.value}}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/suppliers/{supplier_id}/mark-pending")
async def mark_supplier_pending(supplier_id: str) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.mark_pending(supplier_id)
        return {"success": True, "data": {"id": supplier.id, "status": supplier.status.value}}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Purchase requisitions
# =========================================================================


def _parse_requisition_status(raw: str | None) -> PurchaseRequisitionStatus | None:
    """Parse a status string into a PurchaseRequisitionStatus."""
    if not raw:
        return None
    try:
        return PurchaseRequisitionStatus(raw)
    except ValueError:
        return None


def _build_requisition_payload(request: dict) -> tuple[dict[str, str] | None, str]:
    """Build a string-keyed action_payload for a requisition create intent.

    Line items are serialized to JSON so they fit in the string-keyed
    ``action_payload``. Returns ``(payload, error)``.
    """
    required = ("requestor_id", "department_id", "warehouse_id", "items")
    missing = [f for f in required if not request.get(f)]
    if missing:
        return None, f"Missing required field(s): {', '.join(missing)}"
    items = request.get("items")
    if not isinstance(items, list) or not items:
        return None, "Missing required field: items must be a non-empty list"
    return {
        "requestor_id": str(request["requestor_id"]),
        "department_id": str(request["department_id"]),
        "warehouse_id": str(request["warehouse_id"]),
        "items": json.dumps(items),
        "priority": str(request.get("priority", "medium")),
        "required_date": str(request.get("required_date", "")),
        "currency": str(request.get("currency", "USD")),
        "remarks": str(request.get("remarks", "")),
    }, ""


def _requisition_configuration() -> dict[str, object]:
    """Policy configuration for requisition intents.

    Exposes the reference repositories the data rules validate against.
    """
    svc = get_service()
    return {
        "department_repo": svc.department_repo,
        "warehouse_repo": svc.warehouse_repo,
        "product_repo": get_product_repo(),
    }


async def _pipeline_execute(
    intent_type: str,
    description: str,
    user_id: str,
    payload: dict[str, str],
    requested_event_factory: Callable[[str], Any] | None,
    configuration: dict[str, object],
) -> dict:
    """Run a requisition intent through the full intent pipeline.

    Mirrors the supplier creation flow:
    create intent → publish requested event → submit → validate → policy
    → approval (when required) → execute → audit.
    """
    engine, processor, sm, policy_engine, execution_engine, approval_engine = _get_intent_pipeline()

    try:
        intent = await engine.create_intent(
            intent_type=intent_type,
            description=description,
            source=IntentSource.USER,
            created_by=user_id,
            priority=IntentPriority.NORMAL,
            action_payload=payload,
            metadata={"request_source": "api"},
        )

        if requested_event_factory is not None:
            engine.publisher.publish(requested_event_factory(intent.intent_id))

        await sm.transition(intent, "submit")

        validation_result = await processor.process(intent)
        if not validation_result.is_valid:
            await sm.transition(intent, "reject", payload={"reason": "validation_failed"})
            return {
                "success": False,
                "error": "Intent validation failed",
                "intent_id": intent.intent_id,
                "issues": [
                    {"code": i.code, "message": i.message, "severity": i.severity.value}
                    for i in validation_result.issues
                ],
            }

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            tenant_id=intent.tenant_id,
            user_id=user_id,
            configuration=configuration,
        )

        if decision.is_denied:
            await sm.transition(intent, "reject", payload={"reason": decision.explanation})
            denied_reasons = "; ".join(r.message for r in decision.rule_results if r.failed)
            return {
                "success": False,
                "error": denied_reasons or decision.explanation,
                "intent_id": intent.intent_id,
            }

        if decision.requires_approval:
            approval_request = await approval_engine.receive(
                intent,
                decision,
                correlation_id=intent.intent_id,
                tenant_id=intent.tenant_id,
                user_id=user_id,
            )
            if approval_request is not None:
                return {
                    "success": False,
                    "status": "requires_approval",
                    "approval_request_id": approval_request.id,
                    "intent_id": intent.intent_id,
                    "message": decision.explanation,
                }

        await sm.transition(intent, "approve")
        await sm.transition(intent, "execute")

        exec_result = await execution_engine.execute(
            intent,
            decision,
            configuration=configuration,
        )

        if exec_result.success:
            await sm.transition(intent, "complete")
            return {"success": True, "data": exec_result.output, "intent_id": intent.intent_id}

        await sm.transition(intent, "fail")
        return {
            "success": False,
            "error": "; ".join(exec_result.errors),
            "intent_id": intent.intent_id,
        }

    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        logger.exception("Requisition intent pipeline error: intent_type=%s", intent_type)
        return {"success": False, "error": str(exc)}


@router.get("/requisitions")
async def list_requisitions(status: str | None = None) -> dict:
    svc = get_service()
    try:
        if status is not None:
            status_enum = _parse_requisition_status(status)
            if status_enum is None:
                return {
                    "success": False,
                    "error": f"Invalid status '{status}'. Must be one of: "
                    + ", ".join(s.value for s in PurchaseRequisitionStatus),
                }
            requisitions = await svc.requisitions.list_by_status(status_enum)
        else:
            requisitions = await svc.requisitions.list_all()
        return {
            "success": True,
            "data": [r.to_dict() for r in requisitions],
        }
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.get("/requisitions/{requisition_id}")
async def get_requisition(requisition_id: str) -> dict:
    svc = get_service()
    try:
        requisition = await svc.requisitions.get(requisition_id)
        return {"success": True, "data": requisition.to_dict()}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/requisitions")
async def create_requisition(request: dict) -> dict:
    """Create a draft purchase requisition — routed through the Intent pipeline."""
    payload, error = _build_requisition_payload(request)
    if error:
        return {"success": False, "error": error}

    user_id = request.get("user_id", "")
    return await _pipeline_execute(
        intent_type="procurement.requisition.create",
        description=f"Create purchase requisition for {payload['requestor_id']}",
        user_id=user_id,
        payload=payload,
        requested_event_factory=lambda intent_id: ProcurementRequisitionCreateRequested(
            intent_id=intent_id,
            requestor_id=payload["requestor_id"],
            department_id=payload["department_id"],
            warehouse_id=payload["warehouse_id"],
            total_amount=0.0,
            priority=payload["priority"],
            aggregate_type="procurement",
            aggregate_id=payload["requestor_id"],
        ),
        configuration=_requisition_configuration(),
    )


@router.put("/requisitions/{requisition_id}")
async def update_requisition(requisition_id: str, request: dict) -> dict:
    """Update a draft purchase requisition — routed through the Intent pipeline.

    The intent payload carries the full requisition state (current values
    merged with the request overrides) so the policy data rules validate
    the complete resource, matching PUT semantics.
    """
    svc = get_service()
    try:
        current = await svc.requisitions.get(requisition_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}

    items = (
        request.get("items")
        if request.get("items") is not None
        else [i.to_dict() for i in current.items]
    )
    payload: dict[str, str] = {
        "requisition_id": requisition_id,
        "requestor_id": current.requestor_id,
        "department_id": str(request.get("department_id", current.department_id)),
        "warehouse_id": str(request.get("warehouse_id", current.warehouse_id)),
        "items": json.dumps(items),
        "priority": str(request.get("priority", current.priority.value)),
        "required_date": str(
            request.get(
                "required_date",
                current.required_date.isoformat() if current.required_date else "",
            )
        ),
        "currency": str(request.get("currency", current.currency)),
        "remarks": str(request.get("remarks", current.remarks)),
    }

    user_id = request.get("user_id", "")
    return await _pipeline_execute(
        intent_type="procurement.requisition.update",
        description=f"Update purchase requisition {requisition_id}",
        user_id=user_id,
        payload=payload,
        requested_event_factory=None,
        configuration=_requisition_configuration(),
    )


@router.post("/requisitions/{requisition_id}/submit")
async def submit_requisition(requisition_id: str, request: dict) -> dict:
    """Submit a purchase requisition for approval — routed through the Intent pipeline.

    The RequisitionApprovalRequiredRule routes every submission through
    the Employee → Department Manager → Purchase Manager approval chain.
    """
    payload: dict[str, str] = {"requisition_id": requisition_id}
    if request.get("total_amount") is not None:
        payload["total_amount"] = str(request["total_amount"])

    user_id = request.get("user_id", "")
    return await _pipeline_execute(
        intent_type="procurement.requisition.submit",
        description=f"Submit purchase requisition {requisition_id}",
        user_id=user_id,
        payload=payload,
        requested_event_factory=lambda intent_id: ProcurementRequisitionSubmitRequested(
            intent_id=intent_id,
            requisition_id=requisition_id,
            requestor_id=user_id,
            total_amount=float(payload.get("total_amount", 0.0) or 0.0),
            aggregate_type="procurement",
            aggregate_id=requisition_id,
        ),
        configuration=_requisition_configuration(),
    )


@router.post("/requisitions/{requisition_id}/cancel")
async def cancel_requisition(requisition_id: str, request: dict) -> dict:
    """Cancel an active purchase requisition — routed through the Intent pipeline."""
    payload: dict[str, str] = {
        "requisition_id": requisition_id,
        "reason": str(request.get("reason", "")),
    }

    user_id = request.get("user_id", "")
    return await _pipeline_execute(
        intent_type="procurement.requisition.cancel",
        description=f"Cancel purchase requisition {requisition_id}",
        user_id=user_id,
        payload=payload,
        requested_event_factory=lambda intent_id: ProcurementRequisitionCancelRequested(
            intent_id=intent_id,
            requisition_id=requisition_id,
            reason=payload["reason"],
            aggregate_type="procurement",
            aggregate_id=requisition_id,
        ),
        configuration=_requisition_configuration(),
    )


# =========================================================================
# Request for Quotation (RFQ)
# =========================================================================


def _parse_rfq_status(raw: str | None) -> RFQStatus | None:
    """Parse a status string into an RFQStatus."""
    if not raw:
        return None
    try:
        return RFQStatus(raw)
    except ValueError:
        return None


def _rfq_configuration() -> dict[str, object]:
    """Policy configuration for RFQ intents.

    Exposes the reference repositories the data rules validate against.
    """
    svc = get_service()
    return {
        "requisition_repo": svc.requisition_repo,
        "supplier_repo": svc.supplier_repo,
        "quotation_repo": svc.quotation_repo,
    }


def _build_rfq_create_payload(request: dict) -> tuple[dict[str, str] | None, str]:
    """Build a string-keyed action_payload for an RFQ create intent.

    Line items are serialized to JSON so they fit in the string-keyed
    ``action_payload``. Returns ``(payload, error)``.
    """
    required = (
        "purchase_requisition_id",
        "title",
        "issue_date",
        "closing_date",
        "items",
    )
    missing = [f for f in required if not request.get(f)]
    if missing:
        return None, f"Missing required field(s): {', '.join(missing)}"
    items = request.get("items")
    if not isinstance(items, list) or not items:
        return None, "Missing required field: items must be a non-empty list"
    return {
        "purchase_requisition_id": str(request["purchase_requisition_id"]),
        "title": str(request["title"]),
        "description": str(request.get("description", "")),
        "issue_date": str(request["issue_date"]),
        "closing_date": str(request["closing_date"]),
        "currency": str(request.get("currency", "USD")),
        "remarks": str(request.get("remarks", "")),
        "items": json.dumps(items),
    }, ""


async def _rfq_pipeline_execute(
    intent_type: str,
    description: str,
    user_id: str,
    payload: dict[str, str],
    *,
    force_approval: bool = False,
    configuration: dict[str, object] | None = None,
) -> dict:
    """Run an RFQ intent through the full intent pipeline.

    Mirrors the requisition flow: create intent → submit → validate →
    policy → approval (when required) → execute → audit. When
    ``force_approval`` is set (RFQ award), a REQUIRES_APPROVAL decision
    is synthesized so the intent always routes through the registered
    approval chain regardless of the policy outcome.
    """
    engine, processor, sm, policy_engine, execution_engine, approval_engine = _get_intent_pipeline()
    config = configuration if configuration is not None else _rfq_configuration()

    try:
        intent = await engine.create_intent(
            intent_type=intent_type,
            description=description,
            source=IntentSource.USER,
            created_by=user_id,
            priority=IntentPriority.NORMAL,
            action_payload=payload,
            metadata={"request_source": "api"},
        )

        await sm.transition(intent, "submit")

        validation_result = await processor.process(intent)
        if not validation_result.is_valid:
            await sm.transition(intent, "reject", payload={"reason": "validation_failed"})
            return {
                "success": False,
                "error": "Intent validation failed",
                "intent_id": intent.intent_id,
                "issues": [
                    {"code": i.code, "message": i.message, "severity": i.severity.value}
                    for i in validation_result.issues
                ],
            }

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            tenant_id=intent.tenant_id,
            user_id=user_id,
            configuration=config,
        )

        if decision.is_denied:
            await sm.transition(intent, "reject", payload={"reason": decision.explanation})
            denied_reasons = "; ".join(r.message for r in decision.rule_results if r.failed)
            return {
                "success": False,
                "error": denied_reasons or decision.explanation,
                "intent_id": intent.intent_id,
            }

        if force_approval:
            decision = PolicyDecision(
                decision=DecisionValue.REQUIRES_APPROVAL,
                rule_results=decision.rule_results,
                explanation="RFQ award requires procurement manager approval",
            )

        if decision.requires_approval:
            approval_request = await approval_engine.receive(
                intent,
                decision,
                correlation_id=intent.intent_id,
                tenant_id=intent.tenant_id,
                user_id=user_id,
            )
            if approval_request is not None:
                return {
                    "success": False,
                    "status": "requires_approval",
                    "approval_request_id": approval_request.id,
                    "intent_id": intent.intent_id,
                    "message": decision.explanation,
                }

        await sm.transition(intent, "approve")
        await sm.transition(intent, "execute")

        exec_result = await execution_engine.execute(
            intent,
            decision,
            configuration=config,
        )

        if exec_result.success:
            await sm.transition(intent, "complete")
            return {"success": True, "data": exec_result.output, "intent_id": intent.intent_id}

        await sm.transition(intent, "fail")
        return {
            "success": False,
            "error": "; ".join(exec_result.errors),
            "intent_id": intent.intent_id,
        }

    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        logger.exception("RFQ intent pipeline error: intent_type=%s", intent_type)
        return {"success": False, "error": str(exc)}


@router.get("/rfqs")
async def list_rfqs(status: str | None = None) -> dict:
    svc = get_service()
    try:
        if status is not None:
            status_enum = _parse_rfq_status(status)
            if status_enum is None:
                return {
                    "success": False,
                    "error": f"Invalid status '{status}'. Must be one of: "
                    + ", ".join(s.value for s in RFQStatus),
                }
            rfqs = await svc.rfq_repo.get_by_status(status_enum)
        else:
            rfqs = await svc.rfq_repo.list_all()
        return {
            "success": True,
            "data": [r.to_dict() for r in rfqs],
        }
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.get("/rfqs/{rfq_id}")
async def get_rfq(rfq_id: str) -> dict:
    svc = get_service()
    try:
        rfq = await svc.rfqs.rfq_repo.get_by_id(rfq_id)
        if rfq is None:
            return {"success": False, "error": f"RFQ '{rfq_id}' not found"}
        return {"success": True, "data": rfq.to_dict()}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/rfqs")
async def create_rfq(request: dict) -> dict:
    """Create a draft RFQ — routed through the Intent pipeline."""
    payload, error = _build_rfq_create_payload(request)
    if error:
        return {"success": False, "error": error}

    user_id = request.get("user_id", "")
    return await _rfq_pipeline_execute(
        intent_type=INTENT_TYPE_RFQ_CREATE,
        description=f"Create RFQ for requisition {payload['purchase_requisition_id']}",
        user_id=user_id,
        payload=payload,
    )


@router.put("/rfqs/{rfq_id}")
async def update_rfq(rfq_id: str, request: dict) -> dict:
    """Update a draft RFQ — routed through the Intent pipeline.

    The intent payload carries the full RFQ state (current values merged
    with the request overrides) so the policy data rules validate the
    complete resource, matching PUT semantics.
    """
    svc = get_service()
    try:
        current = await svc.rfqs.rfq_repo.get_by_id(rfq_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"RFQ '{rfq_id}' not found"}

    items = (
        request.get("items")
        if request.get("items") is not None
        else [i.to_dict() for i in current.items]
    )
    payload: dict[str, str] = {
        "rfq_id": rfq_id,
        "rfq_number": current.rfq_number,
        "title": str(request.get("title", current.title)),
        "description": str(request.get("description", current.description)),
        "issue_date": str(
            request.get(
                "issue_date",
                current.issue_date.isoformat() if current.issue_date else "",
            )
        ),
        "closing_date": str(
            request.get(
                "closing_date",
                current.closing_date.isoformat() if current.closing_date else "",
            )
        ),
        "currency": str(request.get("currency", current.currency)),
        "remarks": str(request.get("remarks", current.remarks)),
        "items": json.dumps(items),
    }

    user_id = request.get("user_id", "")
    return await _rfq_pipeline_execute(
        intent_type=INTENT_TYPE_RFQ_UPDATE,
        description=f"Update RFQ {rfq_id}",
        user_id=user_id,
        payload=payload,
    )


@router.post("/rfqs/{rfq_id}/issue")
async def issue_rfq(rfq_id: str, request: dict) -> dict:
    """Issue an RFQ to suppliers — routed through the Intent pipeline."""
    svc = get_service()
    try:
        current = await svc.rfqs.rfq_repo.get_by_id(rfq_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"RFQ '{rfq_id}' not found"}

    payload: dict[str, str] = {
        "rfq_id": rfq_id,
        "rfq_number": current.rfq_number,
        "issue_date": str(
            request.get(
                "issue_date",
                current.issue_date.isoformat() if current.issue_date else "",
            )
        ),
        "closing_date": str(
            request.get(
                "closing_date",
                current.closing_date.isoformat() if current.closing_date else "",
            )
        ),
        "supplier_ids": json.dumps([str(s) for s in request.get("supplier_ids", [])]),
    }

    user_id = request.get("user_id", "")
    return await _rfq_pipeline_execute(
        intent_type=INTENT_TYPE_RFQ_ISSUE,
        description=f"Issue RFQ {rfq_id} to suppliers",
        user_id=user_id,
        payload=payload,
    )


@router.post("/rfqs/{rfq_id}/supplier-quotations")
async def submit_supplier_quotation(rfq_id: str, request: dict) -> dict:
    """Submit a supplier quotation for an RFQ — routed through the Intent pipeline."""
    required = ("supplier_id", "total_amount")
    missing = [f for f in required if request.get(f) is None]
    if missing:
        return {"success": False, "error": f"Missing required field(s): {', '.join(missing)}"}

    payload: dict[str, str] = {
        "rfq_id": rfq_id,
        "supplier_id": str(request["supplier_id"]),
        "submission_date": str(request.get("submission_date", "")),
        "currency": str(request.get("currency", "USD")),
        "delivery_days": str(request.get("delivery_days", "0") or 0),
        "payment_terms": str(request.get("payment_terms", "")),
        "total_amount": str(request["total_amount"]),
        "remarks": str(request.get("remarks", "")),
        "items": json.dumps(request.get("items", [])),
    }

    user_id = request.get("user_id", "")
    return await _rfq_pipeline_execute(
        intent_type=INTENT_TYPE_SUPPLIER_QUOTATION_SUBMIT,
        description=f"Submit supplier quotation for RFQ {rfq_id}",
        user_id=user_id,
        payload=payload,
    )


@router.get("/rfqs/{rfq_id}/quotations")
async def list_rfq_quotations(rfq_id: str) -> dict:
    svc = get_service()
    try:
        rfq = await svc.rfqs.rfq_repo.get_by_id(rfq_id)
        if rfq is None:
            return {"success": False, "error": f"RFQ '{rfq_id}' not found"}
        quotations = await svc.rfqs.quotation_repo.get_by_rfq(rfq_id)
        return {
            "success": True,
            "data": [q.to_dict() for q in quotations],
        }
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/rfqs/{rfq_id}/close")
async def close_rfq(rfq_id: str, request: dict) -> dict:
    """Close an RFQ to further quotations — routed through the Intent pipeline."""
    svc = get_service()
    try:
        current = await svc.rfqs.rfq_repo.get_by_id(rfq_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"RFQ '{rfq_id}' not found"}

    payload: dict[str, str] = {
        "rfq_id": rfq_id,
        "rfq_number": current.rfq_number,
    }

    user_id = request.get("user_id", "")
    return await _rfq_pipeline_execute(
        intent_type=INTENT_TYPE_RFQ_CLOSE,
        description=f"Close RFQ {rfq_id}",
        user_id=user_id,
        payload=payload,
    )


@router.post("/rfqs/{rfq_id}/award")
async def award_rfq(rfq_id: str, request: dict) -> dict:
    """Award an RFQ to a winning quotation — routed through the Intent pipeline.

    The award always routes through the procurement manager approval
    chain (RFQ_AWARD_APPROVAL_CHAIN), so the endpoint synthesizes a
    REQUIRES_APPROVAL decision regardless of the policy outcome.
    """
    svc = get_service()
    try:
        current = await svc.rfqs.rfq_repo.get_by_id(rfq_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"RFQ '{rfq_id}' not found"}

    required = ("quotation_id",)
    missing = [f for f in required if request.get(f) is None]
    if missing:
        return {"success": False, "error": f"Missing required field(s): {', '.join(missing)}"}

    quotation = await svc.rfqs.quotation_repo.get_by_id(str(request["quotation_id"]))
    if quotation is None:
        return {
            "success": False,
            "error": f"Supplier quotation '{request['quotation_id']}' not found",
        }

    payload: dict[str, str] = {
        "rfq_id": rfq_id,
        "rfq_number": current.rfq_number,
        "quotation_id": quotation.id,
        "supplier_id": quotation.supplier_id,
        "total_amount": str(quotation.total_amount),
        "remarks": str(request.get("remarks", "")),
    }

    user_id = request.get("user_id", "")
    return await _rfq_pipeline_execute(
        intent_type=INTENT_TYPE_RFQ_AWARD,
        description=f"Award RFQ {rfq_id} to supplier {quotation.supplier_id}",
        user_id=user_id,
        payload=payload,
        force_approval=True,
    )


# =========================================================================
# Purchase orders
# =========================================================================

_PO_INTENT_TYPES = (
    INTENT_TYPE_PURCHASE_ORDER_CREATE,
    INTENT_TYPE_PURCHASE_ORDER_ISSUE,
    INTENT_TYPE_PURCHASE_ORDER_CANCEL,
    INTENT_TYPE_PURCHASE_ORDER_CLOSE,
)


def _parse_po_status(raw: str | None) -> PurchaseOrderStatus | None:
    """Parse a status string into a PurchaseOrderStatus."""
    if not raw:
        return None
    try:
        return PurchaseOrderStatus(raw)
    except ValueError:
        return None


def _po_configuration() -> dict[str, object]:
    """Policy configuration for purchase order intents.

    Exposes the reference repositories the data rules validate against.
    """
    svc = get_service()
    return {
        "supplier_repo": svc.supplier_repo,
        "quotation_repo": svc.quotation_repo,
        "po_repo": svc.po_repo,
    }


def _build_po_create_payload(request: dict) -> tuple[dict[str, str] | None, str]:
    """Build a string-keyed action_payload for a purchase order create intent.

    Line items are serialized to JSON so they fit in the string-keyed
    ``action_payload``. Returns ``(payload, error)``.
    """
    required = ("supplier_id", "items")
    missing = [f for f in required if not request.get(f)]
    if missing:
        return None, f"Missing required field(s): {', '.join(missing)}"
    items = request.get("items")
    if not isinstance(items, list) or not items:
        return None, "Missing required field: items must be a non-empty list"
    return {
        "supplier_id": str(request["supplier_id"]),
        "purchase_requisition_id": str(request.get("purchase_requisition_id", "")),
        "rfq_id": str(request.get("rfq_id", "")),
        "quotation_id": str(request.get("quotation_id", "")),
        "order_date": str(request.get("order_date", "")),
        "expected_delivery": str(request.get("expected_delivery", "")),
        "currency": str(request.get("currency", "USD")),
        "remarks": str(request.get("remarks", "")),
        "items": json.dumps(items),
    }, ""


def _build_po_issue_payload(
    po_id: str,
    current: PurchaseOrder,
    request: dict,
) -> dict[str, str]:
    """Build a string-keyed action_payload for a purchase order issue intent."""
    return {
        "po_id": po_id,
        "po_number": current.po_number,
        "order_date": str(
            request.get(
                "order_date",
                current.order_date.isoformat() if current.order_date else "",
            )
        ),
        "expected_delivery": str(
            request.get(
                "expected_delivery",
                current.expected_delivery.isoformat() if current.expected_delivery else "",
            )
        ),
    }


def _build_po_cancel_payload(
    po_id: str,
    current: PurchaseOrder,
    request: dict,
) -> dict[str, str]:
    """Build a string-keyed action_payload for a purchase order cancel intent."""
    return {
        "po_id": po_id,
        "po_number": current.po_number,
        "reason": str(request.get("reason", "")),
    }


def _build_po_close_payload(
    po_id: str,
    current: PurchaseOrder,
) -> dict[str, str]:
    """Build a string-keyed action_payload for a purchase order close intent."""
    return {
        "po_id": po_id,
        "po_number": current.po_number,
    }


def _find_po_workflow(po_id: str) -> WorkflowInstance | None:
    """Return the workflow instance tracking a purchase order, if any."""
    engine = _workflow_engine
    if engine is None:
        return None
    for instance in engine.list_instances():
        if instance.metadata.get("po_id") == po_id:
            return instance
    return None


async def _start_po_workflow(
    po_id: str,
    intent_id: str,
    user_id: str,
) -> WorkflowInstance | None:
    """Start a purchase order workflow and advance to the issue approval step."""
    engine = _workflow_engine
    if engine is None:
        return None
    instance = await engine.start(
        PO_WORKFLOW_ID,
        intent_id=intent_id,
        created_by=user_id,
        metadata={"po_id": po_id},
    )
    return await engine.advance(instance.id)


async def _advance_po_workflow(
    po_id: str,
    *,
    to_complete: bool = False,
) -> WorkflowInstance | None:
    """Advance the workflow tracking a purchase order.

    Resumes a waiting instance first. When ``to_complete`` is set the
    workflow is advanced through its remaining steps until it reaches a
    terminal state (used after the final close operation).
    """
    engine = _workflow_engine
    if engine is None:
        return None
    instance = _find_po_workflow(po_id)
    if instance is None or instance.is_terminal:
        return instance
    if instance.is_waiting:
        instance = await engine.resume(instance.id)
    instance = await engine.advance(instance.id)
    if to_complete and instance.is_active:
        instance = await engine.advance(instance.id)
    return instance


async def _po_pipeline_execute(
    intent_type: str,
    description: str,
    user_id: str,
    payload: dict[str, str],
    *,
    force_approval: bool = False,
    start_workflow: bool = False,
) -> dict:
    """Run a purchase order intent through the full intent pipeline.

    Mirrors the RFQ flow: create intent → submit → validate → policy →
    approval (when required) → execute → audit. When ``force_approval``
    is set (purchase order issue), a REQUIRES_APPROVAL decision is
    synthesized so the intent always routes through the registered
    approval chain. When ``start_workflow`` is set (purchase order
    create), a purchase order workflow instance is started and advanced
    to the issue approval step.
    """
    engine, processor, sm, policy_engine, execution_engine, approval_engine = _get_intent_pipeline()

    try:
        intent = await engine.create_intent(
            intent_type=intent_type,
            description=description,
            source=IntentSource.USER,
            created_by=user_id,
            priority=IntentPriority.NORMAL,
            action_payload=payload,
            metadata={"request_source": "api"},
        )

        await sm.transition(intent, "submit")

        validation_result = await processor.process(intent)
        if not validation_result.is_valid:
            await sm.transition(intent, "reject", payload={"reason": "validation_failed"})
            return {
                "success": False,
                "error": "Intent validation failed",
                "intent_id": intent.intent_id,
                "issues": [
                    {"code": i.code, "message": i.message, "severity": i.severity.value}
                    for i in validation_result.issues
                ],
            }

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            tenant_id=intent.tenant_id,
            user_id=user_id,
            configuration=_po_configuration(),
        )

        if decision.is_denied:
            await sm.transition(intent, "reject", payload={"reason": decision.explanation})
            denied_reasons = "; ".join(r.message for r in decision.rule_results if r.failed)
            return {
                "success": False,
                "error": denied_reasons or decision.explanation,
                "intent_id": intent.intent_id,
            }

        if force_approval:
            decision = PolicyDecision(
                decision=DecisionValue.REQUIRES_APPROVAL,
                rule_results=decision.rule_results,
                explanation="Purchase order issue requires procurement manager approval",
            )

        if decision.requires_approval:
            approval_request = await approval_engine.receive(
                intent,
                decision,
                correlation_id=intent.intent_id,
                tenant_id=intent.tenant_id,
                user_id=user_id,
            )
            if approval_request is not None:
                return {
                    "success": False,
                    "status": "requires_approval",
                    "approval_request_id": approval_request.id,
                    "intent_id": intent.intent_id,
                    "message": decision.explanation,
                }

        await sm.transition(intent, "approve")
        await sm.transition(intent, "execute")

        exec_result = await execution_engine.execute(
            intent,
            decision,
            configuration=_po_configuration(),
        )

        if exec_result.success:
            await sm.transition(intent, "complete")
            data: dict[str, object] = dict(exec_result.output)
            if start_workflow and intent_type == INTENT_TYPE_PURCHASE_ORDER_CREATE:
                po_id = str(exec_result.output.get("po_id", ""))
                if po_id:
                    instance = await _start_po_workflow(po_id, intent.intent_id, user_id)
                    if instance is not None:
                        data["workflow_instance_id"] = instance.id
                        data["workflow_status"] = instance.status.value
            return {"success": True, "data": data, "intent_id": intent.intent_id}

        await sm.transition(intent, "fail")
        return {
            "success": False,
            "error": "; ".join(exec_result.errors),
            "intent_id": intent.intent_id,
        }

    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        logger.exception("Purchase order intent pipeline error: intent_type=%s", intent_type)
        return {"success": False, "error": str(exc)}


@router.get("/purchase-orders")
async def list_purchase_orders(status: str | None = None) -> dict:
    svc = get_service()
    try:
        if status is not None:
            status_enum = _parse_po_status(status)
            if status_enum is None:
                return {
                    "success": False,
                    "error": f"Invalid status '{status}'. Must be one of: "
                    + ", ".join(s.value for s in PurchaseOrderStatus),
                }
            orders = await svc.po_repo.by_status(status_enum)
        else:
            orders = await svc.po_repo.list_all()
        return {
            "success": True,
            "data": [po.to_dict() for po in orders],
        }
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.get("/purchase-orders/{po_id}")
async def get_purchase_order(po_id: str) -> dict:
    svc = get_service()
    try:
        po = await svc.po_repo.get_by_id(po_id)
        if po is None:
            return {"success": False, "error": f"Purchase order '{po_id}' not found"}
        return {"success": True, "data": po.to_dict()}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/purchase-orders")
async def create_purchase_order(request: dict) -> dict:
    """Create a draft purchase order — routed through the Intent pipeline.

    On success a purchase order workflow instance is started and advanced
    to the issue approval step.
    """
    payload, error = _build_po_create_payload(request)
    if error:
        return {"success": False, "error": error}

    user_id = request.get("user_id", "")
    return await _po_pipeline_execute(
        intent_type=INTENT_TYPE_PURCHASE_ORDER_CREATE,
        description=f"Create purchase order for supplier {payload['supplier_id']}",
        user_id=user_id,
        payload=payload,
        start_workflow=True,
    )


@router.post("/purchase-orders/{po_id}/issue")
async def issue_purchase_order(po_id: str, request: dict) -> dict:
    """Issue a purchase order to a supplier — routed through the Intent pipeline.

    Issuance always routes through the procurement manager approval chain
    (PO_ISSUE_APPROVAL_CHAIN), so the endpoint synthesizes a
    REQUIRES_APPROVAL decision regardless of the policy outcome.
    """
    svc = get_service()
    try:
        current = await svc.po_repo.get_by_id(po_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"Purchase order '{po_id}' not found"}

    payload = _build_po_issue_payload(po_id, current, request)
    user_id = request.get("user_id", "")
    return await _po_pipeline_execute(
        intent_type=INTENT_TYPE_PURCHASE_ORDER_ISSUE,
        description=f"Issue purchase order {po_id} to supplier",
        user_id=user_id,
        payload=payload,
        force_approval=True,
    )


@router.post("/purchase-orders/{po_id}/cancel")
async def cancel_purchase_order(po_id: str, request: dict) -> dict:
    """Cancel a draft or issued purchase order — routed through the Intent pipeline."""
    svc = get_service()
    try:
        current = await svc.po_repo.get_by_id(po_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"Purchase order '{po_id}' not found"}

    payload = _build_po_cancel_payload(po_id, current, request)
    user_id = request.get("user_id", "")
    return await _po_pipeline_execute(
        intent_type=INTENT_TYPE_PURCHASE_ORDER_CANCEL,
        description=f"Cancel purchase order {po_id}",
        user_id=user_id,
        payload=payload,
    )


@router.post("/purchase-orders/{po_id}/close")
async def close_purchase_order(po_id: str, request: dict) -> dict:
    """Close an issued purchase order as fulfilled — routed through the Intent pipeline.

    On success the tracking workflow is advanced through its remaining
    steps to completion.
    """
    svc = get_service()
    try:
        current = await svc.po_repo.get_by_id(po_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"Purchase order '{po_id}' not found"}

    payload = _build_po_close_payload(po_id, current)
    user_id = request.get("user_id", "")
    result = await _po_pipeline_execute(
        intent_type=INTENT_TYPE_PURCHASE_ORDER_CLOSE,
        description=f"Close purchase order {po_id}",
        user_id=user_id,
        payload=payload,
    )
    if result.get("success"):
        await _advance_po_workflow(po_id, to_complete=True)
    return result


@router.get("/purchase-orders/{po_id}/workflow")
async def get_purchase_order_workflow(po_id: str) -> dict:
    """Get the workflow status tracking a purchase order lifecycle."""
    instance = _find_po_workflow(po_id)
    if instance is None:
        return {
            "success": False,
            "error": f"No workflow instance for purchase order '{po_id}'",
        }
    return {
        "success": True,
        "data": {
            "workflow_instance_id": instance.id,
            "definition_id": instance.definition_id,
            "status": instance.status.value,
            "current_step": instance.current_step,
            "created_by": instance.created_by,
            "step_count": len(instance.step_results),
        },
    }


# =========================================================================
# Goods receipts
# =========================================================================

_GRN_INTENT_TYPES = (
    INTENT_TYPE_GOODS_RECEIPT_CREATE,
    INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
    INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
    INTENT_TYPE_GOODS_RECEIPT_CANCEL,
)


def _parse_grn_status(raw: str | None) -> GoodsReceiptStatus | None:
    """Parse a status string into a GoodsReceiptStatus."""
    if not raw:
        return None
    try:
        return GoodsReceiptStatus(raw)
    except ValueError:
        return None


def _grn_configuration() -> dict[str, object]:
    """Policy configuration for goods receipt intents.

    Exposes the reference repositories the data rules validate against.
    """
    svc = get_service()
    return {
        "po_repo": svc.po_repo,
        "supplier_repo": svc.supplier_repo,
        "grn_repo": svc.grn_repo,
    }


def _build_grn_create_payload(request: dict) -> tuple[dict[str, str] | None, str]:
    """Build a string-keyed action_payload for a goods receipt create intent.

    Line items are serialized to JSON so they fit in the string-keyed
    ``action_payload``. Returns ``(payload, error)``.
    """
    required = ("po_id", "supplier_id", "warehouse_id", "items")
    missing = [f for f in required if not request.get(f)]
    if missing:
        return None, f"Missing required field(s): {', '.join(missing)}"
    items = request.get("items")
    if not isinstance(items, list) or not items:
        return None, "Missing required field: items must be a non-empty list"
    return {
        "po_id": str(request["po_id"]),
        "supplier_id": str(request["supplier_id"]),
        "warehouse_id": str(request["warehouse_id"]),
        "received_date": str(request.get("received_date", "")),
        "remarks": str(request.get("remarks", "")),
        "items": json.dumps(items),
    }, ""


def _build_grn_receive_payload(
    grn_id: str,
    current: GoodsReceipt,
    request: dict,
) -> dict[str, str]:
    """Build a string-keyed action_payload for a goods receipt receive intent."""
    return {
        "grn_id": grn_id,
        "grn_number": current.grn_number,
    }


def _build_grn_complete_payload(
    grn_id: str,
    current: GoodsReceipt,
) -> dict[str, str]:
    """Build a string-keyed action_payload for a goods receipt complete intent."""
    return {
        "grn_id": grn_id,
        "grn_number": current.grn_number,
    }


def _build_grn_cancel_payload(
    grn_id: str,
    current: GoodsReceipt,
    request: dict,
) -> dict[str, str]:
    """Build a string-keyed action_payload for a goods receipt cancel intent."""
    return {
        "grn_id": grn_id,
        "grn_number": current.grn_number,
        "reason": str(request.get("reason", "")),
    }


def _find_grn_workflow(grn_id: str) -> WorkflowInstance | None:
    """Return the workflow instance tracking a goods receipt, if any."""
    engine = _workflow_engine
    if engine is None:
        return None
    for instance in engine.list_instances():
        if instance.metadata.get("grn_id") == grn_id:
            return instance
    return None


async def _start_grn_workflow(
    grn_id: str,
    intent_id: str,
    user_id: str,
) -> WorkflowInstance | None:
    """Start a goods receipt workflow and advance to the receive approval step."""
    engine = _workflow_engine
    if engine is None:
        return None
    instance = await engine.start(
        GRN_WORKFLOW_ID,
        intent_id=intent_id,
        created_by=user_id,
        metadata={"grn_id": grn_id},
    )
    return await engine.advance(instance.id)


async def _advance_grn_workflow(
    grn_id: str,
    *,
    to_complete: bool = False,
) -> WorkflowInstance | None:
    """Advance the workflow tracking a goods receipt.

    Resumes a waiting instance first. When ``to_complete`` is set the
    workflow is advanced through its remaining steps until it reaches a
    terminal state (used after the final complete operation).
    """
    engine = _workflow_engine
    if engine is None:
        return None
    instance = _find_grn_workflow(grn_id)
    if instance is None or instance.is_terminal:
        return instance
    if instance.is_waiting:
        instance = await engine.resume(instance.id)
    instance = await engine.advance(instance.id)
    if to_complete and instance.is_active:
        instance = await engine.advance(instance.id)
    return instance


async def _grn_pipeline_execute(
    intent_type: str,
    description: str,
    user_id: str,
    payload: dict[str, str],
    *,
    force_approval: bool = False,
    start_workflow: bool = False,
) -> dict:
    """Run a goods receipt intent through the full intent pipeline.

    Mirrors the purchase order flow: create intent → submit → validate →
    policy → approval (when required) → execute → audit. When
    ``force_approval`` is set (goods receipt receive), a REQUIRES_APPROVAL
    decision is synthesized so the intent always routes through the
    registered approval chain. When ``start_workflow`` is set (goods
    receipt create), a goods receipt workflow instance is started and
    advanced to the receive approval step.
    """
    engine, processor, sm, policy_engine, execution_engine, approval_engine = _get_intent_pipeline()

    try:
        intent = await engine.create_intent(
            intent_type=intent_type,
            description=description,
            source=IntentSource.USER,
            created_by=user_id,
            priority=IntentPriority.NORMAL,
            action_payload=payload,
            metadata={"request_source": "api"},
        )

        await sm.transition(intent, "submit")

        validation_result = await processor.process(intent)
        if not validation_result.is_valid:
            await sm.transition(intent, "reject", payload={"reason": "validation_failed"})
            return {
                "success": False,
                "error": "Intent validation failed",
                "intent_id": intent.intent_id,
                "issues": [
                    {"code": i.code, "message": i.message, "severity": i.severity.value}
                    for i in validation_result.issues
                ],
            }

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            tenant_id=intent.tenant_id,
            user_id=user_id,
            configuration=_grn_configuration(),
        )

        if decision.is_denied:
            await sm.transition(intent, "reject", payload={"reason": decision.explanation})
            denied_reasons = "; ".join(r.message for r in decision.rule_results if r.failed)
            return {
                "success": False,
                "error": denied_reasons or decision.explanation,
                "intent_id": intent.intent_id,
            }

        if force_approval:
            decision = PolicyDecision(
                decision=DecisionValue.REQUIRES_APPROVAL,
                rule_results=decision.rule_results,
                explanation="Goods receipt receive requires warehouse manager approval",
            )

        if decision.requires_approval:
            approval_request = await approval_engine.receive(
                intent,
                decision,
                correlation_id=intent.intent_id,
                tenant_id=intent.tenant_id,
                user_id=user_id,
            )
            if approval_request is not None:
                return {
                    "success": False,
                    "status": "requires_approval",
                    "approval_request_id": approval_request.id,
                    "intent_id": intent.intent_id,
                    "message": decision.explanation,
                }

        await sm.transition(intent, "approve")
        await sm.transition(intent, "execute")

        exec_result = await execution_engine.execute(
            intent,
            decision,
            configuration=_grn_configuration(),
        )

        if exec_result.success:
            await sm.transition(intent, "complete")
            data: dict[str, object] = dict(exec_result.output)
            if start_workflow and intent_type == INTENT_TYPE_GOODS_RECEIPT_CREATE:
                grn_id = str(exec_result.output.get("grn_id", ""))
                if grn_id:
                    instance = await _start_grn_workflow(grn_id, intent.intent_id, user_id)
                    if instance is not None:
                        data["workflow_instance_id"] = instance.id
                        data["workflow_status"] = instance.status.value
            return {"success": True, "data": data, "intent_id": intent.intent_id}

        await sm.transition(intent, "fail")
        return {
            "success": False,
            "error": "; ".join(exec_result.errors),
            "intent_id": intent.intent_id,
        }

    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        logger.exception("Goods receipt intent pipeline error: intent_type=%s", intent_type)
        return {"success": False, "error": str(exc)}


@router.get("/goods-receipts")
async def list_goods_receipts(status: str | None = None) -> dict:
    svc = get_service()
    try:
        if status is not None:
            status_enum = _parse_grn_status(status)
            if status_enum is None:
                return {
                    "success": False,
                    "error": f"Invalid status '{status}'. Must be one of: "
                    + ", ".join(s.value for s in GoodsReceiptStatus),
                }
            receipts = await svc.grn_repo.by_status(status_enum)
        else:
            receipts = await svc.grn_repo.list_all()
        return {
            "success": True,
            "data": [r.to_dict() for r in receipts],
        }
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.get("/goods-receipts/{grn_id}")
async def get_goods_receipt(grn_id: str) -> dict:
    svc = get_service()
    try:
        grn = await svc.grn_repo.get_by_id(grn_id)
        if grn is None:
            return {"success": False, "error": f"Goods receipt '{grn_id}' not found"}
        return {"success": True, "data": grn.to_dict()}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/goods-receipts")
async def create_goods_receipt(request: dict) -> dict:
    """Create a draft goods receipt — routed through the Intent pipeline.

    On success a goods receipt workflow instance is started and advanced
    to the receive approval step.
    """
    payload, error = _build_grn_create_payload(request)
    if error:
        return {"success": False, "error": error}

    user_id = request.get("user_id", "")
    return await _grn_pipeline_execute(
        intent_type=INTENT_TYPE_GOODS_RECEIPT_CREATE,
        description=f"Create goods receipt for purchase order {payload['po_id']}",
        user_id=user_id,
        payload=payload,
        start_workflow=True,
    )


@router.post("/goods-receipts/{grn_id}/receive")
async def receive_goods_receipt(grn_id: str, request: dict) -> dict:
    """Receive a draft goods receipt into stock — routed through the Intent pipeline.

    Receiving always routes through the warehouse manager approval chain
    (GRN_RECEIVE_APPROVAL_CHAIN), so the endpoint synthesizes a
    REQUIRES_APPROVAL decision regardless of the policy outcome.
    """
    svc = get_service()
    try:
        current = await svc.grn_repo.get_by_id(grn_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"Goods receipt '{grn_id}' not found"}

    payload = _build_grn_receive_payload(grn_id, current, request)
    user_id = request.get("user_id", "")
    return await _grn_pipeline_execute(
        intent_type=INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
        description=f"Receive goods receipt {grn_id} into stock",
        user_id=user_id,
        payload=payload,
        force_approval=True,
    )


@router.post("/goods-receipts/{grn_id}/complete")
async def complete_goods_receipt(grn_id: str, request: dict) -> dict:
    """Complete a received goods receipt — routed through the Intent pipeline.

    On success the tracking workflow is advanced through its remaining
    steps to completion.
    """
    svc = get_service()
    try:
        current = await svc.grn_repo.get_by_id(grn_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"Goods receipt '{grn_id}' not found"}

    payload = _build_grn_complete_payload(grn_id, current)
    user_id = request.get("user_id", "")
    result = await _grn_pipeline_execute(
        intent_type=INTENT_TYPE_GOODS_RECEIPT_COMPLETE,
        description=f"Complete goods receipt {grn_id}",
        user_id=user_id,
        payload=payload,
    )
    if result.get("success"):
        await _advance_grn_workflow(grn_id, to_complete=True)
    return result


@router.post("/goods-receipts/{grn_id}/cancel")
async def cancel_goods_receipt(grn_id: str, request: dict) -> dict:
    """Cancel a draft or received goods receipt — routed through the Intent pipeline."""
    svc = get_service()
    try:
        current = await svc.grn_repo.get_by_id(grn_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"Goods receipt '{grn_id}' not found"}

    payload = _build_grn_cancel_payload(grn_id, current, request)
    user_id = request.get("user_id", "")
    return await _grn_pipeline_execute(
        intent_type=INTENT_TYPE_GOODS_RECEIPT_CANCEL,
        description=f"Cancel goods receipt {grn_id}",
        user_id=user_id,
        payload=payload,
    )


@router.get("/goods-receipts/{grn_id}/workflow")
async def get_goods_receipt_workflow(grn_id: str) -> dict:
    """Get the workflow status tracking a goods receipt lifecycle."""
    instance = _find_grn_workflow(grn_id)
    if instance is None:
        return {
            "success": False,
            "error": f"No workflow instance for goods receipt '{grn_id}'",
        }
    return {
        "success": True,
        "data": {
            "workflow_instance_id": instance.id,
            "definition_id": instance.definition_id,
            "status": instance.status.value,
            "current_step": instance.current_step,
            "created_by": instance.created_by,
            "step_count": len(instance.step_results),
        },
    }


# =========================================================================
# Vendor invoices
# =========================================================================

_VENDOR_INVOICE_INTENT_TYPES = (
    INTENT_TYPE_VENDOR_INVOICE_CREATE,
    INTENT_TYPE_VENDOR_INVOICE_APPROVE,
    INTENT_TYPE_VENDOR_INVOICE_PAY,
    INTENT_TYPE_VENDOR_INVOICE_CANCEL,
)


def _parse_vendor_invoice_status(raw: str | None) -> VendorInvoiceStatus | None:
    """Parse a status string into a VendorInvoiceStatus."""
    if not raw:
        return None
    try:
        return VendorInvoiceStatus(raw)
    except ValueError:
        return None


def _vendor_invoice_configuration() -> dict[str, object]:
    """Policy configuration for vendor invoice intents.

    Exposes the reference repositories the data rules validate against.
    """
    svc = get_service()
    return {
        "po_repo": svc.po_repo,
        "supplier_repo": svc.supplier_repo,
        "grn_repo": svc.grn_repo,
        "invoice_repo": svc.invoice_repo,
    }


def _build_vendor_invoice_create_payload(
    request: dict,
) -> tuple[dict[str, str] | None, str]:
    """Build a string-keyed action_payload for a vendor invoice create intent.

    Line items are serialized to JSON so they fit in the string-keyed
    ``action_payload``. Returns ``(payload, error)``.
    """
    required = ("po_id", "supplier_id", "grn_id", "invoice_date", "items")
    missing = [f for f in required if not request.get(f)]
    if missing:
        return None, f"Missing required field(s): {', '.join(missing)}"
    items = request.get("items")
    if not isinstance(items, list) or not items:
        return None, "Missing required field: items must be a non-empty list"
    return {
        "po_id": str(request["po_id"]),
        "supplier_id": str(request["supplier_id"]),
        "grn_id": str(request["grn_id"]),
        "invoice_date": str(request["invoice_date"]),
        "due_date": str(request.get("due_date", "")),
        "currency": str(request.get("currency", "USD")),
        "discounts": str(request.get("discounts", 0)),
        "remarks": str(request.get("remarks", "")),
        "items": json.dumps(items),
    }, ""


def _build_vendor_invoice_approve_payload(
    invoice_id: str,
    current: VendorInvoice,
    request: dict,
) -> dict[str, str]:
    """Build a string-keyed action_payload for a vendor invoice approve intent."""
    return {
        "invoice_id": invoice_id,
        "invoice_number": current.invoice_number,
    }


def _build_vendor_invoice_pay_payload(
    invoice_id: str,
    current: VendorInvoice,
    request: dict,
) -> dict[str, str]:
    """Build a string-keyed action_payload for a vendor invoice pay intent."""
    return {
        "invoice_id": invoice_id,
        "invoice_number": current.invoice_number,
    }


def _build_vendor_invoice_cancel_payload(
    invoice_id: str,
    current: VendorInvoice,
    request: dict,
) -> dict[str, str]:
    """Build a string-keyed action_payload for a vendor invoice cancel intent."""
    return {
        "invoice_id": invoice_id,
        "invoice_number": current.invoice_number,
        "reason": str(request.get("reason", "")),
    }


def _find_vendor_invoice_workflow(invoice_id: str) -> WorkflowInstance | None:
    """Return the workflow instance tracking a vendor invoice, if any."""
    engine = _workflow_engine
    if engine is None:
        return None
    for instance in engine.list_instances():
        if instance.metadata.get("invoice_id") == invoice_id:
            return instance
    return None


async def _start_vendor_invoice_workflow(
    invoice_id: str,
    intent_id: str,
    user_id: str,
) -> WorkflowInstance | None:
    """Start a vendor invoice workflow and advance to the approve step."""
    engine = _workflow_engine
    if engine is None:
        return None
    instance = await engine.start(
        VENDOR_INVOICE_WORKFLOW_ID,
        intent_id=intent_id,
        created_by=user_id,
        metadata={"invoice_id": invoice_id},
    )
    return await engine.advance(instance.id)


async def _advance_vendor_invoice_workflow(
    invoice_id: str,
    *,
    to_complete: bool = False,
) -> WorkflowInstance | None:
    """Advance the workflow tracking a vendor invoice.

    Resumes a waiting instance first. When ``to_complete`` is set the
    workflow is advanced through its remaining steps until it reaches a
    terminal state (used after the final pay operation).
    """
    engine = _workflow_engine
    if engine is None:
        return None
    instance = _find_vendor_invoice_workflow(invoice_id)
    if instance is None or instance.is_terminal:
        return instance
    if instance.is_waiting:
        instance = await engine.resume(instance.id)
    instance = await engine.advance(instance.id)
    if to_complete and instance.is_active:
        instance = await engine.advance(instance.id)
    return instance


async def _vendor_invoice_pipeline_execute(
    intent_type: str,
    description: str,
    user_id: str,
    payload: dict[str, str],
    *,
    force_approval: bool = False,
    start_workflow: bool = False,
) -> dict:
    """Run a vendor invoice intent through the full intent pipeline.

    Mirrors the purchase order and goods receipt flows: create intent →
    submit → validate → policy → approval (when required) → execute →
    audit. When ``force_approval`` is set (vendor invoice pay), a
    REQUIRES_APPROVAL decision is synthesized so the intent always routes
    through the registered approval chain. When ``start_workflow`` is set
    (vendor invoice create), a vendor invoice workflow instance is started
    and advanced to the approve step.
    """
    engine, processor, sm, policy_engine, execution_engine, approval_engine = _get_intent_pipeline()

    try:
        intent = await engine.create_intent(
            intent_type=intent_type,
            description=description,
            source=IntentSource.USER,
            created_by=user_id,
            priority=IntentPriority.NORMAL,
            action_payload=payload,
            metadata={"request_source": "api"},
        )

        await sm.transition(intent, "submit")

        validation_result = await processor.process(intent)
        if not validation_result.is_valid:
            await sm.transition(intent, "reject", payload={"reason": "validation_failed"})
            return {
                "success": False,
                "error": "Intent validation failed",
                "intent_id": intent.intent_id,
                "issues": [
                    {"code": i.code, "message": i.message, "severity": i.severity.value}
                    for i in validation_result.issues
                ],
            }

        decision = await policy_engine.evaluate(
            intent,
            correlation_id=intent.intent_id,
            tenant_id=intent.tenant_id,
            user_id=user_id,
            configuration=_vendor_invoice_configuration(),
        )

        if decision.is_denied:
            await sm.transition(intent, "reject", payload={"reason": decision.explanation})
            denied_reasons = "; ".join(r.message for r in decision.rule_results if r.failed)
            return {
                "success": False,
                "error": denied_reasons or decision.explanation,
                "intent_id": intent.intent_id,
            }

        if force_approval:
            decision = PolicyDecision(
                decision=DecisionValue.REQUIRES_APPROVAL,
                rule_results=decision.rule_results,
                explanation="Vendor invoice payment requires finance manager approval",
            )

        if decision.requires_approval:
            approval_request = await approval_engine.receive(
                intent,
                decision,
                correlation_id=intent.intent_id,
                tenant_id=intent.tenant_id,
                user_id=user_id,
            )
            if approval_request is not None:
                return {
                    "success": False,
                    "status": "requires_approval",
                    "approval_request_id": approval_request.id,
                    "intent_id": intent.intent_id,
                    "message": decision.explanation,
                }

        await sm.transition(intent, "approve")
        await sm.transition(intent, "execute")

        exec_result = await execution_engine.execute(
            intent,
            decision,
            configuration=_vendor_invoice_configuration(),
        )

        if exec_result.success:
            await sm.transition(intent, "complete")
            data: dict[str, object] = dict(exec_result.output)
            if start_workflow and intent_type == INTENT_TYPE_VENDOR_INVOICE_CREATE:
                invoice_id = str(exec_result.output.get("invoice_id", ""))
                if invoice_id:
                    instance = await _start_vendor_invoice_workflow(
                        invoice_id, intent.intent_id, user_id
                    )
                    if instance is not None:
                        data["workflow_instance_id"] = instance.id
                        data["workflow_status"] = instance.status.value
            return {"success": True, "data": data, "intent_id": intent.intent_id}

        await sm.transition(intent, "fail")
        return {
            "success": False,
            "error": "; ".join(exec_result.errors),
            "intent_id": intent.intent_id,
        }

    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        logger.exception("Vendor invoice intent pipeline error: intent_type=%s", intent_type)
        return {"success": False, "error": str(exc)}


@router.get("/vendor-invoices")
async def list_vendor_invoices(status: str | None = None) -> dict:
    svc = get_service()
    try:
        if status is not None:
            status_enum = _parse_vendor_invoice_status(status)
            if status_enum is None:
                return {
                    "success": False,
                    "error": f"Invalid status '{status}'. Must be one of: "
                    + ", ".join(s.value for s in VendorInvoiceStatus),
                }
            invoices = await svc.invoice_repo.by_status(status_enum)
        else:
            invoices = await svc.invoice_repo.list_all()
        return {
            "success": True,
            "data": [i.to_dict() for i in invoices],
        }
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.get("/vendor-invoices/{invoice_id}")
async def get_vendor_invoice(invoice_id: str) -> dict:
    svc = get_service()
    try:
        invoice = await svc.invoice_repo.get_by_id(invoice_id)
        if invoice is None:
            return {"success": False, "error": f"Vendor invoice '{invoice_id}' not found"}
        return {"success": True, "data": invoice.to_dict()}
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/vendor-invoices")
async def create_vendor_invoice(request: dict) -> dict:
    """Create a draft vendor invoice — routed through the Intent pipeline.

    On success a vendor invoice workflow instance is started and advanced
    to the approve step.
    """
    payload, error = _build_vendor_invoice_create_payload(request)
    if error:
        return {"success": False, "error": error}

    user_id = request.get("user_id", "")
    return await _vendor_invoice_pipeline_execute(
        intent_type=INTENT_TYPE_VENDOR_INVOICE_CREATE,
        description=f"Create vendor invoice for purchase order {payload['po_id']}",
        user_id=user_id,
        payload=payload,
        start_workflow=True,
    )


@router.post("/vendor-invoices/{invoice_id}/approve")
async def approve_vendor_invoice(invoice_id: str, request: dict) -> dict:
    """Approve a draft vendor invoice — routed through the Intent pipeline.

    On success the tracking workflow is advanced to the pay approval step.
    """
    svc = get_service()
    try:
        current = await svc.invoice_repo.get_by_id(invoice_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"Vendor invoice '{invoice_id}' not found"}

    payload = _build_vendor_invoice_approve_payload(invoice_id, current, request)
    user_id = request.get("user_id", "")
    result = await _vendor_invoice_pipeline_execute(
        intent_type=INTENT_TYPE_VENDOR_INVOICE_APPROVE,
        description=f"Approve vendor invoice {invoice_id}",
        user_id=user_id,
        payload=payload,
    )
    if result.get("success"):
        await _advance_vendor_invoice_workflow(invoice_id)
    return result


@router.post("/vendor-invoices/{invoice_id}/pay")
async def pay_vendor_invoice(invoice_id: str, request: dict) -> dict:
    """Pay an approved vendor invoice — routed through the Intent pipeline.

    Paying always routes through the finance manager approval chain
    (VENDOR_INVOICE_PAY_APPROVAL_CHAIN), so the endpoint synthesizes a
    REQUIRES_APPROVAL decision regardless of the policy outcome.
    """
    svc = get_service()
    try:
        current = await svc.invoice_repo.get_by_id(invoice_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"Vendor invoice '{invoice_id}' not found"}

    payload = _build_vendor_invoice_pay_payload(invoice_id, current, request)
    user_id = request.get("user_id", "")
    return await _vendor_invoice_pipeline_execute(
        intent_type=INTENT_TYPE_VENDOR_INVOICE_PAY,
        description=f"Pay vendor invoice {invoice_id}",
        user_id=user_id,
        payload=payload,
        force_approval=True,
    )


@router.post("/vendor-invoices/{invoice_id}/cancel")
async def cancel_vendor_invoice(invoice_id: str, request: dict) -> dict:
    """Cancel a draft or approved vendor invoice — routed through the Intent pipeline."""
    svc = get_service()
    try:
        current = await svc.invoice_repo.get_by_id(invoice_id)
    except ProcurementError as exc:
        return {"success": False, "error": str(exc)}
    if current is None:
        return {"success": False, "error": f"Vendor invoice '{invoice_id}' not found"}

    payload = _build_vendor_invoice_cancel_payload(invoice_id, current, request)
    user_id = request.get("user_id", "")
    return await _vendor_invoice_pipeline_execute(
        intent_type=INTENT_TYPE_VENDOR_INVOICE_CANCEL,
        description=f"Cancel vendor invoice {invoice_id}",
        user_id=user_id,
        payload=payload,
    )


@router.get("/vendor-invoices/{invoice_id}/workflow")
async def get_vendor_invoice_workflow(invoice_id: str) -> dict:
    """Get the workflow status tracking a vendor invoice lifecycle."""
    instance = _find_vendor_invoice_workflow(invoice_id)
    if instance is None:
        return {
            "success": False,
            "error": f"No workflow instance for vendor invoice '{invoice_id}'",
        }
    return {
        "success": True,
        "data": {
            "workflow_instance_id": instance.id,
            "definition_id": instance.definition_id,
            "status": instance.status.value,
            "current_step": instance.current_step,
            "created_by": instance.created_by,
            "step_count": len(instance.step_results),
        },
    }


# =========================================================================
# Approval
# =========================================================================

@router.get("/approval/{request_id}")
async def get_approval_status(request_id: str) -> dict:
    """Get the status of an approval request."""
    _, _, _, _, _, approval_engine = _get_intent_pipeline()

    request = approval_engine.get_request(request_id)
    if request is None:
        return {"success": False, "error": f"Approval request '{request_id}' not found"}

    return {
        "success": True,
        "data": {
            "id": request.id,
            "intent_id": request.intent_id,
            "status": request.status.value,
            "current_level": request.current_level,
            "created_by": request.created_by,
            "created_at": request.created_at.isoformat(),
            "updated_at": request.updated_at.isoformat(),
            "decision_count": request.decision_count,
            "required_levels": request.approval_chain.required_level_count,
        },
    }


@router.post("/approval/{request_id}/decide")
async def submit_approval_decision(request_id: str, request: dict) -> dict:
    """Submit an approval decision and, if approved, resume execution."""
    engine, processor, sm, policy_engine, execution_engine, approval_engine = _get_intent_pipeline()

    try:
        decision_raw = request["decision"]
        approver_id = request.get("approver_id", "")
        comment = request.get("comment", "")
    except KeyError:
        return {"success": False, "error": "Missing required field: decision"}

    try:
        decision_value = ApprovalDecisionValue(decision_raw)
    except ValueError:
        return {
            "success": False,
            "error": f"Invalid decision value '{decision_raw}'. Must be: approve, reject, delegate, request_changes",
        }

    try:
        approval_decision = ApprovalDecision(
            approver_id=approver_id,
            decision=decision_value,
            comment=comment,
        )

        updated_request = await approval_engine.submit_decision(
            request_id,
            approval_decision,
        )

        result: dict = {
            "success": True,
            "data": {
                "approval_request_id": updated_request.id,
                "intent_id": updated_request.intent_id,
                "status": updated_request.status.value,
                "decision": decision_raw,
                "approver_id": approver_id,
            },
        }

        # If the approval is now fully approved, resume execution
        if updated_request.is_approved:
            intent_id = updated_request.intent_id
            intent_obj = await engine.repository.get_by_id(intent_id)

            if intent_obj is None:
                return {
                    "success": False,
                    "error": f"Intent '{intent_id}' not found — cannot resume execution",
                }

            svc = get_service()
            if intent_obj.intent_type in _PO_INTENT_TYPES:
                configuration = _po_configuration()
            elif intent_obj.intent_type in _GRN_INTENT_TYPES:
                configuration = _grn_configuration()
            elif intent_obj.intent_type in _VENDOR_INVOICE_INTENT_TYPES:
                configuration = _vendor_invoice_configuration()
            else:
                configuration = {"supplier_repo": svc.supplier_repo}
            policy_decision = await policy_engine.evaluate(
                intent_obj,
                correlation_id=intent_id,
                tenant_id=intent_obj.tenant_id,
                user_id=updated_request.created_by,
                configuration=configuration,
            )

            await sm.transition(intent_obj, "approve")
            await sm.transition(intent_obj, "execute")

            exec_result = await execution_engine.execute(
                intent_obj,
                policy_decision,
                configuration=configuration,
            )

            if exec_result.success:
                await sm.transition(intent_obj, "complete")
                result["data"]["execution"] = {
                    "success": True,
                    "supplier_id": exec_result.output.get("supplier_id", ""),
                    "company_name": exec_result.output.get("company_name", ""),
                    "status": exec_result.output.get("status", ""),
                    "output": exec_result.output,
                }
                if intent_obj.intent_type == INTENT_TYPE_PURCHASE_ORDER_ISSUE:
                    po_id = str(exec_result.output.get("po_id", ""))
                    if po_id:
                        await _advance_po_workflow(po_id)
                if intent_obj.intent_type == INTENT_TYPE_GOODS_RECEIPT_RECEIVE:
                    grn_id = str(exec_result.output.get("grn_id", ""))
                    if grn_id:
                        await _advance_grn_workflow(grn_id)
                if intent_obj.intent_type == INTENT_TYPE_VENDOR_INVOICE_PAY:
                    invoice_id = str(exec_result.output.get("invoice_id", ""))
                    if invoice_id:
                        await _advance_vendor_invoice_workflow(invoice_id, to_complete=True)
            else:
                await sm.transition(intent_obj, "fail")
                result["data"]["execution"] = {
                    "success": False,
                    "error": "; ".join(exec_result.errors),
                }

        return result

    except Exception as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Security: Permissions
# =========================================================================

PROCUREMENT_PERMISSIONS = [
    {"resource": "procurement", "action": "view"},
    {"resource": "procurement", "action": "create"},
    {"resource": "procurement", "action": "edit"},
    {"resource": "procurement", "action": "delete"},
    {"resource": "procurement.supplier", "action": "approve"},
    {"resource": "procurement.purchase_order", "action": "approve"},
    {"resource": "procurement.goods_receipt", "action": "approve"},
    {"resource": "procurement.vendor_invoice", "action": "approve"},
]


@router.get("/permissions")
async def list_procurement_permissions() -> dict:
    return {"success": True, "data": PROCUREMENT_PERMISSIONS}
