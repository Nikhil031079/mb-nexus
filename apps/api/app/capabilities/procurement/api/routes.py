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
from app.capabilities.procurement.application.intent_handler import SupplierCreateHandler
from app.capabilities.procurement.application.requisition_handler import (
    PurchaseRequisitionCancelHandler,
    PurchaseRequisitionCreateHandler,
    PurchaseRequisitionSubmitHandler,
    PurchaseRequisitionUpdateHandler,
)
from app.capabilities.procurement.domain.entities import (
    PurchaseRequisitionStatus,
    Supplier,
    SupplierCategory,
    SupplierStatus,
)
from app.capabilities.procurement.domain.exceptions import ProcurementError
from app.capabilities.procurement.events.domain_events import (
    ProcurementRequisitionCancelRequested,
    ProcurementRequisitionCreateRequested,
    ProcurementRequisitionSubmitRequested,
    ProcurementSupplierCreateRequested,
)
from app.capabilities.procurement.policy.department_exists_rule import DepartmentExistsRule
from app.capabilities.procurement.policy.positive_quantity_rule import PositiveQuantityRule
from app.capabilities.procurement.policy.product_exists_rule import ProductExistsRule
from app.capabilities.procurement.policy.required_date_rule import RequiredDateRule
from app.capabilities.procurement.policy.requisition_approval_required_rule import (
    RequisitionApprovalRequiredRule,
)
from app.capabilities.procurement.policy.supplier_approval_required_rule import (
    SupplierApprovalRequiredRule,
)
from app.capabilities.procurement.policy.supplier_company_name_rule import (
    SupplierCompanyNameRule,
)
from app.capabilities.procurement.policy.warehouse_exists_rule import WarehouseExistsRule
from app.capabilities.procurement.services.procurement_service import ProcurementService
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
from app.core.intent.enums import IntentPriority, IntentSource
from app.core.intent.processor import IntentProcessor
from app.core.intent.repository import IntentRepository
from app.core.intent.state_machine import IntentStateMachine
from app.core.policy.engine import PolicyEngine
from app.core.policy.registry import PolicyRegistry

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
_intent_handler: SupplierCreateHandler | None = None
_execution_registry: ExecutionRegistry | None = None
_execution_engine: ExecutionEngine | None = None
_approval_registry: ApprovalRegistry | None = None
_approval_repository: ApprovalRepository | None = None
_approval_engine: ApprovalEngine | None = None

_product_repo: ProductRepository | None = None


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
    global _intent_state_machine, _policy_registry, _policy_engine, _intent_handler
    global _execution_registry, _execution_engine
    global _approval_registry, _approval_repository, _approval_engine

    if _intent_engine is not None:
        return _intent_engine, _intent_processor, _intent_state_machine, _policy_engine, _execution_engine, _approval_engine

    _event_bus = EventBus()
    _intent_repo = IntentRepository()

    event_registry = EventRegistry()
    event_serializer = EventSerializer(registry=event_registry)
    domain_publisher = DomainEventPublisher(event_bus=_event_bus, serializer=event_serializer)

    audit = AuditService()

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
    _policy_registry.register(SupplierCompanyNameRule())
    _policy_registry.register(SupplierApprovalRequiredRule())
    _policy_registry.register(DepartmentExistsRule())
    _policy_registry.register(WarehouseExistsRule())
    _policy_registry.register(ProductExistsRule())
    _policy_registry.register(PositiveQuantityRule())
    _policy_registry.register(RequiredDateRule())
    _policy_registry.register(RequisitionApprovalRequiredRule())
    _policy_engine = PolicyEngine(
        registry=_policy_registry,
        event_bus=_event_bus,
        publisher=domain_publisher,
    )

    svc = get_service()
    _intent_handler = SupplierCreateHandler(
        supplier_service=svc.suppliers,
        publisher=domain_publisher,
        audit_service=audit,
    )

    _execution_registry = ExecutionRegistry()
    _execution_registry.register(_intent_handler)
    _execution_registry.register(
        PurchaseRequisitionCreateHandler(
            requisition_service=svc.requisitions,
            publisher=domain_publisher,
            audit_service=audit,
        )
    )
    _execution_registry.register(
        PurchaseRequisitionUpdateHandler(
            requisition_service=svc.requisitions,
            publisher=domain_publisher,
            audit_service=audit,
        )
    )
    _execution_registry.register(
        PurchaseRequisitionSubmitHandler(
            requisition_service=svc.requisitions,
            publisher=domain_publisher,
            audit_service=audit,
        )
    )
    _execution_registry.register(
        PurchaseRequisitionCancelHandler(
            requisition_service=svc.requisitions,
            publisher=domain_publisher,
            audit_service=audit,
        )
    )
    _execution_engine = ExecutionEngine(
        registry=_execution_registry,
        publisher=domain_publisher,
        audit_service=audit,
    )

    _approval_registry = ApprovalRegistry()
    _approval_registry.register(
        ApprovalChain(
            intent_type="procurement.supplier.create",
            levels=(
                ApprovalLevel(level=0, role="procurement_manager", approval_required=True),
            ),
            description="Single procurement manager approval for supplier creation",
        )
    )
    _approval_registry.register(
        ApprovalChain(
            intent_type="procurement.requisition.submit",
            levels=(
                ApprovalLevel(level=0, role="employee", approval_required=True),
                ApprovalLevel(level=1, role="department_manager", approval_required=True),
                ApprovalLevel(level=2, role="purchase_manager", approval_required=True),
            ),
            description="Employee → Department Manager → Purchase Manager approval for requisition submission",
        )
    )
    _approval_repository = ApprovalRepository()
    _approval_engine = ApprovalEngine(
        registry=_approval_registry,
        repository=_approval_repository,
        publisher=domain_publisher,
        audit_service=audit,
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
            policy_decision = await policy_engine.evaluate(
                intent_obj,
                correlation_id=intent_id,
                tenant_id=intent_obj.tenant_id,
                user_id=updated_request.created_by,
                configuration={"supplier_repo": svc.supplier_repo},
            )

            await sm.transition(intent_obj, "approve")
            await sm.transition(intent_obj, "execute")

            exec_result = await execution_engine.execute(
                intent_obj,
                policy_decision,
                configuration={"supplier_repo": svc.supplier_repo},
            )

            if exec_result.success:
                await sm.transition(intent_obj, "complete")
                result["data"]["execution"] = {
                    "success": True,
                    "supplier_id": exec_result.output.get("supplier_id", ""),
                    "company_name": exec_result.output.get("company_name", ""),
                    "status": exec_result.output.get("status", ""),
                }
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
]


@router.get("/permissions")
async def list_procurement_permissions() -> dict:
    return {"success": True, "data": PROCUREMENT_PERMISSIONS}
