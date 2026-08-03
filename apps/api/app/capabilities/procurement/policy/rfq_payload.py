"""Shared helpers for RFQ policy rules.

RFQ intents carry their structured data in a string-keyed
``action_payload``; line items are serialized as a JSON string under
the ``items`` key and supplier lists under ``supplier_ids``. These
helpers keep the parsing consistent across rules.
"""

from __future__ import annotations

import json
from typing import Any

from app.capabilities.procurement.policy.requisition_payload import parse_items

__all__ = ["parse_items", "parse_supplier_ids"]


def parse_supplier_ids(raw: Any) -> list[str]:
    """Parse the serialized ``supplier_ids`` payload into a list of ids.

    Accepts a JSON-encoded list string, a comma-separated string, or an
    already-decoded list/tuple. Returns an empty list for empty input.
    """
    if raw is None or raw == "":
        return []
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
            except (TypeError, ValueError):
                return []
        else:
            return [s.strip() for s in stripped.split(",") if s.strip()]
    else:
        parsed = raw
    if isinstance(parsed, str):
        return [s.strip() for s in parsed.split(",") if s.strip()]
    if isinstance(parsed, (list, tuple)):
        return [str(s).strip() for s in parsed if str(s).strip()]
    return []
