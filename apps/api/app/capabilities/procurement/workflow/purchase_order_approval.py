"""Purchase order approval configuration.

Approval is required ONLY for the purchase order issue intent — issuing a
purchase order to a supplier is the binding commitment, mirroring the RFQ
award gate. No approval is required for purchase order create, cancel, or
close. The chain is registered via the existing ApprovalRegistry and
processed by the existing ApprovalEngine — neither is modified.
"""

from __future__ import annotations

from app.capabilities.procurement.intents import INTENT_TYPE_PURCHASE_ORDER_ISSUE
from app.core.approval.chain import ApprovalChain, ApprovalLevel

PO_ISSUE_APPROVAL_CHAIN = ApprovalChain(
    intent_type=INTENT_TYPE_PURCHASE_ORDER_ISSUE,
    levels=(
        ApprovalLevel(level=0, role="procurement_manager", approval_required=True),
    ),
    description="Single procurement manager approval for purchase order issue",
)
