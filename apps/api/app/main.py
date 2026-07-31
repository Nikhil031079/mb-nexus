from __future__ import annotations

import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request, Response

from app.capabilities.inventory.api.routes import router as inventory_router
from app.capabilities.procurement.api.routes import router as procurement_router
from app.core.events import Event
from app.core.intent.api import router as intent_router
from app.core.kernel import Kernel
from app.core.logging import get_correlation_id, set_correlation_id

logger = logging.getLogger(__name__)

kernel = Kernel()


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
    await kernel.boot()
    kernel.event_bus.publish(
        Event(event_type="api.started", source="api")
    )
    logger.info("FastAPI application started")
    yield
    kernel.event_bus.publish(
        Event(event_type="api.stopping", source="api")
    )
    await kernel.shutdown()
    logger.info("FastAPI application stopped")


app = FastAPI(
    title="mb-nexus",
    version=kernel.version.get_version(),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.include_router(inventory_router)
app.include_router(procurement_router)
app.include_router(intent_router)


@app.middleware("http")
async def correlation_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    cid = request.headers.get("X-Correlation-ID", get_correlation_id())
    set_correlation_id(cid)
    response: Response = await call_next(request)
    response.headers["X-Correlation-ID"] = get_correlation_id()
    return response


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": "mb-nexus",
        "version": kernel.version.get_version(),
    }


@app.get("/health")
def health() -> dict:  # type: ignore[type-arg]
    return kernel.health.get_health()


@app.get("/health/ready")
def readiness() -> dict:  # type: ignore[type-arg]
    return kernel.health.get_readiness()


@app.get("/health/live")
def liveness() -> dict:  # type: ignore[type-arg]
    return kernel.health.get_liveness()


@app.get("/health/diagnostics")
def diagnostics() -> dict:  # type: ignore[type-arg]
    return kernel.health.get_diagnostics()


@app.get("/routes")
def routes() -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for route in app.routes:
        if hasattr(route, "routes"):
            for sub in route.routes:
                if hasattr(sub, "path"):
                    result.append({"path": sub.path, "name": sub.name or "unknown"})
        elif hasattr(route, "path"):
            result.append({"path": route.path, "name": route.name or "unknown"})
    return result


@app.get("/kernel")
def kernel_info() -> dict:  # type: ignore[type-arg]
    return kernel.get_kernel_info()


@app.get("/runtime")
def runtime_info() -> dict:  # type: ignore[type-arg]
    return kernel.runtime.get_diagnostics()


@app.get("/metrics")
def metrics_info() -> dict:  # type: ignore[type-arg]
    return kernel.metrics.get_metrics()


@app.get("/feature-flags")
def feature_flags_info() -> dict:  # type: ignore[type-arg]
    return {"flags": kernel.feature_flags.get_status()}


# =========================================================================
# Sprint 004: Versioned API v1 — IAM Endpoints
# =========================================================================

# --- Auth ---

@app.post("/api/v1/auth/login")
def auth_login(request: dict) -> dict:  # type: ignore[type-arg]
    from app.core.authentication.manager import LoginRequest
    email = request.get("email", "")
    password = request.get("password", "")
    result = kernel.authentication.login(LoginRequest(email=email, password=password))
    kernel.audit.record(
        action="auth.login" if result.success else "auth.login_failed",
        user_id=result.user_id,
        resource_type="session",
        details={"email": email},
        success=result.success,
        error_message=result.error,
    )
    if result.success:
        kernel.metrics.increment("auth.login_success")
        session = kernel.sessions.create_session(result.user_id)
        return {
            "success": True,
            "user_id": result.user_id,
            "session_id": session.session_id,
        }
    kernel.metrics.increment("auth.login_failure")
    return {"success": False, "error": result.error}


@app.post("/api/v1/auth/logout")
def auth_logout(request: dict) -> dict:  # type: ignore[type-arg]
    user_id = request.get("user_id", "")
    session_id = request.get("session_id", "")
    if session_id:
        with suppress(Exception):
            kernel.sessions.invalidate_session(session_id)
    kernel.authentication.logout(user_id)
    kernel.audit.record(
        action="auth.logout",
        user_id=user_id,
        resource_type="session",
        resource_id=session_id,
    )
    return {"success": True}


