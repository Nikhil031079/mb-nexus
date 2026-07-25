"""Tenant Foundation for MB Nexus.

Provides tenant identification, context, resolution, and lifecycle management.
All data is in-memory — database persistence is deferred.
"""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from app.core.exceptions import ConflictError, NotFoundError

logger = logging.getLogger(__name__)

_current_tenant: ContextVar[Tenant | None] = ContextVar("current_tenant", default=None)


class TenantStatus(Enum):
    """Tenant lifecycle status."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"


@dataclass
class Tenant:
    """A tenant in the system.

    Tenants provide isolation boundaries for data and configuration.
    """

    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = ""
    slug: str = ""
    display_name: str = ""
    status: TenantStatus = TenantStatus.ACTIVE
    config: dict[str, str] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class TenantContext:
    """Thread-safe tenant context using contextvars.

    Provides get/set operations for the current tenant in the request lifecycle.

    Example usage::

        ctx = TenantContext()
        ctx.set(tenant)
        current = ctx.get()
        ctx.clear()
    """

    def __init__(self) -> None:
        self._var: ContextVar[Tenant | None] = ContextVar("tenant_context", default=None)

    def get(self) -> Tenant | None:
        """Get the current tenant."""
        return self._var.get()

    def set(self, tenant: Tenant) -> None:
        """Set the current tenant."""
        self._var.set(tenant)

    def clear(self) -> None:
        """Clear the current tenant."""
        self._var.set(None)

    @property
    def has_tenant(self) -> bool:
        """Check if a tenant is set."""
        return self._var.get() is not None

    @property
    def tenant_id(self) -> str | None:
        """Get the current tenant ID."""
        tenant = self._var.get()
        return tenant.id if tenant else None


class TenantResolver(ABC):
    """Abstract base for tenant resolvers.

    Implementations resolve a tenant from a request, header, domain, etc.
    """

    @abstractmethod
    async def resolve(self, context: dict[str, Any]) -> Tenant | None:
        """Resolve tenant from request context."""


class HeaderTenantResolver(TenantResolver):
    """Resolves tenant from X-Tenant-ID header."""

    def __init__(self, header_name: str = "X-Tenant-ID") -> None:
        self._header_name = header_name

    async def resolve(self, context: dict[str, Any]) -> Tenant | None:
        headers = context.get("headers", {})
        tenant_id = headers.get(self._header_name)
        if tenant_id:
            return Tenant(id=tenant_id)
        return None


class TenantManager:
    """Manages tenant lifecycle: create, suspend, deactivate, configure.

    All data is in-memory. Database persistence is deferred.

    Example usage::

        mgr = TenantManager()
        tenant = mgr.create("acme", name="Acme Corp")
        assert mgr.get("acme").status == TenantStatus.ACTIVE
    """

    def __init__(self) -> None:
        self._tenants: dict[str, Tenant] = {}
        self._slug_index: dict[str, str] = {}  # slug -> id

    def create(
        self,
        tenant_id: str,
        name: str = "",
        slug: str = "",
        display_name: str = "",
        config: dict[str, str] | None = None,
    ) -> Tenant:
        """Create a new tenant.

        Raises:
            ConflictError: If tenant_id or slug already exists.
        """
        if tenant_id in self._tenants:
            raise ConflictError(f"Tenant '{tenant_id}' already exists")
        if slug and slug in self._slug_index:
            raise ConflictError(f"Tenant slug '{slug}' already exists")
        tenant = Tenant(
            id=tenant_id,
            name=name,
            slug=slug or tenant_id,
            display_name=display_name or name,
            config=config or {},
        )
        self._tenants[tenant_id] = tenant
        self._slug_index[tenant.slug] = tenant_id
        logger.info("Created tenant: %s (%s)", tenant_id, tenant.slug)
        return tenant

    def get(self, tenant_id: str) -> Tenant:
        """Get a tenant by ID.

        Raises:
            NotFoundError: If the tenant does not exist.
        """
        if tenant_id not in self._tenants:
            raise NotFoundError(f"Tenant '{tenant_id}' not found")
        return self._tenants[tenant_id]

    def get_by_slug(self, slug: str) -> Tenant:
        """Get a tenant by slug.

        Raises:
            NotFoundError: If the slug does not match any tenant.
        """
        tenant_id = self._slug_index.get(slug)
        if tenant_id is None:
            raise NotFoundError(f"Tenant with slug '{slug}' not found")
        return self._tenants[tenant_id]

    def update(self, tenant_id: str, **kwargs: str | dict[str, str] | TenantStatus) -> Tenant:
        """Update tenant fields.

        Raises:
            NotFoundError: If the tenant does not exist.
        """
        tenant = self.get(tenant_id)
        for key, value in kwargs.items():
            if hasattr(tenant, key):
                setattr(tenant, key, value)
        tenant.updated_at = datetime.now(UTC)
        return tenant

    def suspend(self, tenant_id: str) -> Tenant:
        """Suspend a tenant."""
        return self.update(tenant_id, status=TenantStatus.SUSPENDED)

    def deactivate(self, tenant_id: str) -> Tenant:
        """Deactivate a tenant."""
        return self.update(tenant_id, status=TenantStatus.DEACTIVATED)

    def reactivate(self, tenant_id: str) -> Tenant:
        """Reactivate a suspended or deactivated tenant."""
        return self.update(tenant_id, status=TenantStatus.ACTIVE)

    def delete(self, tenant_id: str) -> None:
        """Delete a tenant.

        Raises:
            NotFoundError: If the tenant does not exist.
        """
        tenant = self.get(tenant_id)
        self._slug_index.pop(tenant.slug, None)
        del self._tenants[tenant_id]
        logger.info("Deleted tenant: %s", tenant_id)

    def list_tenants(self, status: TenantStatus | None = None) -> list[Tenant]:
        """List tenants, optionally filtered by status."""
        tenants = list(self._tenants.values())
        if status is not None:
            tenants = [t for t in tenants if t.status == status]
        return tenants

    def count(self) -> int:
        """Get the number of tenants."""
        return len(self._tenants)
