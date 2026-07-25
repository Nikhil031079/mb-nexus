"""Tests for Authorization: PermissionManager, RoleManager, PolicyManager."""

from __future__ import annotations

import pytest

from app.core.authorization.manager import (
    AllowAllPolicy,
    DenyAllPolicy,
    PermissionBasedPolicy,
    PermissionManager,
    PolicyContext,
    PolicyManager,
    RoleBasedPolicy,
    RoleManager,
)
from app.core.exceptions import ConflictError, NotFoundError


class TestPermissionManager:
    def test_register(self) -> None:
        pm = PermissionManager()
        perm = pm.register("inventory", "view", "View inventory")
        assert perm.key == "inventory.view"

    def test_register_duplicate(self) -> None:
        pm = PermissionManager()
        pm.register("inventory", "view")
        with pytest.raises(ConflictError):
            pm.register("inventory", "view")

    def test_unregister(self) -> None:
        pm = PermissionManager()
        pm.register("inventory", "view")
        pm.unregister("inventory", "view")
        assert not pm.exists("inventory", "view")

    def test_unregister_nonexistent(self) -> None:
        pm = PermissionManager()
        with pytest.raises(NotFoundError):
            pm.unregister("inventory", "view")

    def test_exists(self) -> None:
        pm = PermissionManager()
        pm.register("sales", "create")
        assert pm.exists("sales", "create")
        assert not pm.exists("sales", "delete")

    def test_get(self) -> None:
        pm = PermissionManager()
        pm.register("finance", "approve")
        perm = pm.get("finance", "approve")
        assert perm.resource == "finance"
        assert perm.action == "approve"

    def test_get_nonexistent(self) -> None:
        pm = PermissionManager()
        with pytest.raises(NotFoundError):
            pm.get("finance", "approve")

    def test_list_permissions(self) -> None:
        pm = PermissionManager()
        pm.register("a", "b")
        pm.register("c", "d")
        assert len(pm.list_permissions()) == 2


class TestRoleManager:
    def test_create_role(self) -> None:
        rm = RoleManager()
        role = rm.create_role("admin", display_name="Administrator")
        assert role.name == "admin"
        assert role.display_name == "Administrator"

    def test_create_duplicate_role(self) -> None:
        rm = RoleManager()
        rm.create_role("admin")
        with pytest.raises(ConflictError):
            rm.create_role("admin")

    def test_create_with_parent(self) -> None:
        rm = RoleManager()
        rm.create_role("viewer")
        child = rm.create_role("editor", parent_role="viewer")
        assert child.parent_role == "viewer"

    def test_create_with_nonexistent_parent(self) -> None:
        rm = RoleManager()
        with pytest.raises(NotFoundError, match="Parent role"):
            rm.create_role("editor", parent_role="viewer")

    def test_delete_role(self) -> None:
        rm = RoleManager()
        rm.create_role("admin")
        rm.delete_role("admin")
        assert len(rm.list_roles()) == 0

    def test_delete_nonexistent_role(self) -> None:
        rm = RoleManager()
        with pytest.raises(NotFoundError):
            rm.delete_role("admin")

    def test_delete_role_with_children(self) -> None:
        rm = RoleManager()
        rm.create_role("viewer")
        rm.create_role("editor", parent_role="viewer")
        with pytest.raises(ConflictError):
            rm.delete_role("viewer")

    def test_assign_permission(self) -> None:
        rm = RoleManager()
        rm.create_role("viewer")
        rm.assign_permission("viewer", "inventory.view")
        assert rm.has_permission("viewer", "inventory.view")

    def test_assign_permission_nonexistent_role(self) -> None:
        rm = RoleManager()
        with pytest.raises(NotFoundError):
            rm.assign_permission("viewer", "inventory.view")

    def test_revoke_permission(self) -> None:
        rm = RoleManager()
        rm.create_role("viewer")
        rm.assign_permission("viewer", "inventory.view")
        rm.revoke_permission("viewer", "inventory.view")
        assert not rm.has_permission("viewer", "inventory.view")

    def test_revoke_permission_nonexistent_role(self) -> None:
        rm = RoleManager()
        with pytest.raises(NotFoundError):
            rm.revoke_permission("viewer", "inventory.view")

    def test_has_permission_inherited(self) -> None:
        rm = RoleManager()
        rm.create_role("viewer")
        rm.assign_permission("viewer", "inventory.view")
        rm.create_role("editor", parent_role="viewer")
        assert rm.has_permission("editor", "inventory.view")

    def test_has_permission_not_granted(self) -> None:
        rm = RoleManager()
        rm.create_role("viewer")
        assert not rm.has_permission("viewer", "inventory.delete")

    def test_has_permission_nonexistent_role(self) -> None:
        rm = RoleManager()
        assert not rm.has_permission("viewer", "anything")

    def test_get_role(self) -> None:
        rm = RoleManager()
        rm.create_role("admin")
        role = rm.get_role("admin")
        assert role.name == "admin"

    def test_get_role_nonexistent(self) -> None:
        rm = RoleManager()
        with pytest.raises(NotFoundError):
            rm.get_role("admin")

    def test_list_roles(self) -> None:
        rm = RoleManager()
        rm.create_role("a")
        rm.create_role("b")
        assert len(rm.list_roles()) == 2

    def test_get_effective_permissions(self) -> None:
        rm = RoleManager()
        rm.create_role("viewer")
        rm.assign_permission("viewer", "inventory.view")
        rm.create_role("editor", parent_role="viewer")
        rm.assign_permission("editor", "inventory.edit")
        perms = rm.get_effective_permissions("editor")
        assert "inventory.view" in perms
        assert "inventory.edit" in perms

    def test_get_effective_permissions_nonexistent(self) -> None:
        rm = RoleManager()
        assert rm.get_effective_permissions("nope") == set()


