"""Shared helpers for vendor invoice policy rules.

Vendor invoice intents carry their structured data in a string-keyed
``action_payload``; line items are serialized as a JSON string under the
``items`` key. These helpers keep the parsing consistent across rules.
"""

from __future__ import annotations

from app.capabilities.procurement.policy.requisition_payload import parse_items

__all__ = ["parse_items"]
