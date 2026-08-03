"""Vendor invoice approval configuration.

Approval is required ONLY for the vendor invoice pay intent — paying an
invoice is the binding financial commitment, mirroring the purchase order
issue gate. No approval is required for vendor invoice create, approve,
or cancel. The chain is registered via the existing ApprovalRegistry and
processed by the existing ApprovalEngine — neither is modified.
"""

from __future__ import annotations

from app.capabilities.procurement.intents import INTENT_TYPE_VENDOR_INVOICE_PAY
from app.core.approval.chain import ApprovalChain, ApprovalLevel

VENDOR_INVOICE_PAY_APPROVAL_CHAIN = ApprovalChain(
    intent_type=INTENT_TYPE_VENDOR_INVOICE_PAY,
    levels=(
        ApprovalLevel(level=0, role="finance_manager", approval_required=True),
    ),
    description="Single finance manager approval for vendor invoice payment",
)