@app.post("/api/v1/auth/register")
def auth_register(request: dict) -> dict:  # type: ignore[type-arg]
    user_id = request.get("user_id", "")
    email = request.get("email", "")
    password = request.get("password", "")
    try:
        kernel.authentication.register_user(user_id, email, password)
        kernel.audit.record(
            action="auth.register",
            user_id=user_id,
            resource_type="user",
            resource_id=user_id,
            details={"email": email},
        )
        return {"success": True, "user_id": user_id}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@app.post("/api/v1/auth/change-password")
def auth_change_password(request: dict) -> dict:  # type: ignore[type-arg]
    user_id = request.get("user_id", "")
    old_password = request.get("old_password", "")
    new_password = request.get("new_password", "")
    try:
        kernel.authentication.change_password(user_id, old_password, new_password)
        kernel.audit.record(
            action="auth.password_changed",
            user_id=user_id,
            resource_type="user",
            resource_id=user_id,
        )
        return {"success": True}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@app.get("/api/v1/auth/policy")
def auth_policy() -> dict:  # type: ignore[type-arg]
    policy = kernel.authentication.get_policy()
    return {
        "min_length": policy.min_length,
        "max_length": policy.max_length,
        "require_uppercase": policy.require_uppercase,
        "require_lowercase": policy.require_lowercase,
        "require_digit": policy.require_digit,
        "require_special": policy.require_special,
    }


# --- Sessions ---

@app.get("/api/v1/sessions")
def list_sessions(user_id: str | None = None) -> dict:  # type: ignore[type-arg]
    sessions = kernel.sessions.list_active_sessions(user_id=user_id)
    return {
        "sessions": [
            {
                "session_id": s.session_id,
                "user_id": s.user_id,
                "status": s.status.value,
                "created_at": s.created_at.isoformat(),
                "last_activity": s.last_activity.isoformat(),
            }
            for s in sessions
        ],
        "count": len(sessions),
    }


@app.get("/api/v1/sessions/{session_id}")
def get_session(session_id: str) -> dict:  # type: ignore[type-arg]
    from app.core.exceptions import NotFoundError
    try:
        session = kernel.sessions.get_session(session_id)
        health = kernel.sessions.get_session_health(session_id)
        return {
            "session_id": session.session_id,
            "user_id": session.user_id,
            "status": session.status.value,
            "created_at": session.created_at.isoformat(),
            "last_activity": session.last_activity.isoformat(),
            "health": health,
        }
    except NotFoundError:
        return {"error": "Session not found"}


@app.post("/api/v1/sessions/{session_id}/invalidate")
def invalidate_session(session_id: str) -> dict:  # type: ignore[type-arg]
    kernel.sessions.invalidate_session(session_id)
    kernel.audit.record(
        action="sessions.session_invalidated",
        resource_type="session",
        resource_id=session_id,
    )
    return {"success": True}


@app.post("/api/v1/sessions/invalidate-all")
def invalidate_all_sessions(request: dict) -> dict:  # type: ignore[type-arg]
    user_id = request.get("user_id", "")
    count = kernel.sessions.invalidate_all_user_sessions(user_id)
    return {"success": True, "invalidated": count}


# --- Permissions ---

@app.get("/api/v1/permissions")
def list_permissions() -> dict:  # type: ignore[type-arg]
    perms = kernel.permissions.list_permissions()
    return {
        "permissions": [
            {"resource": p.resource, "action": p.action, "description": p.description}
            for p in perms
        ],
        "count": len(perms),
    }


@app.post("/api/v1/permissions")
def register_permission(request: dict) -> dict:  # type: ignore[type-arg]
    resource = request.get("resource", "")
    action = request.get("action", "")
    description = request.get("description", "")
    try:
        perm = kernel.permissions.register(resource, action, description)
        kernel.audit.record(
            action="authorization.permission_registered",
            resource_type="permission",
            resource_id=perm.key,
        )
        return {"success": True, "key": perm.key}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


# --- Roles ---

@app.get("/api/v1/roles")
def list_roles() -> dict:  # type: ignore[type-arg]
    roles = kernel.roles.list_roles()
    return {
        "roles": [
            {
                "name": r.name,
                "display_name": r.display_name,
                "description": r.description,
                "permission_keys": sorted(r.permission_keys),
                "parent_role": r.parent_role,
            }
            for r in roles
        ],
        "count": len(roles),
    }


