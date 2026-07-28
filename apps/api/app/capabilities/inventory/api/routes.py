"""API v1 Inventory endpoints.

RESTful endpoints for products, categories, suppliers, and stock.

Stock adjustment is routed through the Intent pipeline:
  Intent → Validation → Policy → Execution → Audit → Events
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from app.capabilities.inventory.application.intent_handler import InventoryIntentHandler
from app.capabilities.inventory.domain.entities import AdjustmentReason
from app.capabilities.inventory.domain.exceptions import InventoryError
from app.capabilities.inventory.events.domain_events import InventoryStockAdjustmentRequested
from app.capabilities.inventory.policy.product_exists_rule import ProductExistsRule
from app.capabilities.inventory.services.inventory_service import InventoryService
from app.core.approval.chain import ApprovalChain, ApprovalLevel
from app.core.approval.engine import ApprovalEngine
from app.core.approval.models import ApprovalRequest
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
from app.core.intent.processor import IntentProcessor
from app.core.intent.repository import IntentRepository
from app.core.intent.state_machine import IntentStateMachine
from app.core.policy.engine import PolicyEngine
from app.core.policy.registry import PolicyRegistry

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])

_service: InventoryService | None = None

# Intent pipeline — shared across endpoints, lazily initialized.
_event_bus: EventBus | None = None
_intent_repo: IntentRepository | None = None
_intent_engine: IntentEngine | None = None
_intent_processor: IntentProcessor | None = None
_intent_state_machine: IntentStateMachine | None = None
_policy_registry: PolicyRegistry | None = None
_policy_engine: PolicyEngine | None = None
_intent_handler: InventoryIntentHandler | None = None
_execution_registry: ExecutionRegistry | None = None
_execution_engine: ExecutionEngine | None = None
_approval_registry: ApprovalRegistry | None = None
_approval_repository: ApprovalRepository | None = None
_approval_engine: ApprovalEngine | None = None


def get_service() -> InventoryService:
    global _service
    if _service is None:
        _service = InventoryService()
    return _service


def set_service(svc: InventoryService) -> None:
    global _service
    _service = svc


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
    _policy_registry.register(ProductExistsRule())
    _policy_engine = PolicyEngine(
        registry=_policy_registry,
        event_bus=_event_bus,
        publisher=domain_publisher,
    )

    svc = get_service()
    _intent_handler = InventoryIntentHandler(
        stock_service=svc.stock,
        publisher=domain_publisher,
        audit_service=audit,
    )

    _execution_registry = ExecutionRegistry()
    _execution_registry.register(_intent_handler)
    _execution_engine = ExecutionEngine(
        registry=_execution_registry,
        publisher=domain_publisher,
        audit_service=audit,
    )

    _approval_registry = ApprovalRegistry()
    _approval_registry.register(
        ApprovalChain(
            intent_type="inventory.stock_adjustment",
            levels=(
                ApprovalLevel(level=0, role="inventory_manager", approval_required=True),
            ),
            description="Single inventory manager approval for stock adjustments",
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


# =========================================================================
# Dashboard
# =========================================================================

@router.get("/dashboard")
async def get_dashboard() -> dict:
    svc = get_service()
    try:
        data = await svc.get_dashboard()
        return {"success": True, "data": data}
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Categories
# =========================================================================

@router.get("/categories")
async def list_categories() -> dict:
    svc = get_service()
    try:
        cats = await svc.categories.list_all()
        return {
            "success": True,
            "data": [
                {
                    "id": c.id,
                    "name": c.name,
                    "parent_id": c.parent_id,
                    "description": c.description,
                    "display_order": c.display_order,
                    "is_active": c.is_active,
                }
                for c in cats
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/categories")
async def create_category(request: dict) -> dict:
    svc = get_service()
    try:
        cat = await svc.categories.create(
            name=request["name"],
            parent_id=request.get("parent_id"),
            description=request.get("description", ""),
            display_order=request.get("display_order", 0),
        )
        return {
            "success": True,
            "data": {
                "id": cat.id,
                "name": cat.name,
                "parent_id": cat.parent_id,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except KeyError as exc:
        return {"success": False, "error": f"Missing required field: {exc}"}


@router.get("/categories/{category_id}")
async def get_category(category_id: str) -> dict:
    svc = get_service()
    try:
        cat = await svc.categories.get(category_id)
        return {
            "success": True,
            "data": {
                "id": cat.id,
                "name": cat.name,
                "parent_id": cat.parent_id,
                "description": cat.description,
                "display_order": cat.display_order,
                "is_active": cat.is_active,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.put("/categories/{category_id}")
async def update_category(category_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        cat = await svc.categories.update(
            category_id,
            name=request.get("name"),
            description=request.get("description"),
            display_order=request.get("display_order"),
        )
        return {
            "success": True,
            "data": {"id": cat.id, "name": cat.name},
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.delete("/categories/{category_id}")
async def delete_category(category_id: str) -> dict:
    svc = get_service()
    try:
        deleted = await svc.categories.delete(category_id)
        return {"success": deleted}
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Products
# =========================================================================

@router.get("/products")
async def list_products() -> dict:
    svc = get_service()
    try:
        prods = await svc.products.list_all()
        return {
            "success": True,
            "data": [
                {
                    "id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "barcode": p.barcode,
                    "cost_price": p.cost_price,
                    "selling_price": p.selling_price,
                    "status": p.status.value,
                    "category_id": p.category_id,
                    "supplier_id": p.supplier_id,
                }
                for p in prods
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/products")
async def create_product(request: dict) -> dict:
    svc = get_service()
    try:
        product = await svc.products.create(
            sku=request["sku"],
            name=request["name"],
            category_id=request.get("category_id", ""),
            brand_id=request.get("brand_id", ""),
            supplier_id=request.get("supplier_id", ""),
            unit_id=request.get("unit_id", ""),
            description=request.get("description", ""),
            barcode=request.get("barcode", ""),
            cost_price=request.get("cost_price", 0.0),
            selling_price=request.get("selling_price", 0.0),
            image_url=request.get("image_url", ""),
            tags=request.get("tags"),
            metadata=request.get("metadata"),
            initial_stock=request.get("initial_stock", 0.0),
        )
        return {
            "success": True,
            "data": {
                "id": product.id,
                "sku": product.sku,
                "name": product.name,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except KeyError as exc:
        return {"success": False, "error": f"Missing required field: {exc}"}


@router.get("/products/{product_id}")
async def get_product(product_id: str) -> dict:
    svc = get_service()
    try:
        p = await svc.products.get(product_id)
        stock = await svc.stock.get_item(product_id)
        return {
            "success": True,
            "data": {
                "id": p.id,
                "sku": p.sku,
                "name": p.name,
                "barcode": p.barcode,
                "description": p.description,
                "cost_price": p.cost_price,
                "selling_price": p.selling_price,
                "status": p.status.value,
                "category_id": p.category_id,
                "supplier_id": p.supplier_id,
                "image_url": p.image_url,
                "tags": p.tags,
                "stock": {
                    "current": stock.current_quantity if stock else 0,
                    "reserved": stock.reserved_quantity if stock else 0,
                    "available": stock.available_quantity if stock else 0,
                } if stock else None,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.put("/products/{product_id}")
async def update_product(product_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        product = await svc.products.update(
            product_id,
            name=request.get("name"),
            description=request.get("description"),
            category_id=request.get("category_id"),
            brand_id=request.get("brand_id"),
            supplier_id=request.get("supplier_id"),
            cost_price=request.get("cost_price"),
            selling_price=request.get("selling_price"),
            barcode=request.get("barcode"),
            image_url=request.get("image_url"),
            tags=request.get("tags"),
        )
        return {
            "success": True,
            "data": {"id": product.id, "sku": product.sku, "name": product.name},
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.delete("/products/{product_id}")
async def delete_product(product_id: str) -> dict:
    svc = get_service()
    try:
        deleted = await svc.products.delete(product_id)
        return {"success": deleted}
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Suppliers
# =========================================================================

@router.get("/suppliers")
async def list_suppliers() -> dict:
    svc = get_service()
    try:
        sups = await svc.suppliers.list_all()
        return {
            "success": True,
            "data": [
                {
                    "id": s.id,
                    "company_name": s.company_name,
                    "contact_name": s.contact_name,
                    "email": s.email,
                    "phone": s.phone,
                    "status": s.status.value,
                }
                for s in sups
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/suppliers")
async def create_supplier(request: dict) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.create(
            company_name=request["company_name"],
            contact_name=request.get("contact_name", ""),
            phone=request.get("phone", ""),
            email=request.get("email", ""),
            gst_number=request.get("gst_number", ""),
            address=request.get("address", ""),
        )
        return {
            "success": True,
            "data": {"id": supplier.id, "company_name": supplier.company_name},
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except KeyError as exc:
        return {"success": False, "error": f"Missing required field: {exc}"}


@router.get("/suppliers/{supplier_id}")
async def get_supplier(supplier_id: str) -> dict:
    svc = get_service()
    try:
        s = await svc.suppliers.get(supplier_id)
        return {
            "success": True,
            "data": {
                "id": s.id,
                "company_name": s.company_name,
                "contact_name": s.contact_name,
                "phone": s.phone,
                "email": s.email,
                "gst_number": s.gst_number,
                "address": s.address,
                "status": s.status.value,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.put("/suppliers/{supplier_id}")
async def update_supplier(supplier_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        supplier = await svc.suppliers.update(
            supplier_id,
            company_name=request.get("company_name"),
            contact_name=request.get("contact_name"),
            phone=request.get("phone"),
            email=request.get("email"),
            gst_number=request.get("gst_number"),
            address=request.get("address"),
        )
        return {
            "success": True,
            "data": {"id": supplier.id, "company_name": supplier.company_name},
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.delete("/suppliers/{supplier_id}")
async def delete_supplier(supplier_id: str) -> dict:
    svc = get_service()
    try:
        deleted = await svc.suppliers.delete(supplier_id)
        return {"success": deleted}
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Stock
# =========================================================================

@router.get("/stock/low")
async def get_low_stock() -> dict:
    svc = get_service()
    try:
        items = await svc.stock.get_low_stock()
        return {
            "success": True,
            "data": [
                {
                    "id": i.id,
                    "product_id": i.product_id,
                    "current_quantity": i.current_quantity,
                    "low_stock_level": i.low_stock_level,
                }
                for i in items
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.get("/stock/{product_id}")
async def get_stock(product_id: str) -> dict:
    svc = get_service()
    try:
        item = await svc.stock.get_item(product_id)
        if item is None:
            return {"success": False, "error": "No stock record for this product"}
        return {
            "success": True,
            "data": {
                "id": item.id,
                "product_id": item.product_id,
                "current_quantity": item.current_quantity,
                "reserved_quantity": item.reserved_quantity,
                "available_quantity": item.available_quantity,
                "low_stock_level": item.low_stock_level,
                "reorder_level": item.reorder_level,
                "is_low_stock": item.is_low_stock,
                "needs_reorder": item.needs_reorder,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}


@router.post("/stock/{product_id}/add")
async def add_stock(product_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        item, movement = await svc.stock.add_stock(
            product_id=product_id,
            quantity=request["quantity"],
            reference=request.get("reference", ""),
            notes=request.get("notes", ""),
            user_id=request.get("user_id", ""),
        )
        return {
            "success": True,
            "data": {
                "product_id": product_id,
                "quantity_added": request["quantity"],
                "new_quantity": item.current_quantity,
                "available": item.available_quantity,
                "movement_id": movement.id,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except (KeyError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


@router.post("/stock/{product_id}/remove")
async def remove_stock(product_id: str, request: dict) -> dict:
    svc = get_service()
    try:
        item, movement = await svc.stock.remove_stock(
            product_id=product_id,
            quantity=request["quantity"],
            reference=request.get("reference", ""),
            notes=request.get("notes", ""),
            user_id=request.get("user_id", ""),
        )
        return {
            "success": True,
            "data": {
                "product_id": product_id,
                "quantity_removed": request["quantity"],
                "new_quantity": item.current_quantity,
                "available": item.available_quantity,
                "movement_id": movement.id,
            },
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except (KeyError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


@router.post("/stock/{product_id}/adjust")
async def adjust_stock(product_id: str, request: dict) -> dict:
    """Adjust stock — routed through the Intent pipeline.

    Flow: Create Intent → Validate → Policy Evaluate → Execute → Audit
    """
    engine, processor, sm, policy_engine, execution_engine, approval_engine = _get_intent_pipeline()

    try:
        new_quantity = request["new_quantity"]
    except KeyError:
        return {"success": False, "error": "Missing required field: new_quantity"}

    reason_raw = request.get("reason", "correction")
    user_id = request.get("user_id", "")
    notes = request.get("notes", "")

    try:
        # 1. Create Intent (DRAFT)
        intent = await engine.create_intent(
            intent_type="inventory.stock_adjustment",
            description=f"Adjust stock for product {product_id} to {new_quantity}",
            source=IntentSource.USER,
            created_by=user_id,
            priority=IntentPriority.NORMAL,
            action_payload={
                "product_id": product_id,
                "quantity": str(new_quantity),
                "adjustment_type": "stock_adjust",
                "reason": reason_raw,
                "notes": notes,
            },
            metadata={"request_source": "api"},
        )

        # Publish adjustment-requested event
        engine.publisher.publish(
            InventoryStockAdjustmentRequested(
                intent_id=intent.intent_id,
                product_id=product_id,
                quantity=float(new_quantity),
                adjustment_type="stock_adjust",
                reason=reason_raw,
                aggregate_type="inventory",
                aggregate_id=product_id,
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
            configuration={"product_repo": svc.products._product_repo},
        )

        if decision.is_denied:
            await sm.transition(intent, "reject", payload={"reason": decision.explanation})
            return {
                "success": False,
                "error": decision.explanation,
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
            configuration={"product_repo": svc.products._product_repo},
        )

        if exec_result.success:
            # 8a. Transition EXECUTING → COMPLETED
            await sm.transition(intent, "complete")
            return {
                "success": True,
                "data": {
                    "product_id": product_id,
                    "previous_quantity": exec_result.output.get("previous_quantity", 0),
                    "new_quantity": exec_result.output.get("new_quantity", 0),
                    "adjustment": exec_result.output.get("new_quantity", 0) - exec_result.output.get("previous_quantity", 0),
                    "reason": reason_raw,
                    "adjustment_id": exec_result.output.get("adjustment_id", ""),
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

    except InventoryError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        logger.exception("Stock adjustment pipeline error: product=%s", product_id)
        return {"success": False, "error": str(exc)}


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
            intent_repo = engine.repository
            intent_obj = intent_repo.get(intent_id)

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
                configuration={"product_repo": svc.products._product_repo},
            )

            await sm.transition(intent_obj, "approve")
            await sm.transition(intent_obj, "execute")

            exec_result = await execution_engine.execute(
                intent_obj,
                policy_decision,
                configuration={"product_repo": svc.products._product_repo},
            )

            if exec_result.success:
                await sm.transition(intent_obj, "complete")
                result["data"]["execution"] = {
                    "success": True,
                    "previous_quantity": exec_result.output.get("previous_quantity", 0),
                    "new_quantity": exec_result.output.get("new_quantity", 0),
                    "adjustment_id": exec_result.output.get("adjustment_id", ""),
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


@router.get("/stock/{product_id}/movements")
async def get_stock_movements(product_id: str) -> dict:
    svc = get_service()
    try:
        movements = await svc.stock.get_movements(product_id)
        return {
            "success": True,
            "data": [
                {
                    "id": m.id,
                    "product_id": m.product_id,
                    "type": m.movement_type.value,
                    "quantity": m.quantity,
                    "reference": m.reference,
                    "notes": m.notes,
                    "created_at": m.created_at.isoformat(),
                }
                for m in movements
            ],
        }
    except InventoryError as exc:
        return {"success": False, "error": str(exc)}



# =========================================================================
# Security: Permissions
# =========================================================================

INVENTORY_PERMISSIONS = [
    {"resource": "inventory", "action": "view"},
    {"resource": "inventory", "action": "create"},
    {"resource": "inventory", "action": "edit"},
    {"resource": "inventory", "action": "delete"},
]


@router.get("/permissions")
async def list_inventory_permissions() -> dict:
    return {"success": True, "data": INVENTORY_PERMISSIONS}
