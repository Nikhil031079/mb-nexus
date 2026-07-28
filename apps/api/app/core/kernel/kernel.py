"""Application Kernel for MB Nexus.

The Kernel is the central orchestrator that boots the application,
initializes all Core services, and manages the application lifecycle.
It contains NO business logic.
"""

from __future__ import annotations

import logging
from typing import Any

from app.core.audit.service import AuditService
from app.core.authentication.manager import AuthenticationService
from app.core.authorization.manager import PermissionManager, PolicyManager, RoleManager
from app.core.capabilities.manager import CapabilityManager
from app.core.config.manager import ConfigManager
from app.core.database.manager import DatabaseManager
from app.core.events.bus import Event, EventBus
from app.core.events.publisher import DomainEventPublisher
from app.core.events.registry import EventRegistry
from app.core.events.serializer import EventSerializer
from app.core.feature_flags.manager import FeatureFlagManager
from app.core.health.manager import HealthManager
from app.core.lifecycle.manager import LifecycleManager, LifecycleState
from app.core.logging.config import setup_logging
from app.core.metrics.service import MetricsService
from app.core.migrations.manager import MigrationManager
from app.core.notifications.provider import NotificationManager
from app.core.preferences.service import PreferenceService
from app.core.runtime.manager import RuntimeManager
from app.core.scheduler.manager import SchedulerManager
from app.core.secrets.manager import SecretsManager
from app.core.services.container import ServiceContainer
from app.core.sessions.manager import SessionManager
from app.core.storage.provider import StorageManager
from app.core.tenant.manager import TenantContext, TenantManager
from app.core.transactions.manager import TransactionManager
from app.core.version.service import VersionService
from app.core.intent.engine import IntentEngine
from app.core.intent.processor import IntentProcessor
from app.core.intent.state_machine import IntentStateMachine
from app.core.policy.engine import PolicyEngine
from app.core.policy.registry import PolicyRegistry
from app.core.workers.manager import WorkerManager

from app.core.approval.engine import ApprovalEngine
from app.core.approval.registry import ApprovalRegistry
from app.core.approval.repository import ApprovalRepository

from app.core.workflow.backend import InMemoryWorkflowBackend
from app.core.workflow.engine import WorkflowEngine
from app.core.workflow.registry import WorkflowRegistry
from app.core.workflow.repository import WorkflowRepository

logger = logging.getLogger(__name__)


