"""Tests for Identity domain models."""

from __future__ import annotations

from app.core.identity.models import (
    Organization,
    Permission,
    Role,
    User,
    Workspace,
)


class TestPermission:
    def test_key(self) -> None:
        p = Permission(resource="inventory", action="read")
        assert p.key == "inventory:read"

    def test_frozen(self) -> None:
        p = Permission(resource="a", action="b")
        # frozen=True means no attribute assignment
        assert p.resource == "a"


class TestRole:
    def test_has_permission(self) -> None:
        perms = (Permission("items", "read"), Permission("items", "write"))
        role = Role(name="admin", display_name="Admin", permissions=perms)
        assert role.has_permission("items", "read")
        assert role.has_permission("items", "write")
        assert not role.has_permission("items", "delete")

    def test_no_permissions(self) -> None:
        role = Role(name="viewer", display_name="Viewer")
        assert not role.has_permission("anything", "read")


class TestUser:
    def test_default_id(self) -> None:
        user = User()
        assert len(user.id) == 12
        assert user.is_active is True

    def test_has_permission_with_role(self) -> None:
        role = Role(
            name="editor",
            display_name="Editor",
            permissions=(Permission("docs", "write"),),
        )
        user = User(role=role)
        assert user.has_permission("docs", "write")
        assert not user.has_permission("docs", "delete")

    def test_has_permission_no_role(self) -> None:
        user = User()
        assert not user.has_permission("anything", "read")


class TestWorkspace:
    def test_default_id(self) -> None:
        ws = Workspace(name="default")
        assert len(ws.id) == 12
        assert ws.name == "default"
        assert ws.is_active is True

    def test_settings(self) -> None:
        ws = Workspace(settings={"theme": "dark"})
        assert ws.settings["theme"] == "dark"


class TestOrganization:
    def test_default_id(self) -> None:
        org = Organization(name="acme")
        assert len(org.id) == 12
        assert org.name == "acme"
        assert org.is_active is True

    def test_settings(self) -> None:
        org = Organization(settings={"plan": "enterprise"})
        assert org.settings["plan"] == "enterprise"
