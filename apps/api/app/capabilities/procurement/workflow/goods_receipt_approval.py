"""Goods receipt approval configuration.

Approval is required ONLY for the goods receipt receive intent — moving
goods into stock is the binding commitment, mirroring the purchase order
issue gate. No approval is required for goods receipt create, complete,
or cancel. The chain is registered via the existing ApprovalRegistry and
processed by the existing ApprovalEngine — neither is modified.
"""

from __future__ import annotations

from app.capabilities.procurement.intents import INTENT_TYPE_GOODS_RECEIPT_RECEIVE
from app.core.approval.chain import ApprovalChain, ApprovalLevel

GRN_RECEIVE_APPROVAL_CHAIN = ApprovalChain(
    intent_type=INTENT_TYPE_GOODS_RECEIPT_RECEIVE,
    levels=(
        ApprovalLevel(level=0, role="warehouse_manager", approval_required=True),
    ),
    description="Single warehouse manager approval for goods receipt receiving",
)