class Kernel:
    """Central orchestrator for MB Nexus.

    The Kernel is responsible for:
    - Booting the application
    - Initializing all Core services
    - Loading configuration
    - Starting lifecycle management
    - Registering capabilities
    - Publishing startup/shutdown events
    - Graceful shutdown

    The Kernel contains NO business logic and must NEVER reference
    specific business modules (MB Crunchy, Divija, etc.).

    Example usage::

        kernel = Kernel()
        await kernel.boot()
        # ... application runs ...
        await kernel.shutdown()
    """

    def __init__(self, env_file: str | None = None) -> None:
        self._env_file = env_file
        self._lifecycle = LifecycleManager()
        self._event_bus = EventBus()
        self._config = ConfigManager(env_file=env_file)
        self._version_service = VersionService()
        self._health_manager = HealthManager()
        self._capability_manager = CapabilityManager()
        self._scheduler = SchedulerManager()
        self._service_container = ServiceContainer()

        # Sprint 003: Platform Runtime services
        self._runtime_manager = RuntimeManager(event_bus=self._event_bus)
        self._feature_flag_manager = FeatureFlagManager()
        self._storage_manager = StorageManager()
        self._secrets_manager = SecretsManager()
        self._notification_manager = NotificationManager()
        self._metrics_service = MetricsService()
        self._worker_manager = WorkerManager(event_bus=self._event_bus)

        # Sprint 004: IAM services
        self._authentication_service = AuthenticationService()
        self._permission_manager = PermissionManager()
        self._role_manager = RoleManager()
        self._policy_manager = PolicyManager(role_manager=self._role_manager)
        self._session_manager = SessionManager()
        self._audit_service = AuditService()
        self._preference_service = PreferenceService()

        # Sprint 005: Database & Multi-Tenant services
        self._database_manager = DatabaseManager(event_bus=self._event_bus)
        self._tenant_manager = TenantManager()
        self._tenant_context = TenantContext()
        self._transaction_manager = TransactionManager()
        self._migration_manager = MigrationManager()

        # Sprint 002: Intent Platform — Domain Event Framework
        self._event_registry = EventRegistry()
        self._event_serializer = EventSerializer(registry=self._event_registry)
        self._domain_event_publisher = DomainEventPublisher(
            event_bus=self._event_bus,
            serializer=self._event_serializer,
        )

        self._intent_engine = IntentEngine(
            event_bus=self._event_bus,
            audit_service=self._audit_service,
            publisher=self._domain_event_publisher,
        )
        self._intent_processor = IntentProcessor(
            event_bus=self._event_bus,
            audit_service=self._audit_service,
            repository=self._intent_engine.repository,
            publisher=self._domain_event_publisher,
        )
        self._intent_state_machine = IntentStateMachine(
            event_bus=self._event_bus,
            repository=self._intent_engine.repository,
        )

        # Sprint 003: Policy Framework
        self._policy_registry = PolicyRegistry()
        self._policy_engine = PolicyEngine(
            registry=self._policy_registry,
            event_bus=self._event_bus,
            publisher=self._domain_event_publisher,
        )

        # Sprint 003: Approval Framework
        self._approval_registry = ApprovalRegistry()
        self._approval_repository = ApprovalRepository()
        self._approval_engine = ApprovalEngine(
            registry=self._approval_registry,
            repository=self._approval_repository,
            publisher=self._domain_event_publisher,
            audit_service=self._audit_service,
        )

        # Sprint 003: Workflow Framework
        self._workflow_registry = WorkflowRegistry()
        self._workflow_repository = WorkflowRepository()
        self._workflow_backend = InMemoryWorkflowBackend()
        self._workflow_engine = WorkflowEngine(
            registry=self._workflow_registry,
            repository=self._workflow_repository,
            backend=self._workflow_backend,
            publisher=self._domain_event_publisher,
            audit_service=self._audit_service,
        )

        # Register platform + capability domain events
        self._register_domain_events()

        self._register_core_services()

    def _register_domain_events(self) -> None:
        """Register all known DomainEvent types in the EventRegistry."""
        # Intent events
        from app.core.intent.events import (
            IntentCreated,
            IntentProcessingCompleted,
            IntentProcessingStarted,
            IntentUpdated,
            IntentValidationFailed,
        )

        for cls in (
            IntentCreated,
            IntentUpdated,
            IntentProcessingStarted,
            IntentProcessingCompleted,
            IntentValidationFailed,
        ):
            self._event_registry.register(
                cls.__dataclass_fields__["event_type"].default, cls
            )

        # Policy events
        from app.core.policy.events import (
            PolicyDenied,
            PolicyEvaluationCompleted,
            PolicyEvaluationStarted,
            PolicyRequiresApproval,
        )

        for cls in (
            PolicyEvaluationStarted,
            PolicyEvaluationCompleted,
            PolicyDenied,
            PolicyRequiresApproval,
        ):
            self._event_registry.register(
                cls.__dataclass_fields__["event_type"].default, cls
            )

        # Inventory intent events
        from app.capabilities.inventory.events.domain_events import (
            InventoryStockAdjusted,
            InventoryStockAdjustmentFailed,
            InventoryStockAdjustmentRequested,
        )

        for cls in (
            InventoryStockAdjustmentRequested,
            InventoryStockAdjusted,
            InventoryStockAdjustmentFailed,
        ):
            self._event_registry.register(
                cls.__dataclass_fields__["event_type"].default, cls
            )

        # Approval events
        from app.core.approval.events import (
            ApprovalCompleted,
            ApprovalDelegated,
            ApprovalGranted,
            ApprovalRejected,
            ApprovalRequested,
        )

        for cls in (
            ApprovalRequested,
            ApprovalGranted,
            ApprovalRejected,
            ApprovalDelegated,
            ApprovalCompleted,
        ):
            self._event_registry.register(
                cls.__dataclass_fields__["event_type"].default, cls
            )

        # Workflow events
        from app.core.workflow.events import (
            WorkflowCancelled,
            WorkflowCompleted,
            WorkflowFailed,
            WorkflowPaused,
            WorkflowResumed,
            WorkflowStarted,
        )

        for cls in (
            WorkflowStarted,
            WorkflowPaused,
            WorkflowResumed,
            WorkflowCompleted,
            WorkflowFailed,
            WorkflowCancelled,
        ):
            self._event_registry.register(
                cls.__dataclass_fields__["event_type"].default, cls
            )

    def _register_core_services(self) -> None:
        """Register core services in the DI container."""
        self._service_container.register_instance(LifecycleManager, self._lifecycle)
        self._service_container.register_instance(EventBus, self._event_bus)
        self._service_container.register_instance(ConfigManager, self._config)
        self._service_container.register_instance(VersionService, self._version_service)
        self._service_container.register_instance(HealthManager, self._health_manager)
        self._service_container.register_instance(CapabilityManager, self._capability_manager)
        self._service_container.register_instance(SchedulerManager, self._scheduler)
        self._service_container.register_instance(ServiceContainer, self._service_container)

        # Platform Runtime services
        self._service_container.register_instance(RuntimeManager, self._runtime_manager)
        self._service_container.register_instance(FeatureFlagManager, self._feature_flag_manager)
        self._service_container.register_instance(StorageManager, self._storage_manager)
        self._service_container.register_instance(SecretsManager, self._secrets_manager)
        self._service_container.register_instance(NotificationManager, self._notification_manager)
        self._service_container.register_instance(MetricsService, self._metrics_service)
        self._service_container.register_instance(WorkerManager, self._worker_manager)

        # Sprint 004: IAM services
        self._service_container.register_instance(AuthenticationService, self._authentication_service)
        self._service_container.register_instance(PermissionManager, self._permission_manager)
        self._service_container.register_instance(RoleManager, self._role_manager)
        self._service_container.register_instance(PolicyManager, self._policy_manager)
        self._service_container.register_instance(SessionManager, self._session_manager)
        self._service_container.register_instance(AuditService, self._audit_service)
        self._service_container.register_instance(PreferenceService, self._preference_service)

        # Sprint 005: Database & Multi-Tenant services
        self._service_container.register_instance(DatabaseManager, self._database_manager)
        self._service_container.register_instance(TenantManager, self._tenant_manager)
        self._service_container.register_instance(TenantContext, self._tenant_context)
        self._service_container.register_instance(TransactionManager, self._transaction_manager)
        self._service_container.register_instance(MigrationManager, self._migration_manager)

        # Sprint 002: Intent Platform — Domain Event Framework
        self._service_container.register_instance(EventRegistry, self._event_registry)
        self._service_container.register_instance(EventSerializer, self._event_serializer)
        self._service_container.register_instance(DomainEventPublisher, self._domain_event_publisher)
        self._service_container.register_instance(IntentEngine, self._intent_engine)
        self._service_container.register_instance(IntentProcessor, self._intent_processor)
        self._service_container.register_instance(IntentStateMachine, self._intent_state_machine)

        # Sprint 003: Policy Framework
        self._service_container.register_instance(PolicyRegistry, self._policy_registry)
        self._service_container.register_instance(PolicyEngine, self._policy_engine)

        # Sprint 003: Approval Framework
        self._service_container.register_instance(ApprovalRegistry, self._approval_registry)
        self._service_container.register_instance(ApprovalRepository, self._approval_repository)
        self._service_container.register_instance(ApprovalEngine, self._approval_engine)

        # Sprint 003: Workflow Framework
        self._service_container.register_instance(WorkflowRegistry, self._workflow_registry)
        self._service_container.register_instance(WorkflowRepository, self._workflow_repository)
        self._service_container.register_instance(InMemoryWorkflowBackend, self._workflow_backend)
        self._service_container.register_instance(WorkflowEngine, self._workflow_engine)

    @property
    def lifecycle(self) -> LifecycleManager:
        return self._lifecycle

    @property
    def event_bus(self) -> EventBus:
        return self._event_bus

    @property
    def config(self) -> ConfigManager:
        return self._config

    @property
    def version(self) -> VersionService:
        return self._version_service

    @property
    def health(self) -> HealthManager:
        return self._health_manager

    @property
    def capabilities(self) -> CapabilityManager:
        return self._capability_manager

    @property
    def scheduler(self) -> SchedulerManager:
        return self._scheduler

    @property
    def services(self) -> ServiceContainer:
        return self._service_container

    @property
    def runtime(self) -> RuntimeManager:
        return self._runtime_manager

    @property
    def feature_flags(self) -> FeatureFlagManager:
        return self._feature_flag_manager

    @property
    def storage(self) -> StorageManager:
        return self._storage_manager

    @property
    def secrets(self) -> SecretsManager:
        return self._secrets_manager

    @property
    def notifications(self) -> NotificationManager:
        return self._notification_manager

    @property
    def metrics(self) -> MetricsService:
        return self._metrics_service

    @property
    def workers(self) -> WorkerManager:
        return self._worker_manager

    # Sprint 004: IAM properties
    @property
    def authentication(self) -> AuthenticationService:
        return self._authentication_service

    @property
    def permissions(self) -> PermissionManager:
        return self._permission_manager

    @property
    def roles(self) -> RoleManager:
        return self._role_manager

    @property
    def policies(self) -> PolicyManager:
        return self._policy_manager

    @property
    def sessions(self) -> SessionManager:
        return self._session_manager

    @property
    def audit(self) -> AuditService:
        return self._audit_service

    @property
    def preferences(self) -> PreferenceService:
        return self._preference_service

    # Sprint 005: Database & Multi-Tenant properties
    @property
    def database(self) -> DatabaseManager:
        return self._database_manager

    @property
    def tenants(self) -> TenantManager:
        return self._tenant_manager

    @property
    def tenant_context(self) -> TenantContext:
        return self._tenant_context

    @property
    def transactions(self) -> TransactionManager:
        return self._transaction_manager

    @property
    def migrations(self) -> MigrationManager:
        return self._migration_manager

    # Sprint 002: Intent Platform properties
    @property
    def intents(self) -> IntentEngine:
        return self._intent_engine

    @property
    def intent_processor(self) -> IntentProcessor:
        return self._intent_processor

    @property
    def intent_state_machine(self) -> IntentStateMachine:
        return self._intent_state_machine

    # Sprint 002: Domain Event Framework properties
    @property
    def event_registry(self) -> EventRegistry:
        return self._event_registry

    @property
    def event_serializer(self) -> EventSerializer:
        return self._event_serializer

    @property
    def domain_event_publisher(self) -> DomainEventPublisher:
        return self._domain_event_publisher

    # Sprint 003: Policy Framework properties
    @property
    def policy_registry(self) -> PolicyRegistry:
        return self._policy_registry

    @property
    def policy_engine(self) -> PolicyEngine:
        return self._policy_engine

    # Sprint 003: Approval Framework properties
    @property
    def approval_engine(self) -> ApprovalEngine:
        return self._approval_engine

    @property
    def approval_repository(self) -> ApprovalRepository:
        return self._approval_repository

    @property
    def approval_registry(self) -> ApprovalRegistry:
        return self._approval_registry

    # Sprint 003: Workflow Framework properties
    @property
    def workflow_engine(self) -> WorkflowEngine:
        return self._workflow_engine

    @property
    def workflow_registry(self) -> WorkflowRegistry:
        return self._workflow_registry

    @property
    def workflow_repository(self) -> WorkflowRepository:
        return self._workflow_repository

    @property
    def workflow_backend(self) -> InMemoryWorkflowBackend:
        return self._workflow_backend

    async def boot(self) -> None:
        """Boot the application.

        Performs the following steps:
        1. Transition to INITIALIZING
        2. Load configuration
        3. Setup logging
        4. Initialize health checks
        5. Start runtime
        6. Record startup metrics
        7. Transition to RUNNING
        8. Publish startup event
        """
        logger.info("Kernel booting...")

        self._lifecycle.transition_to(LifecycleState.INITIALIZING)

        # Load configuration
        self._config.load()
        env = self._config.get_environment()
        logger.info("Configuration loaded (environment=%s)", env.environment)

        # Setup logging
        setup_logging(
            level=env.log_level,
            console=True,
            correlation_ids=True,
        )
        logger.info("Logging configured")

        # Initialize health
        version_info = self._version_service.get_version()
        self._health_manager.set_version(version_info)
        self._health_manager.set_environment(env.environment)
        logger.info("Health service initialized")

        # Start runtime
        await self._runtime_manager.start()

        # Record startup metrics
        self._metrics_service.set("kernel.boot_time_seconds", self._runtime_manager.uptime_seconds)
        self._metrics_service.increment("kernel.boot_count")
        self._metrics_service.set("iam.permissions", len(self._permission_manager.list_permissions()))
        self._metrics_service.set("iam.roles", len(self._role_manager.list_roles()))
        self._metrics_service.set("iam.policies", len(self._policy_manager.list_policies()))

        # Transition to RUNNING
        self._lifecycle.transition_to(LifecycleState.RUNNING)

        # Publish startup event
        self._event_bus.publish(
            Event(
                event_type="kernel.started",
                source="kernel",
                data={
                    "version": version_info,
                    "environment": env.environment,
                },
            )
        )
        logger.info("Kernel booted successfully")

    async def shutdown(self) -> None:
        """Shutdown the application gracefully.

        Performs the following steps:
        1. Publish shutdown event
        2. Transition to STOPPING
        3. Stop workers
        4. Stop scheduler
        5. Disable all capabilities
        6. Stop runtime
        7. Transition to STOPPED
        """
        logger.info("Kernel shutting down...")

        # Publish shutdown event
        self._event_bus.publish(
            Event(event_type="kernel.stopping", source="kernel")
        )

        self._lifecycle.transition_to(LifecycleState.STOPPING)

        # Stop workers
        await self._worker_manager.stop_all()
        logger.info("Workers stopped")

        # Stop scheduler
        await self._scheduler.stop()
        logger.info("Scheduler stopped")

        # Disable capabilities
        for cap_meta in self._capability_manager.list_capabilities():
            try:
                self._capability_manager.disable(cap_meta.name)
            except Exception:
                logger.exception("Failed to disable capability: %s", cap_meta.name)

        # Stop runtime
        await self._runtime_manager.stop()

        self._lifecycle.transition_to(LifecycleState.STOPPED)

        self._event_bus.publish(
            Event(event_type="kernel.stopped", source="kernel")
        )
        logger.info("Kernel stopped")

    def get_kernel_info(self) -> dict[str, Any]:
        """Get kernel information for diagnostics.

        Returns:
            Dictionary with version, environment, lifecycle state, and service count.
        """
        return {
            "name": "MB Nexus Kernel",
            "version": self._version_service.get_version(),
            "lifecycle_state": self._lifecycle.state.value,
            "runtime_status": self._runtime_manager.status.value,
            "registered_services": self._service_container.get_registered_services(),
            "registered_capabilities": [
                m.name for m in self._capability_manager.list_capabilities()
            ],
            "event_handler_count": self._event_bus.handler_count,
            "scheduler_jobs": len(self._scheduler.get_jobs()),
            "feature_flags": len(self._feature_flag_manager.list_flags()),
            "workers": len(self._worker_manager.list_workers()),
            "iam": {
                "permissions": len(self._permission_manager.list_permissions()),
                "roles": len(self._role_manager.list_roles()),
                "policies": len(self._policy_manager.list_policies()),
                "active_sessions": len(self._session_manager.list_active_sessions()),
                "audit_entries": self._audit_service.count(),
            },
            "database": self._database_manager.get_diagnostics(),
            "tenants": self._tenant_manager.count(),
            "migrations": {
                "applied": self._migration_manager.applied_count,
                "pending": self._migration_manager.pending_count,
            },
        }


_kernel: Kernel | None = None


def get_kernel() -> Kernel:
    """Get the global kernel instance.

    Returns:
        The global Kernel instance.

    Raises:
        RuntimeError: If the kernel has not been initialized.
    """
    global _kernel
    if _kernel is None:
        _kernel = Kernel()
    return _kernel


def set_kernel(kernel: Kernel) -> None:
    """Set the global kernel instance."""
    global _kernel
    _kernel = kernel
