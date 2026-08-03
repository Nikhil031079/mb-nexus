"""Vendor invoice line items policy rule for MB Nexus.

Ensures a vendor invoice creation intent carries at least one line item
and that every line references a purchase order line (``po_item_id``), a
product (``product_id``), and carries a positive quantity with non-negative
unit price and tax rate. This is a structural check only — deeper
consistency with the purchase order is enforced by the vendor invoice
domain service.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.intents import INTENT_TYPE_VENDOR_INVOICE_CREATE
from app.capabilities.procurement.policy.vendor_invoice_payload import parse_items
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class VendorInvoiceItemsRule(PolicyRule):
    """Ensures a vendor invoice create intent carries valid line items.

    Looks for the serialized ``items`` key in the intent's
    ``action_payload``. Missing, empty, or malformed items produce a FAIL.
    """

    INTENT_TYPES = (INTENT_TYPE_VENDOR_INVOICE_CREATE,)

    @property
    def name(self) -> str:
        return "vendor_invoice_items"

    @property
    def priority(self) -> int:
        return 77

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — vendor invoice items check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a vendor invoice create intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        items = parse_items(payload.get("items"))
        if not items:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No items in action_payload",
            )

        for index, item in enumerate(items):
            if not str(item.get("po_item_id", "") or "").strip():
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.FAIL,
                    message=f"Item at index {index} is missing po_item_id",
                )
            if not str(item.get("product_id", "") or "").strip():
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.FAIL,
                    message=f"Item at index {index} is missing product_id",
                )
            try:
                quantity = float(item.get("quantity", 0) or 0)
            except (TypeError, ValueError):
                quantity = 0.0
            if quantity <= 0:
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.FAIL,
                    message=f"Item at index {index} must have a positive quantity",
                )
            try:
                unit_price = float(item.get("unit_price", 0) or 0)
            except (TypeError, ValueError):
                unit_price = 0.0
            if unit_price < 0:
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.FAIL,
                    message=f"Item at index {index} cannot have a negative unit_price",
                )
            try:
                tax_rate = float(item.get("tax_rate", 0) or 0)
            except (TypeError, ValueError):
                tax_rate = 0.0
            if tax_rate < 0:
                return RuleResult(
                    rule_name=self.name,
                    status=RuleStatus.FAIL,
                    message=f"Item at index {index} cannot have a negative tax_rate",
                )

        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Vendor invoice carries {len(items)} valid line item(s)",
        )
