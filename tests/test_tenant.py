"""Tests for Tenant Foundation."""

from __future__ import annotations

import pytest

from app.core.exceptions import ConflictError, NotFoundError
from app.core.tenant.manager import (
    HeaderTenantResolver,
    Tenant,
    TenantContext,
    TenantManager,
    TenantStatus,
)


class TestTenant:
    def test_default_values(self) -> None:
        t = Tenant()
        assert t.id
        assert t.status == TenantStatus.ACTIVE
        assert t.config == {}

    def test_custom_values(self) -> None:
        t = Tenant(id="t1", name="Acme", slug="acme")
        assert t.name == "Acme"
        assert t.slug == "acme"


class TestTenantContext:
    def test_get_set_clear(self) -> None:
        ctx = TenantContext()
        assert ctx.get() is None
        assert not ctx.has_tenant
        tenant = Tenant(id="t1")
        ctx.set(tenant)
        assert ctx.has_tenant
        assert ctx.tenant_id == "t1"
        ctx.clear()
        assert ctx.get() is None

    def test_no_tenant(self) -> None:
        ctx = TenantContext()
        assert ctx.tenant_id is None


class TestTenantManager:
    def test_create(self) -> None:
        mgr = TenantManager()
        tenant = mgr.create("t1", name="Acme", slug="acme")
        assert tenant.id == "t1"
        assert tenant.name == "Acme"
        assert tenant.slug == "acme"

    def test_create_duplicate_id(self) -> None:
        mgr = TenantManager()
        mgr.create("t1")
        with pytest.raises(ConflictError):
            mgr.create("t1")

    def test_create_duplicate_slug(self) -> None:
        mgr = TenantManager()
        mgr.create("t1", slug="acme")
        with pytest.raises(ConflictError):
            mgr.create("t2", slug="acme")

    def test_get(self) -> None:
        mgr = TenantManager()
        mgr.create("t1", name="Acme")
        tenant = mgr.get("t1")
        assert tenant.name == "Acme"

    def test_get_nonexistent(self) -> None:
        mgr = TenantManager()
        with pytest.raises(NotFoundError):
            mgr.get("nope")

    def test_get_by_slug(self) -> None:
        mgr = TenantManager()
        mgr.create("t1", slug="acme")
        tenant = mgr.get_by_slug("acme")
        assert tenant.id == "t1"

    def test_get_by_slug_nonexistent(self) -> None:
        mgr = TenantManager()
        with pytest.raises(NotFoundError):
            mgr.get_by_slug("nope")

    def test_update(self) -> None:
        mgr = TenantManager()
        mgr.create("t1")
        mgr.update("t1", name="Updated")
        assert mgr.get("t1").name == "Updated"

    def test_suspend_and_reactivate(self) -> None:
        mgr = TenantManager()
        mgr.create("t1")
        mgr.suspend("t1")
        assert mgr.get("t1").status == TenantStatus.SUSPENDED
        mgr.reactivate("t1")
        assert mgr.get("t1").status == TenantStatus.ACTIVE

    def test_deactivate(self) -> None:
        mgr = TenantManager()
        mgr.create("t1")
        mgr.deactivate("t1")
        assert mgr.get("t1").status == TenantStatus.DEACTIVATED

    def test_delete(self) -> None:
        mgr = TenantManager()
        mgr.create("t1", slug="acme")
        mgr.delete("t1")
        assert mgr.count() == 0

    def test_list_tenants(self) -> None:
        mgr = TenantManager()
        mgr.create("t1")
        mgr.create("t2")
        assert len(mgr.list_tenants()) == 2

    def test_list_by_status(self) -> None:
        mgr = TenantManager()
        mgr.create("t1")
        mgr.create("t2")
        mgr.suspend("t2")
        assert len(mgr.list_tenants(status=TenantStatus.ACTIVE)) == 1
        assert len(mgr.list_tenants(status=TenantStatus.SUSPENDED)) == 1

    def test_count(self) -> None:
        mgr = TenantManager()
        assert mgr.count() == 0
        mgr.create("t1")
        assert mgr.count() == 1


class TestHeaderTenantResolver:
    @pytest.mark.asyncio
    async def test_resolve_from_header(self) -> None:
        resolver = HeaderTenantResolver()
        ctx = {"headers": {"X-Tenant-ID": "t1"}}
        tenant = await resolver.resolve(ctx)
        assert tenant is not None
        assert tenant.id == "t1"

    @pytest.mark.asyncio
    async def test_resolve_no_header(self) -> None:
        resolver = HeaderTenantResolver()
        tenant = await resolver.resolve({"headers": {}})
        assert tenant is None
