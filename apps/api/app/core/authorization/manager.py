"""Authorization for MB Nexus.

Permission management, role management, and policy engine.
No hardcoded business logic — all permissions are registered dynamically.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.core.exceptions import ConflictError, NotFoundError

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Permission Manager
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PermissionDefinition:
    """A registered permission definition."""

    resource: str
    action: str
    description: str = ""

    @property
    def key(self) -> str:
        return f"{self.resource}.{self.action}"


class PermissionManager:
    """Manages the permission catalog.

    Permissions are registered globally and assigned to roles.
    No business-specific permissions are hardcoded.

    Example usage::

        pm = PermissionManager()
        pm.register("inventory", "view", "View inventory items")
        pm.register("inventory", "edit", "Edit inventory items")
        assert pm.exists("inventory", "view")
    """

    def __init__(self) -> None:
        self._permissions: dict[str, PermissionDefinition] = {}

    def register(
        self, resource: str, action: str, description: str = ""
    ) -> PermissionDefinition:
        """Register a new permission.

        Args:
            resource: The resource type (e.g. "inventory").
            action: The action (e.g. "view").
            description: Human-readable description.

        Raises:
            ConflictError: If the permission is already registered.
        """
        key = f"{resource}.{action}"
        if key in self._permissions:
            raise ConflictError(f"Permission '{key}' is already registered")
        perm = PermissionDefinition(
            resource=resource, action=action, description=description
        )
        self._permissions[key] = perm
        logger.debug("Registered permission: %s", key)
        return perm

    def unregister(self, resource: str, action: str) -> None:
        """Unregister a permission.

        Raises:
            NotFoundError: If the permission is not registered.
        """
        key = f"{resource}.{action}"
        if key not in self._permissions:
            raise NotFoundError(f"Permission '{key}' not found")
        del self._permissions[key]
        logger.debug("Unregistered permission: %s", key)

    def exists(self, resource: str, action: str) -> bool:
        """Check if a permission exists."""
        return f"{resource}.{action}" in self._permissions

    def get(self, resource: str, action: str) -> PermissionDefinition:
        """Get a permission definition.

        Raises:
            NotFoundError: If the permission is not registered.
        """
        key = f"{resource}.{action}"
        if key not in self._permissions:
            raise NotFoundError(f"Permission '{key}' not found")
        return self._permissions[key]

    def list_permissions(self) -> list[PermissionDefinition]:
        """List all registered permissions."""
        return list(self._permissions.values())


# ---------------------------------------------------------------------------
# Role Manager
# ---------------------------------------------------------------------------

@dataclass
class RoleDefinition:
    """A role with a set of permission keys (resource.action format)."""

    name: str
    display_name: str = ""
    description: str = ""
    permission_keys: set[str] = field(default_factory=set)
    parent_role: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class RoleManager:
    """Manages roles and their assigned permissions.

    Roles can inherit permissions from a parent role.

    Example usage::

        rm = RoleManager()
        rm.create_role("viewer", display_name="Viewer")
        rm.assign_permission("viewer", "inventory.view")
        assert rm.has_permission("viewer", "inventory.view")
    """

    def __init__(self) -> None:
        self._roles: dict[str, RoleDefinition] = {}

    def create_role(
        self, name: str, display_name: str = "", description: str = "",
        parent_role: str | None = None,
    ) -> RoleDefinition:
        """Create a new role.

        Raises:
            ConflictError: If the role already exists.
            NotFoundError: If the parent role does not exist.
        """
        if name in self._roles:
            raise ConflictError(f"Role '{name}' already exists")
        if parent_role is not None and parent_role not in self._roles:
            raise NotFoundError(f"Parent role '{parent_role}' not found")
        role = RoleDefinition(
            name=name,
            display_name=display_name or name,
            description=description,
            parent_role=parent_role,
        )
        self._roles[name] = role
        logger.debug("Created role: %s (parent=%s)", name, parent_role)
        return role

    def delete_role(self, name: str) -> None:
        """Delete a role.

        Raises:
            NotFoundError: If the role does not exist.
            ConflictError: If another role inherits from this one.
        """
        if name not in self._roles:
            raise NotFoundError(f"Role '{name}' not found")
        for role in self._roles.values():
            if role.parent_role == name:
                raise ConflictError(
                    f"Cannot delete role '{name}': role '{role.name}' inherits from it"
                )
        del self._roles[name]
        logger.debug("Deleted role: %s", name)

    def assign_permission(self, role_name: str, permission_key: str) -> None:
        """Assign a permission key to a role.

        Args:
            role_name: The role name.
            permission_key: Permission key in "resource.action" format.

        Raises:
            NotFoundError: If the role does not exist.
        """
        if role_name not in self._roles:
            raise NotFoundError(f"Role '{role_name}' not found")
        self._roles[role_name].permission_keys.add(permission_key)
        logger.debug("Assigned permission %s to role %s", permission_key, role_name)

    def revoke_permission(self, role_name: str, permission_key: str) -> None:
        """Revoke a permission from a role.

        Raises:
            NotFoundError: If the role does not exist.
        """
        if role_name not in self._roles:
            raise NotFoundError(f"Role '{role_name}' not found")
        self._roles[role_name].permission_keys.discard(permission_key)
        logger.debug("Revoked permission %s from role %s", permission_key, role_name)

    def has_permission(self, role_name: str, permission_key: str) -> bool:
        """Check if a role has a permission (including inherited permissions).

        Resolution order:
        1. Direct permission on the role
        2. Parent role permissions (recursive)
        """
        if role_name not in self._roles:
            return False
        role = self._roles[role_name]
        if permission_key in role.permission_keys:
            return True
        if role.parent_role:
            return self.has_permission(role.parent_role, permission_key)
        return False

    def get_role(self, name: str) -> RoleDefinition:
        """Get a role by name.

        Raises:
            NotFoundError: If the role does not exist.
        """
        if name not in self._roles:
            raise NotFoundError(f"Role '{name}' not found")
        return self._roles[name]

    def list_roles(self) -> list[RoleDefinition]:
        """List all roles."""
        return list(self._roles.values())

    def get_effective_permissions(self, role_name: str) -> set[str]:
        """Get all effective permissions for a role (including inherited)."""
        if role_name not in self._roles:
            return set()
        role = self._roles[role_name]
        perms = set(role.permission_keys)
        if role.parent_role:
            perms |= self.get_effective_permissions(role.parent_role)
        return perms


# ---------------------------------------------------------------------------
# Policy Engine
# ---------------------------------------------------------------------------

class Policy(ABC):
    """Abstract base for authorization policies.

    Policies evaluate whether a request should be allowed or denied.
    """

    @abstractmethod
    def evaluate(self, context: PolicyContext) -> PolicyDecision:
        """Evaluate the policy against a context."""


@dataclass(frozen=True)
class PolicyContext:
    """Context for policy evaluation."""

    user_id: str = ""
    resource: str = ""
    action: str = ""
    roles: tuple[str, ...] = ()
    attributes: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class PolicyDecision:
    """Result of a policy evaluation."""

    allowed: bool
    reason: str = ""


class AllowAllPolicy(Policy):
    """Policy that allows all requests (for testing or admin contexts)."""

    def evaluate(self, context: PolicyContext) -> PolicyDecision:
        return PolicyDecision(allowed=True, reason="AllowAllPolicy")


class DenyAllPolicy(Policy):
    """Policy that denies all requests."""

    def evaluate(self, context: PolicyContext) -> PolicyDecision:
        return PolicyDecision(allowed=False, reason="DenyAllPolicy")


class RoleBasedPolicy(Policy):
    """Policy that checks if the user has any of the required roles."""

    def __init__(self, required_roles: tuple[str, ...]) -> None:
        self._required_roles = required_roles

    def evaluate(self, context: PolicyContext) -> PolicyDecision:
        if any(role in context.roles for role in self._required_roles):
            return PolicyDecision(allowed=True, reason="Role matched")
        return PolicyDecision(
            allowed=False,
            reason=f"Required roles: {', '.join(self._required_roles)}",
        )


class PermissionBasedPolicy(Policy):
    """Policy that checks if a role grants a specific permission."""

    def __init__(self, role_manager: RoleManager) -> None:
        self._role_manager = role_manager

    def evaluate(self, context: PolicyContext) -> PolicyDecision:
        permission_key = f"{context.resource}.{context.action}"
        for role_name in context.roles:
            if self._role_manager.has_permission(role_name, permission_key):
                return PolicyDecision(allowed=True, reason=f"Role '{role_name}' grants {permission_key}")
        return PolicyDecision(
            allowed=False,
            reason=f"No role grants {permission_key}",
        )


class PolicyManager:
    """Manages authorization policies and evaluates access requests.

    Example usage::

        pm = PolicyManager()
        pm.add_policy(RoleBasedPolicy(("admin",)))
        decision = pm.evaluate(PolicyContext(user_id="u1", roles=("admin",)))
        assert decision.allowed
    """

    def __init__(self, role_manager: RoleManager | None = None) -> None:
        self._policies: list[Policy] = []
        self._role_manager = role_manager

    def add_policy(self, policy: Policy) -> None:
        """Add a policy to the evaluation chain."""
        self._policies.append(policy)
        logger.debug("Added policy: %s", type(policy).__name__)

    def remove_policy(self, policy_type: type[Policy]) -> None:
        """Remove policies of a given type."""
        self._policies = [p for p in self._policies if not isinstance(p, policy_type)]

    def evaluate(self, context: PolicyContext) -> PolicyDecision:
        """Evaluate all policies against the context.

        Uses first-match-wins: the first policy to return a decision wins.
        If no policies match, access is denied by default.
        """
        for policy in self._policies:
            decision = policy.evaluate(context)
            if not decision.allowed:
                logger.debug("Policy %s denied: %s", type(policy).__name__, decision.reason)
                return decision
        if not self._policies:
            return PolicyDecision(allowed=False, reason="No policies configured — deny by default")
        return PolicyDecision(allowed=True, reason="All policies passed")

    def list_policies(self) -> list[str]:
        """List registered policy types."""
        return [type(p).__name__ for p in self._policies]
