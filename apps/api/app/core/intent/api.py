"""API v1 Intent endpoints.

RESTful endpoints for creating, retrieving, and listing Intents.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.core.intent.engine import IntentEngine
from app.core.intent.enums import IntentPriority, IntentSource
from app.core.intent.exceptions import IntentError

router = APIRouter(prefix="/api/v1/intents", tags=["intents"])

_engine: IntentEngine | None = None


def get_engine() -> IntentEngine:
    global _engine
    if _engine is None:
        from app.core.kernel.kernel import get_kernel
        _engine = get_kernel().intents
    return _engine


def set_engine(eng: IntentEngine) -> None:
    global _engine
    _engine = eng


# =========================================================================
# Create Intent
# =========================================================================

@router.post("")
async def create_intent(request: dict) -> dict:
    engine = get_engine()
    try:
        intent_type = request.get("intent_type", "")
        description = request.get("description", "")
        source_str = request.get("source", "user")
        created_by = request.get("created_by", "")
        tenant_id = request.get("tenant_id", "")
        priority_str = request.get("priority", "normal")
        action_payload = request.get("action_payload")
        metadata = request.get("metadata")

        source = IntentSource(source_str) if source_str in [s.value for s in IntentSource] else IntentSource.USER
        priority = IntentPriority(priority_str) if priority_str in [p.value for p in IntentPriority] else IntentPriority.NORMAL

        intent = await engine.create_intent(
            intent_type=intent_type,
            description=description,
            source=source,
            created_by=created_by,
            tenant_id=tenant_id,
            priority=priority,
            action_payload=action_payload,
            metadata=metadata,
        )
        return {"success": True, "data": intent.to_dict()}
    except IntentError as exc:
        return {"success": False, "error": str(exc)}
    except (KeyError, ValueError) as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# Get Intent
# =========================================================================

@router.get("/{intent_id}")
async def get_intent(intent_id: str) -> dict:
    engine = get_engine()
    try:
        intent = await engine.get_intent(intent_id)
        return {"success": True, "data": intent.to_dict()}
    except IntentError as exc:
        return {"success": False, "error": str(exc)}


# =========================================================================
# List Intents
# =========================================================================

@router.get("")
async def list_intents() -> dict:
    engine = get_engine()
    try:
        result = await engine.list_intents()
        return {
            "success": True,
            "data": [i.to_dict() for i in result.items],
            "count": result.total_count,
        }
    except IntentError as exc:
        return {"success": False, "error": str(exc)}