@app.post("/api/v1/roles")
def create_role(request: dict) -> dict:  # type: ignore[type-arg]
    name = request.get("name", "")
    display_name = request.get("display_name", "")
    description = request.get("description", "")
    parent_role = request.get("parent_role")
    try:
        role = kernel.roles.create_role(name, display_name, description, parent_role)
        kernel.audit.record(
            action="authorization.role_created",
            resource_type="role",
            resource_id=name,
        )
        return {"success": True, "name": role.name}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@app.post("/api/v1/roles/{role_name}/permissions")
def assign_role_permission(role_name: str, request: dict) -> dict:  # type: ignore[type-arg]
    permission_key = request.get("permission_key", "")
    try:
        kernel.roles.assign_permission(role_name, permission_key)
        kernel.audit.record(
            action="authorization.permission_assigned",
            resource_type="role",
            resource_id=role_name,
            details={"permission_key": permission_key},
        )
        return {"success": True}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@app.get("/api/v1/roles/{role_name}/effective-permissions")
def get_effective_permissions(role_name: str) -> dict:  # type: ignore[type-arg]
    perms = kernel.roles.get_effective_permissions(role_name)
    return {"role": role_name, "permissions": sorted(perms)}


@app.post("/api/v1/roles/authorize")
def authorize(request: dict) -> dict:  # type: ignore[type-arg]
    from app.core.authorization.manager import PolicyContext
    user_id = request.get("user_id", "")
    resource = request.get("resource", "")
    action = request.get("action", "")
    roles = tuple(request.get("roles", ()))
    context = PolicyContext(user_id=user_id, resource=resource, action=action, roles=roles)
    decision = kernel.policies.evaluate(context)
    return {"allowed": decision.allowed, "reason": decision.reason}


# --- Audit ---

@app.get("/api/v1/audit")
def list_audit(
    user_id: str | None = None,
    action: str | None = None,
    limit: int = 50,
) -> dict:  # type: ignore[type-arg]
    entries = kernel.audit.query(user_id=user_id, action=action, limit=limit)
    return {
        "entries": [
            {
                "entry_id": e.entry_id,
                "timestamp": e.timestamp.isoformat(),
                "action": e.action,
                "user_id": e.user_id,
                "resource_type": e.resource_type,
                "resource_id": e.resource_id,
                "success": e.success,
                "error_message": e.error_message,
            }
            for e in entries
        ],
        "count": len(entries),
    }


@app.get("/api/v1/audit/user/{user_id}")
def audit_user_history(user_id: str, limit: int = 50) -> dict:  # type: ignore[type-arg]
    entries = kernel.audit.get_user_history(user_id, limit=limit)
    return {
        "user_id": user_id,
        "entries": [
            {
                "entry_id": e.entry_id,
                "timestamp": e.timestamp.isoformat(),
                "action": e.action,
                "success": e.success,
            }
            for e in entries
        ],
        "count": len(entries),
    }


# --- Preferences ---

@app.get("/api/v1/preferences/definitions")
def list_preference_definitions() -> dict:  # type: ignore[type-arg]
    defs = kernel.preferences.list_definitions()
    return {
        "definitions": [
            {
                "key": d.key,
                "display_name": d.display_name,
                "description": d.description,
                "default_value": d.default_value,
                "category": d.category,
                "allowed_values": list(d.allowed_values),
            }
            for d in defs
        ],
        "count": len(defs),
    }


@app.get("/api/v1/preferences/{user_id}")
def get_user_preferences(user_id: str) -> dict:  # type: ignore[type-arg]
    return {"user_id": user_id, "preferences": kernel.preferences.get_all_preferences(user_id)}


@app.post("/api/v1/preferences/{user_id}")
def set_user_preference(user_id: str, request: dict) -> dict:  # type: ignore[type-arg]
    key = request.get("key", "")
    value = request.get("value", "")
    try:
        kernel.preferences.set_preference(user_id, key, value)
        kernel.audit.record(
            action="preferences.changed",
            user_id=user_id,
            resource_type="preference",
            resource_id=key,
            details={"value": value},
        )
        return {"success": True, "key": key, "value": value}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@app.delete("/api/v1/preferences/{user_id}/{key}")
def delete_user_preference(user_id: str, key: str) -> dict:  # type: ignore[type-arg]
    try:
        kernel.preferences.delete_preference(user_id, key)
        return {"success": True}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
