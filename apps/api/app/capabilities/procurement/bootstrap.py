"""Procurement capability bootstrap.

Centralizes all Procurement registration — policy rules, execution
handlers, workflows, approval chains, and domain events — into one
capability bootstrap, replacing the scattered registration calls made
across the API layer.

Reuses the existing per-area registration helpers (``policy/registration``,
``application/registration``, ``workflow/registration``,
``events/handlers``) and the Core Platform registries. Contains no
business logic and no API behaviour.
"""

from __future__ import annotations

from app.capabilities.procurement.application.intent_handler import SupplierCreateHandler
from app.capabilities.procurement.application.registration import (
    get_grn_handlers,
    get_po_handlers,
    get_rfq_handlers,
    get_vendor_invoice_handlers,
    register_grn_handlers,
    register_po_handlers,
    register_rfq_handlers,
    register_vendor_invoice_handlers,
)
from app.capabilities.procurement.application.requisition_handler import (
    PurchaseRequisitionCancelHandler,
    PurchaseRequisitionCreateHandler,
    PurchaseRequisitionSubmitHandler,
    PurchaseRequisitionUpdateHandler,
)
from app.capabilities.procurement.events import (
    domain_events,
    goods_receipt_events,
    purchase_order_events,
    rfq_events,
    vendor_invoice_events,
)
from app.capabilities.procurement.events.handlers import (
    register_procurement_handlers,
    register_purchase_requisition_handlers,
)
from app.capabilities.procurement.policy.department_exists_rule import DepartmentExistsRule
from app.capabilities.procurement.policy.positive_quantity_rule import PositiveQuantityRule
from app.capabilities.procurement.policy.product_exists_rule import ProductExistsRule
from app.capabilities.procurement.policy.registration import (
    get_grn_rules,
    get_po_rules,
    get_rfq_rules,
    get_vendor_invoice_rules,
    register_grn_rules,
    register_po_rules,
    register_rfq_rules,
    register_vendor_invoice_rules,
)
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
from app.capabilities.procurement.workflow.registration import (
    get_grn_approval_chains,
    get_grn_workflow,
    get_po_approval_chains,
    get_po_workflow,
    get_rfq_approval_chains,
    get_rfq_workflow,
    get_vendor_invoice_approval_chains,
    get_vendor_invoice_workflow,
    register_grn_approval,
    register_grn_workflow,
    register_po_approval,
    register_po_workflow,
    register_rfq_approval,
    register_rfq_workflow,
    register_vendor_invoice_approval,
    register_vendor_invoice_workflow,
)
from app.core.approval.chain import ApprovalChain, ApprovalLevel
from app.core.approval.registry import ApprovalRegistry
from app.core.audit.service import AuditService
from app.core.events.bus import EventBus
from app.core.events.domain import DomainEvent
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.execution.handler import ExecutionHandler
from app.core.execution.registry import ExecutionRegistry
from app.core.metrics.service import MetricsService
from app.core.policy.registry import PolicyRegistry
from app.core.policy.rules import PolicyRule
from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.registry import WorkflowRegistry

__all__ = [
    "REQUISITION_APPROVAL_CHAIN",
    "SUPPLIER_APPROVAL_CHAIN",
    "get_approval_chains",
    "get_domain_event_classes",
    "get_execution_handlers",
    "get_policy_rules",
    "get_workflows",
    "register_approval_chains",
    "register_domain_events",
    "register_event_subscribers",
    "register_execution_handlers",
    "register_policy_rules",
    "register_procurement_capability",
    "register_workflows",
]

# ---------------------------------------------------------------------------
# Policy rules
# ---------------------------------------------------------------------------

_POLICY_RULE_CLASSES: tuple[type[PolicyRule], ...] = (
    SupplierCompanyNameRule,
    SupplierApprovalRequiredRule,
    DepartmentExistsRule,
    WarehouseExistsRule,
    ProductExistsRule,
    PositiveQuantityRule,
    RequiredDateRule,
    RequisitionApprovalRequiredRule,
)


def get_policy_rules() -> list[PolicyRule]:
    """Return every Procurement policy rule in deterministic order."""
    rules: list[PolicyRule] = [rule_class() for rule_class in _POLICY_RULE_CLASSES]
    rules.extend(get_rfq_rules())
    rules.extend(get_po_rules())
    rules.extend(get_grn_rules())
    rules.extend(get_vendor_invoice_rules())
    return sorted(rules, key=lambda rule: rule.priority)


