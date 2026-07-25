"""MB Nexus Core Layer.

The Core Layer provides platform capabilities that all modules depend on.
It contains NO business logic and must NEVER reference specific business domains.

Core packages:
- kernel: Application orchestrator
- config: Configuration management
- lifecycle: Application state management
- logging: Structured logging
- events: Publish/subscribe event bus
- capabilities: Capability discovery and management
- scheduler: Background job scheduling
- services: Dependency injection container
- health: Health monitoring
- version: Version information
- runtime: Runtime lifecycle management
- identity: Domain models (Organization, Workspace, User, Role, Permission)
- feature_flags: Feature flag management
- storage: Storage abstraction (Local, future S3/Azure/GCS)
- secrets: Secrets management (Env, future Vault)
- notifications: Notification framework (Console, future Email/SMS/Push)
- metrics: Application metrics
- workers: Background worker framework
- authentication: Password hashing, login/logout, password policy
- authorization: Permission, role, and policy management
- sessions: Session lifecycle management
- audit: Immutable audit logging
- preferences: User preference store
- database: Database provider abstraction (SQLite, PostgreSQL)
- tenant: Tenant foundation (identification, context, lifecycle)
- repositories: Base domain model and repository framework
- transactions: Unit of Work and transaction management
- migrations: Schema migration framework
- validation: Reusable validation framework
"""

from __future__ import annotations

from app.core.audit.service import AuditAction, AuditEntry, AuditService
from app.core.authentication.manager import (
    AuthenticationService,
    AuthResult,
    LoginRequest,
    PasswordHasher,
    PasswordPolicy,
    PasswordResetToken,
    PBKDF2HMACHasher,
)
from app.core.authorization.manager import (
    AllowAllPolicy,
    DenyAllPolicy,
    PermissionBasedPolicy,
    PermissionDefinition,
    PermissionManager,
    Policy,
    PolicyContext,
    PolicyDecision,
    PolicyManager,
    RoleBasedPolicy,
    RoleDefinition,
    RoleManager,
)
from app.core.capabilities.manager import (
    Capability,
    CapabilityManager,
    CapabilityMetadata,
    CapabilityStatus,
)
from app.core.config.manager import ConfigManager, EnvironmentConfig
from app.core.database.manager import DatabaseManager
from app.core.database.provider import (
    ConnectionConfig,
    DatabaseProvider,
    DatabaseStatus,
    InMemoryDatabaseProvider,
    SQLiteProvider,
)
from app.core.events.bus import Event, EventBus
from app.core.exceptions import (
    AuditError,
    AuthenticationError,
    AuthorizationError,
    CapabilityError,
    ConfigurationError,
    ConflictError,
    DatabaseError,
    EventError,
    FeatureFlagError,
    ForbiddenError,
    IdentityError,
    LifecycleError,
    MBNexusError,
    MetricsError,
    MigrationError,
    NotFoundError,
    NotificationError,
    PreferenceError,
    RuntimeOperationError,
    SchedulerError,
    SecretsError,
    ServiceContainerError,
    SessionError,
    SpecificationError,
    StorageError,
    TenantError,
    TransactionError,
    ValidationError,
    WorkerError,
)
from app.core.feature_flags.manager import FeatureFlag, FeatureFlagManager
from app.core.health.manager import HealthCheckResult, HealthManager, HealthStatus
from app.core.identity.models import (
    Organization,
    Permission,
    Role,
    User,
    Workspace,
)
from app.core.kernel.kernel import Kernel, get_kernel, set_kernel
from app.core.lifecycle.manager import LifecycleManager, LifecycleState
from app.core.logging.config import (
    get_correlation_id,
    get_logger,
    set_correlation_id,
    setup_logging,
)
from app.core.metrics.service import MetricsService
from app.core.migrations.manager import (
    Migration,
    MigrationManager,
    MigrationRecord,
    MigrationStatus,
)
from app.core.notifications.provider import (
    ConsoleNotificationProvider,
    Notification,
    NotificationManager,
    NotificationProvider,
)
from app.core.preferences.service import (
    PreferenceDefinition,
    PreferenceService,
    UserPreference,
)
from app.core.repositories.base import (
    AggregateRoot,
    DomainEvent,
    Entity,
    InMemoryRepository,
    PageRequest,
    PageResult,
    Repository,
    Specification,
    ValueObject,
)
from app.core.runtime.manager import RuntimeManager, RuntimeStatus
from app.core.scheduler.manager import JobStatus, SchedulerManager
from app.core.secrets.manager import (
    EnvironmentSecretsProvider,
    SecretEntry,
    SecretsManager,
    SecretsProvider,
)
from app.core.services.container import ServiceContainer, ServiceLifetime
from app.core.sessions.manager import (
    DeviceInfo,
    Session,
    SessionManager,
    SessionStatus,
)
from app.core.storage.provider import (
    LocalStorageProvider,
    StorageFile,
    StorageManager,
    StorageProvider,
)
from app.core.tenant.manager import (
    Tenant,
    TenantContext,
    TenantManager,
    TenantStatus,
)
from app.core.transactions.manager import (
    IsolationLevel,
    TransactionEntry,
    TransactionManager,
    TransactionStatus,
    UnitOfWork,
)
from app.core.validation.validator import (
    DictValidator,
    EmailRule,
    MaxLengthRule,
    MinLengthRule,
    OneOfRule,
    PatternRule,
    RangeRule,
    RequiredRule,
    ValidationResult,
    ValidationRule,
    Validator,
)
from app.core.version.service import VersionService
from app.core.workers.manager import Worker, WorkerEntry, WorkerManager, WorkerStatus

