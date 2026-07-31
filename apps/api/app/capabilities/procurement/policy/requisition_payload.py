"""Shared helpers for purchase requisition policy rules.

Requisition intents carry their structured data in a string-keyed
``action_payload``; line items are serialized as a JSON string under
the ``items`` key. These helpers keep the parsing consistent across
rules.
"""

from __future__ import annotations

import json
from typing import Any


def parse_items(raw: str | None) -> list[dict[str, Any]]:
    """Parse the serialized ``items`` payload into a list of dicts."""
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [item for item in parsed if isinstance(item, dict)]


def item_product_ids(items: list[dict[str, Any]]) -> list[str]:
    """Return the non-empty product_ids referenced by the items."""
    ids: list[str] = []
    for item in items:
        product_id = str(item.get("product_id", "") or "").strip()
        if product_id:
            ids.append(product_id)
    return ids
