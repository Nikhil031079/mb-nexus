"""Vendor invoice editable state policy rule for MB Nexus.

Ensures a vendor invoice approve, pay, or cancel intent references a
vendor invoice that exists and is in a state that still permits the
operation — DRAFT for approve, APPROVED for pay, DRAFT or APPROVED for
cancel. The vendor invoice repository is injected via the PolicyContext
configuration under the key ``invoice_repo``.
"""

from __future__ import annotations

import logging

from app.capabilities.procurement.domain.vendor_invoice import VendorInvoice
from app.capabilities.procurement.intents import (
    INTENT_TYPE_VENDOR_INVOICE_APPROVE,
    INTENT_TYPE_VENDOR_INVOICE_CANCEL,
    INTENT_TYPE_VENDOR_INVOICE_PAY,
)
from app.core.policy.context import PolicyContext
from app.core.policy.result import RuleResult, RuleStatus
from app.core.policy.rules import PolicyRule

logger = logging.getLogger(__name__)


class VendorInvoiceEditableRule(PolicyRule):
    """Ensures a vendor invoice approve/pay/cancel intent targets an editable invoice.

    Looks for ``invoice_id`` in the intent's ``action_payload``. If
    missing the rule issues a FAIL. If the invoice repo is not in the
    configuration, only the presence check runs and the state check is
    SKIPPED.
    """

    INTENT_TYPES = (
        INTENT_TYPE_VENDOR_INVOICE_APPROVE,
        INTENT_TYPE_VENDOR_INVOICE_PAY,
        INTENT_TYPE_VENDOR_INVOICE_CANCEL,
    )

    @property
    def name(self) -> str:
        return "vendor_invoice_editable"

    @property
    def priority(self) -> int:
        return 76

    def evaluate(self, context: PolicyContext) -> RuleResult:
        intent = context.intent
        if intent is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.WARNING,
                message="No intent provided — vendor invoice state check skipped",
            )

        intent_type = getattr(intent, "intent_type", "")
        if intent_type not in self.INTENT_TYPES:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message=f"Not a vendor invoice state intent (type={intent_type})",
            )

        payload = getattr(intent, "action_payload", {}) or {}
        invoice_id = payload.get("invoice_id", "")
        if not invoice_id.strip():
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message="No invoice_id in action_payload",
            )

        invoice_repo = context.configuration.get("invoice_repo")
        if invoice_repo is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.SKIPPED,
                message="invoice_repo not available — state check skipped",
            )

        vendor_invoice = self._get(invoice_repo, invoice_id)
        if vendor_invoice is None:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=f"Vendor invoice '{invoice_id}' does not exist",
            )
        if intent_type == INTENT_TYPE_VENDOR_INVOICE_PAY:
            editable = vendor_invoice.is_approved
        elif intent_type == INTENT_TYPE_VENDOR_INVOICE_CANCEL:
            editable = vendor_invoice.is_draft or vendor_invoice.is_approved
        else:
            editable = vendor_invoice.is_draft
        if not editable:
            return RuleResult(
                rule_name=self.name,
                status=RuleStatus.FAIL,
                message=(
                    f"Vendor invoice '{invoice_id}' cannot be modified "
                    f"(status={vendor_invoice.status.value})"
                ),
            )
        return RuleResult(
            rule_name=self.name,
            status=RuleStatus.PASS,
            message=f"Vendor invoice '{invoice_id}' is editable",
        )

    @staticmethod
    def _get(invoice_repo: object, invoice_id: str) -> VendorInvoice | None:
        """Look up a vendor invoice synchronously via InMemoryRepository internals."""
        entities = invoice_repo._repo._entities  # type: ignore[attr-defined]
        return entities.get(invoice_id)