class TestPolicyManager:
    def test_allow_all(self) -> None:
        pm = PolicyManager()
        pm.add_policy(AllowAllPolicy())
        decision = pm.evaluate(PolicyContext(user_id="u1"))
        assert decision.allowed

    def test_deny_all(self) -> None:
        pm = PolicyManager()
        pm.add_policy(DenyAllPolicy())
        decision = pm.evaluate(PolicyContext(user_id="u1"))
        assert not decision.allowed

    def test_deny_takes_precedence(self) -> None:
        pm = PolicyManager()
        pm.add_policy(AllowAllPolicy())
        pm.add_policy(DenyAllPolicy())
        decision = pm.evaluate(PolicyContext(user_id="u1"))
        assert not decision.allowed

    def test_no_policies_deny_by_default(self) -> None:
        pm = PolicyManager()
        decision = pm.evaluate(PolicyContext(user_id="u1"))
        assert not decision.allowed
        assert "No policies" in decision.reason

    def test_role_based_policy(self) -> None:
        pm = PolicyManager()
        pm.add_policy(RoleBasedPolicy(("admin",)))
        allowed = pm.evaluate(PolicyContext(user_id="u1", roles=("admin",)))
        denied = pm.evaluate(PolicyContext(user_id="u1", roles=("viewer",)))
        assert allowed.allowed
        assert not denied.allowed

    def test_permission_based_policy(self) -> None:
        rm = RoleManager()
        rm.create_role("viewer")
        rm.assign_permission("viewer", "inventory.view")
        pm = PolicyManager(role_manager=rm)
        pm.add_policy(PermissionBasedPolicy(rm))
        ctx = PolicyContext(user_id="u1", resource="inventory", action="view", roles=("viewer",))
        assert pm.evaluate(ctx).allowed

    def test_permission_based_policy_denied(self) -> None:
        rm = RoleManager()
        rm.create_role("viewer")
        rm.assign_permission("viewer", "inventory.view")
        pm = PolicyManager(role_manager=rm)
        pm.add_policy(PermissionBasedPolicy(rm))
        ctx = PolicyContext(user_id="u1", resource="inventory", action="delete", roles=("viewer",))
        assert not pm.evaluate(ctx).allowed

    def test_remove_policy(self) -> None:
        pm = PolicyManager()
        pm.add_policy(AllowAllPolicy())
        pm.remove_policy(AllowAllPolicy)
        decision = pm.evaluate(PolicyContext(user_id="u1"))
        assert not decision.allowed

    def test_list_policies(self) -> None:
        pm = PolicyManager()
        pm.add_policy(AllowAllPolicy())
        assert pm.list_policies() == ["AllowAllPolicy"]