def register_policy_rules(registry: PolicyRegistry) -> list[str]:
    """Register all Procurement policy rules into the given registry."""
    names: list[str] = []
    for rule_class in _POLICY_RULE_CLASSES:
        rule = rule_class()
        registry.register(rule)
        names.append(rule.name)
    names.extend(register_rfq_rules(registry))
    names.extend(register_po_rules(registry))
    names.extend(register_grn_rules(registry))
    names.extend(register_vendor_invoice_rules(registry))
    return names


# ---------------------------------------------------------------------------
# Execution handlers
# ---------------------------------------------------------------------------


def _get_base_execution_handlers(
    service: ProcurementService,
    *,
    publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> list[ExecutionHandler]:
    """Return the Procurement handlers that predate the RFQ capability."""
    return [
        SupplierCreateHandler(
            supplier_service=service.suppliers,
            publisher=publisher,
            audit_service=audit_service,
        ),
        PurchaseRequisitionCreateHandler(
            requisition_service=service.requisitions,
            publisher=publisher,
            audit_service=audit_service,
        ),
        PurchaseRequisitionUpdateHandler(
            requisition_service=service.requisitions,
            publisher=publisher,
            audit_service=audit_service,
        ),
        PurchaseRequisitionSubmitHandler(
            requisition_service=service.requisitions,
            publisher=publisher,
            audit_service=audit_service,
        ),
        PurchaseRequisitionCancelHandler(
            requisition_service=service.requisitions,
            publisher=publisher,
            audit_service=audit_service,
        ),
    ]


def get_execution_handlers(
    service: ProcurementService,
    *,
    publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> list[ExecutionHandler]:
    """Return every Procurement execution handler in deterministic order."""
    handlers: list[ExecutionHandler] = _get_base_execution_handlers(
        service,
        publisher=publisher,
        audit_service=audit_service,
    )
    handlers.extend(
        get_rfq_handlers(
            rfq_service=service.rfqs,
            publisher=publisher,
            audit_service=audit_service,
        )
    )
    handlers.extend(
        get_po_handlers(
            po_service=service.purchase_orders,
            publisher=publisher,
            audit_service=audit_service,
        )
    )
    handlers.extend(
        get_grn_handlers(
            grn_service=service.goods_receipts,
            publisher=publisher,
            audit_service=audit_service,
        )
    )
    handlers.extend(
        get_vendor_invoice_handlers(
            invoice_service=service.vendor_invoices,
            publisher=publisher,
            audit_service=audit_service,
        )
    )
    return sorted(handlers, key=lambda handler: handler.priority)


def register_execution_handlers(
    registry: ExecutionRegistry,
    service: ProcurementService,
    *,
    publisher: DomainEventPublisher,
    audit_service: AuditService,
) -> list[str]:
    """Register all Procurement execution handlers into the given registry."""
    intent_types: list[str] = []
    for handler in _get_base_execution_handlers(
        service,
        publisher=publisher,
        audit_service=audit_service,
    ):
        registry.register(handler)
        intent_types.append(handler.intent_type)
    intent_types.extend(
        register_rfq_handlers(
            registry,
            rfq_service=service.rfqs,
            publisher=publisher,
            audit_service=audit_service,
        )
    )
    intent_types.extend(
        register_po_handlers(
            registry,
            po_service=service.purchase_orders,
            publisher=publisher,
            audit_service=audit_service,
        )
    )
    intent_types.extend(
        register_grn_handlers(
            registry,
            grn_service=service.goods_receipts,
            publisher=publisher,
            audit_service=audit_service,
        )
    )
    intent_types.extend(
        register_vendor_invoice_handlers(
            registry,
            invoice_service=service.vendor_invoices,
            publisher=publisher,
            audit_service=audit_service,
        )
    )
    return intent_types


# ---------------------------------------------------------------------------
# Workflows
# ---------------------------------------------------------------------------


def get_workflows() -> list[WorkflowDefinition]:
    """Return every Procurement workflow definition."""
    return [
        get_rfq_workflow(),
        get_po_workflow(),
        get_grn_workflow(),
        get_vendor_invoice_workflow(),
    ]


def register_workflows(registry: WorkflowRegistry) -> list[str]:
    """Register all Procurement workflow definitions into the given registry."""
    workflow_ids: list[str] = []
    workflow_ids.append(register_rfq_workflow(registry))
    workflow_ids.append(register_po_workflow(registry))
    workflow_ids.append(register_grn_workflow(registry))
    workflow_ids.append(register_vendor_invoice_workflow(registry))
    return workflow_ids


# ---------------------------------------------------------------------------
# Approval chains
# ---------------------------------------------------------------------------

SUPPLIER_APPROVAL_CHAIN = ApprovalChain(
    intent_type="procurement.supplier.create",
    levels=(
        ApprovalLevel(level=0, role="procurement_manager", approval_required=True),
    ),
    description="Single procurement manager approval for supplier creation",
)

REQUISITION_APPROVAL_CHAIN = ApprovalChain(
    intent_type="procurement.requisition.submit",
    levels=(
        ApprovalLevel(level=0, role="employee", approval_required=True),
        ApprovalLevel(level=1, role="department_manager", approval_required=True),
        ApprovalLevel(level=2, role="purchase_manager", approval_required=True),
    ),
    description="Employee → Department Manager → Purchase Manager approval for requisition submission",
)


def get_approval_chains() -> list[ApprovalChain]:
    """Return every Procurement approval chain in deterministic order."""
    return [
        SUPPLIER_APPROVAL_CHAIN,
        REQUISITION_APPROVAL_CHAIN,
        *get_rfq_approval_chains(),
        *get_po_approval_chains(),
        *get_grn_approval_chains(),
        *get_vendor_invoice_approval_chains(),
    ]


def register_approval_chains(registry: ApprovalRegistry) -> list[str]:
    """Register all Procurement approval chains into the given registry."""
    intent_types: list[str] = []
    for chain in (SUPPLIER_APPROVAL_CHAIN, REQUISITION_APPROVAL_CHAIN):
        registry.register(chain)
        intent_types.append(chain.intent_type)
    intent_types.extend(register_rfq_approval(registry))
    intent_types.extend(register_po_approval(registry))
    intent_types.extend(register_grn_approval(registry))
    intent_types.extend(register_vendor_invoice_approval(registry))
    return intent_types


# ---------------------------------------------------------------------------
# Domain events
# ---------------------------------------------------------------------------

_DOMAIN_EVENT_MODULES = (
    domain_events,
    rfq_events,
    purchase_order_events,
    goods_receipt_events,
    vendor_invoice_events,
)


def get_domain_event_classes() -> tuple[type[DomainEvent], ...]:
    """Return every Procurement DomainEvent class in deterministic order."""
    classes: set[type[DomainEvent]] = set()
    for module in _DOMAIN_EVENT_MODULES:
        for value in vars(module).values():
            if (
                isinstance(value, type)
                and issubclass(value, DomainEvent)
                and value is not DomainEvent
            ):
                classes.add(value)
    return tuple(
        sorted(
            classes,
            key=lambda cls: cls.__dataclass_fields__["event_type"].default,
        )
    )


def register_domain_events(registry: EventRegistry) -> list[str]:
    """Register all Procurement DomainEvent types into the given registry."""
    event_types: list[str] = []
    for event_class in get_domain_event_classes():
        event_type = event_class.__dataclass_fields__["event_type"].default
        registry.register(event_type, event_class)
        event_types.append(event_type)
    return event_types


def register_event_subscribers(
    event_bus: EventBus,
    audit_service: AuditService,
    metrics_service: MetricsService,
) -> None:
    """Register all Procurement EventBus subscribers."""
    register_procurement_handlers(event_bus, audit_service, metrics_service)
    register_purchase_requisition_handlers(event_bus, audit_service, metrics_service)


# ---------------------------------------------------------------------------
# Capability bootstrap
# ---------------------------------------------------------------------------


def register_procurement_capability(
    *,
    service: ProcurementService,
    publisher: DomainEventPublisher,
    audit_service: AuditService,
    policy_registry: PolicyRegistry,
    execution_registry: ExecutionRegistry,
    workflow_registry: WorkflowRegistry,
    approval_registry: ApprovalRegistry,
    event_registry: EventRegistry,
) -> dict[str, list[str]]:
    """Register every Procurement capability asset into the platform registries.

    Args:
        service: The ProcurementService providing the shared repositories
            and sub-services used by the handlers.
        publisher: The shared DomainEventPublisher.
        audit_service: The shared AuditService.
        policy_registry: Registry receiving all Procurement policy rules.
        execution_registry: Registry receiving all Procurement execution handlers.
        workflow_registry: Registry receiving all Procurement workflow definitions.
        approval_registry: Registry receiving all Procurement approval chains.
        event_registry: Registry receiving all Procurement domain events.

    Returns:
        A mapping of registration area to the registered identifiers, in
        deterministic order.
    """
    return {
        "policy_rules": register_policy_rules(policy_registry),
        "execution_handlers": register_execution_handlers(
            execution_registry,
            service,
            publisher=publisher,
            audit_service=audit_service,
        ),
        "workflows": register_workflows(workflow_registry),
        "approval_chains": register_approval_chains(approval_registry),
        "domain_events": register_domain_events(event_registry),
    }
