"""RFQ approval configuration.

Approval is required ONLY for the RFQ award intent. No approval is
required for RFQ create, issue, or supplier quotation submission. The
chain is registered via the existing ApprovalRegistry and processed by
the existing ApprovalEngine — neither is modified.
"""

from __future__ import annotations

from app.capabilities.procurement.intents import INTENT_TYPE_RFQ_AWARD
from app.core.approval.chain import ApprovalChain, ApprovalLevel

RFQ_AWARD_APPROVAL_CHAIN = ApprovalChain(
    intent_type=INTENT_TYPE_RFQ_AWARD,
    levels=(
        ApprovalLevel(level=0, role="procurement_manager", approval_required=True),
    ),
    description="Single procurement manager approval for RFQ award",
)