__all__ = [
    # Kernel
    "Kernel", "get_kernel", "set_kernel",
    # Config
    "ConfigManager", "ConfigurationError", "EnvironmentConfig",
    # Lifecycle
    "LifecycleManager", "LifecycleState", "LifecycleError",
    # Logging
    "get_correlation_id", "get_logger", "set_correlation_id", "setup_logging",
    # Events
    "Event", "EventBus", "EventError",
    # Capabilities
    "Capability", "CapabilityManager", "CapabilityMetadata", "CapabilityStatus", "CapabilityError",
    # Scheduler
    "JobStatus", "SchedulerManager", "SchedulerError",
    # Services
    "ServiceContainer", "ServiceContainerError", "ServiceLifetime",
    # Health
    "HealthCheckResult", "HealthManager", "HealthStatus",
    # Version
    "VersionService",
    # Runtime
    "RuntimeManager", "RuntimeStatus", "RuntimeOperationError",
    # Identity
    "Organization", "Permission", "Role", "User", "Workspace", "IdentityError",
    # Feature Flags
    "FeatureFlag", "FeatureFlagManager", "FeatureFlagError",
    # Storage
    "LocalStorageProvider", "StorageFile", "StorageManager", "StorageProvider", "StorageError",
    # Secrets
    "EnvironmentSecretsProvider", "SecretEntry", "SecretsManager", "SecretsProvider", "SecretsError",
    # Notifications
    "ConsoleNotificationProvider", "Notification", "NotificationManager", "NotificationProvider", "NotificationError",
    # Metrics
    "MetricsService", "MetricsError",
    # Workers
    "Worker", "WorkerEntry", "WorkerManager", "WorkerStatus", "WorkerError",
    # Authentication
    "AuthResult", "AuthenticationService", "AuthenticationError", "LoginRequest",
    "PasswordHasher", "PasswordPolicy", "PasswordResetToken", "PBKDF2HMACHasher",
    # Authorization
    "AllowAllPolicy", "AuthorizationError", "DenyAllPolicy", "PermissionBasedPolicy",
    "PermissionDefinition", "PermissionManager", "Policy", "PolicyContext",
    "PolicyDecision", "PolicyManager", "RoleBasedPolicy", "RoleDefinition", "RoleManager",
    # Sessions
    "DeviceInfo", "Session", "SessionError", "SessionManager", "SessionStatus",
    # Audit
    "AuditAction", "AuditEntry", "AuditError", "AuditService",
    # Preferences
    "PreferenceDefinition", "PreferenceError", "PreferenceService", "UserPreference",
    # Database
    "ConnectionConfig", "DatabaseError", "DatabaseManager", "DatabaseProvider",
    "DatabaseStatus", "InMemoryDatabaseProvider", "SQLiteProvider",
    # Tenant
    "Tenant", "TenantContext", "TenantError", "TenantManager", "TenantStatus",
    # Repositories
    "AggregateRoot", "DomainEvent", "Entity", "InMemoryRepository",
    "PageRequest", "PageResult", "Repository", "Specification", "ValueObject",
    # Transactions
    "IsolationLevel", "TransactionEntry", "TransactionError", "TransactionManager",
    "TransactionStatus", "UnitOfWork",
    # Migrations
    "Migration", "MigrationError", "MigrationManager", "MigrationRecord", "MigrationStatus",
    # Validation
    "DictValidator", "EmailRule", "MaxLengthRule", "MinLengthRule", "OneOfRule",
    "PatternRule", "RangeRule", "RequiredRule", "SpecificationError",
    "ValidationResult", "ValidationRule", "Validator",
    # Exceptions
    "MBNexusError", "ConflictError", "NotFoundError", "ForbiddenError", "ValidationError",
]
