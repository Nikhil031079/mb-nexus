"""Identity domain models for MB Nexus.

Domain models only - no authentication implementation.
These models define the structure of identity and access entities.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Permission:
    """A single permission grant.

    Represents a specific action allowed on a resource.
    """

    resource: str
    action: str

    @property
    def key(self) -> str:
        """Unique permission key."""
        return f"{self.resource}:{self.action}"


@dataclass(frozen=True)
class Role:
    """A named collection of permissions.

    Roles are assigned to users within an organization/workspace context.
    """

    name: str
    display_name: str
    permissions: tuple[Permission, ...] = ()
    description: str = ""

    def has_permission(self, resource: str, action: str) -> bool:
        """Check if this role grants a specific permission."""
        perm = Permission(resource=resource, action=action)
        return perm in self.permissions


@dataclass
class User:
    """A user within an organization.

    Contains identity information and role assignments.
    """

    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    email: str = ""
    display_name: str = ""
    is_active: bool = True
    organization_id: str = ""
    role: Role | None = None

    def has_permission(self, resource: str, action: str) -> bool:
        """Check if this user has a specific permission through their role."""
        if self.role is None:
            return False
        return self.role.has_permission(resource, action)


@dataclass
class Workspace:
    """A workspace within an organization.

    Workspaces provide logical grouping of resources and users.
    """

    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = ""
    organization_id: str = ""
    is_active: bool = True
    settings: dict[str, str] = field(default_factory=dict)


@dataclass
class Organization:
    """The top-level organizational entity.

    Organizations own workspaces, users, and resources.
    """

    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = ""
    display_name: str = ""
    is_active: bool = True
    settings: dict[str, str] = field(default_factory=dict)
