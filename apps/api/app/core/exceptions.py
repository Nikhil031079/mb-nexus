"""Core exception hierarchy for MB Nexus.

All platform-level exceptions inherit from MBNexusError.
Business modules should create their own exception hierarchies
that inherit from the appropriate base exception.
"""

from __future__ import annotations


class MBNexusError(Exception):
    """Base exception for all MB Nexus platform errors."""


class ConfigurationError(MBNexusError):
    """System configuration is invalid or missing."""


class ValidationError(MBNexusError):
    """Input validation failed."""


class NotFoundError(MBNexusError):
    """Requested resource does not exist."""


class ConflictError(MBNexusError):
    """Operation conflicts with current state."""


class ForbiddenError(MBNexusError):
    """User lacks permission for this operation."""


class LifecycleError(MBNexusError):
    """Operation is not valid in the current lifecycle state."""


class CapabilityError(MBNexusError):
    """Capability registration or execution failed."""


class EventError(MBNexusError):
    """Event publication or subscription failed."""


class SchedulerError(MBNexusError):
    """Scheduler operation failed."""


class ServiceContainerError(MBNexusError):
    """Service registration or resolution failed."""


class RuntimeOperationError(MBNexusError):
    """Runtime operation failed."""


class IdentityError(MBNexusError):
    """Identity or access operation failed."""


class FeatureFlagError(MBNexusError):
    """Feature flag operation failed."""


class StorageError(MBNexusError):
    """Storage operation failed."""


class SecretsError(MBNexusError):
    """Secrets management operation failed."""


class NotificationError(MBNexusError):
    """Notification delivery failed."""


class MetricsError(MBNexusError):
    """Metrics operation failed."""


class WorkerError(MBNexusError):
    """Worker operation failed."""


class AuthenticationError(MBNexusError):
    """Authentication operation failed (login, password, credentials)."""


class AuthorizationError(MBNexusError):
    """Authorization check failed (permission denied, role not assigned)."""


class SessionError(MBNexusError):
    """Session management operation failed."""


class AuditError(MBNexusError):
    """Audit logging operation failed."""


class PreferenceError(MBNexusError):
    """Preference management operation failed."""


class DatabaseError(MBNexusError):
    """Database operation failed (connection, query, transaction)."""


class TenantError(MBNexusError):
    """Tenant management operation failed."""


class MigrationError(MBNexusError):
    """Migration operation failed."""


class TransactionError(MBNexusError):
    """Transaction management operation failed."""


class SpecificationError(MBNexusError):
    """Specification evaluation failed."""


class IntentError(MBNexusError):
    """Intent platform operation failed."""
