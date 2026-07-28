"""Approval engine for MB Nexus.

Manages human approvals after Policy evaluation and before Execution.
Receives PolicyDecision, creates ApprovalRequest when needed, and
resumes execution when all approvals are received.
"""

from __future__ import annotations

import logging
import time

from app.core.approval.chain import ApprovalChain, ApprovalLevel
from app.core.approval.events import (
    ApprovalCompleted,
    ApprovalDelegated,
    ApprovalGranted,
    ApprovalRejected,
    ApprovalRequested,
)
from app.core.approval.exceptions import (
    ApprovalAlreadyDecidedError,
    ApprovalChainNotRegisteredError,
    ApprovalConflictError,
    ApprovalExpiredError,
    ApprovalInvalidTransitionError,
    ApprovalRequestNotFoundError,
)
from app.core.approval.models import ApprovalRequest, ApprovalStatus
from app.core.approval.registry import ApprovalRegistry
from app.core.approval.repository import ApprovalRepository
from app.core.approval.request import ApprovalDecision, ApprovalDecisionValue
from app.core.audit.service import AuditService
from app.core.events.publisher import DomainEventPublisher
from app.core.intent.models import Intent
from app.core.policy.decision import DecisionValue, PolicyDecision

logger = logging.getLogger(__name__)


class ApprovalEngine:
    """Manages human approvals between Policy and Execution.

    Flow:
    1. receive(intent, decision) is called by the pipeline.
    2. If ALLOW → return immediately (no approval needed).
    3. If DENY → raise (cannot approve a denied intent).
    4. If REQUIRES_APPROVAL → create ApprovalRequest, return it.
    5. submit_decision(request_id, decision) processes an approver's decision.
    6. When all required levels approve → return ApprovalRequest in APPROVED state.
    7. The pipeline then calls ExecutionEngine.

    The engine never executes business logic directly.

    Example usage::

        engine = ApprovalEngine(
            registry=registry,
            repository=repository,
            publisher=publisher,
            audit_service=audit,
        )
        request = await engine.receive(intent, decision)
        # ... external system calls submit_decision ...
        approved = await engine.submit_decision(request.id, decision)
    """

    def __init__(
        self,
        registry: ApprovalRegistry | None = None,
        repository: ApprovalRepository | None = None,
        publisher: DomainEventPublisher | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self._registry = registry or ApprovalRegistry()
        self._repository = repository or ApprovalRepository()
        self._publisher = publisher
        self._audit_service = audit_service or AuditService()

    @property
    def registry(self) -> ApprovalRegistry:
        return self._registry

    @property
    def repository(self) -> ApprovalRepository:
        return self._repository

    @property
    def publisher(self) -> DomainEventPublisher:
        return self._publisher

    async def receive(
        self,
        intent: Intent,
        decision: PolicyDecision,
        *,
        correlation_id: str = "",
        tenant_id: str = "",
        user_id: str = "",
        configuration: dict | None = None,
    ) -> ApprovalRequest | None:
        """Receive a PolicyDecision and handle approval routing.

        Args:
            intent: The Intent being evaluated.
            decision: The PolicyDecision from PolicyEngine.
            correlation_id: Optional correlation ID for tracing.
            tenant_id: Optional tenant context.
            user_id: Optional user context.
            configuration: Optional extra configuration.

        Returns:
            An ApprovalRequest if REQUIRES_APPROVAL, None if ALLOW.

        Raises:
            ApprovalChainNotRegisteredError: If no chain registered
                and approval is required.
            ApprovalConflictError: If an approval request for this
                intent already exists.
        """
        start = time.perf_counter()

        intent_id = getattr(intent, "intent_id", "")
        intent_type = getattr(intent, "intent_type", "")

        # ALLOW → no approval needed
        if decision.is_allowed:
            logger.debug("Decision ALLOW for intent '%s' — no approval needed", intent_id)
            return None

        # DENY → cannot approve
        if decision.is_denied:
            raise ApprovalInvalidTransitionError(
                f"Cannot create approval for denied intent '{intent_id}': {decision.explanation}"
            )

        # REQUIRES_APPROVAL → create request
        chain = self._registry.resolve(intent_type)
        if chain is None:
            raise ApprovalChainNotRegisteredError(
                f"No approval chain registered for intent type '{intent_type}'"
            )

        # Check for existing pending request
        existing = self._repository.get_by_intent_id(intent_id)
        if existing is not None and existing.is_pending:
            raise ApprovalConflictError(
                f"Approval request '{existing.id}' already pending for intent '{intent_id}'"
            )

        request_id = f"apr_{intent_id}_{int(time.time() * 1000)}"
        request = ApprovalRequest(
            id=request_id,
            intent_id=intent_id,
            status=ApprovalStatus.PENDING,
            approval_chain=chain,
            current_level=0,
            created_by=user_id,
            metadata={
                "intent_type": intent_type,
                "tenant_id": tenant_id,
                "correlation_id": correlation_id,
                "policy_explanation": decision.explanation,
            },
        )

        self._repository.save(request)

        elapsed_ms = (time.perf_counter() - start) * 1000

        self._publisher.publish(
            ApprovalRequested(
                approval_request_id=request_id,
                intent_id=intent_id,
                intent_type=intent_type,
                required_levels=chain.required_level_count,
                aggregate_type="intent",
                aggregate_id=intent_id,
                correlation_id=correlation_id,
            )
        )

        self._audit_service.record(
            action="approval.requested",
            user_id=user_id,
            resource_type="approval_request",
            resource_id=request_id,
            details={
                "intent_id": intent_id,
                "intent_type": intent_type,
                "required_levels": str(chain.required_level_count),
            },
        )

        logger.info(
            "Approval request created: id=%s intent=%s levels=%d elapsed=%.1fms",
            request_id,
            intent_id,
            chain.required_level_count,
            elapsed_ms,
        )

        return request

    async def submit_decision(
        self,
        request_id: str,
        decision: ApprovalDecision,
    ) -> ApprovalRequest:
        """Submit an approver's decision on a pending request.

        Steps:
        1. Load the request (must exist and be PENDING).
        2. Record the decision.
        3. If REJECT → reject the entire request.
        4. If APPROVE → advance to next level.
        5. If all required levels approved → mark APPROVED.
        6. If DELEGATE → record delegation (future: reassign).

        Args:
            request_id: The approval request ID.
            decision: The ApprovalDecision from the approver.

        Returns:
            The updated ApprovalRequest.

        Raises:
            ApprovalRequestNotFoundError: If the request doesn't exist.
            ApprovalAlreadyDecidedError: If the request is terminal.
            ApprovalExpiredError: If the request has expired.
        """
        request = self._repository.get(request_id)
        if request is None:
            raise ApprovalRequestNotFoundError(f"Approval request '{request_id}' not found")

        if request.is_terminal:
            raise ApprovalAlreadyDecidedError(
                f"Approval request '{request_id}' is already {request.status.value}"
            )

        if request.is_expired_now():
            request.status = ApprovalStatus.EXPIRED
            request.updated_at = decision.timestamp
            self._repository.save(request)
            raise ApprovalExpiredError(f"Approval request '{request_id}' has expired")

        intent_id = request.intent_id
        intent_type = request.metadata.get("intent_type", "")

        # Record the decision
        decision_with_level = ApprovalDecision(
            approver_id=decision.approver_id,
            decision=decision.decision,
            comment=decision.comment,
            level=request.current_level,
            timestamp=decision.timestamp,
            metadata=decision.metadata,
        )
        request.decisions.append(decision_with_level)
        request.updated_at = decision.timestamp

        if decision.is_rejected:
            # Reject the entire request
            request.status = ApprovalStatus.REJECTED
            self._repository.save(request)

            self._publisher.publish(
                ApprovalRejected(
                    approval_request_id=request_id,
                    intent_id=intent_id,
                    approver_id=decision.approver_id,
                    reason=decision.comment,
                    aggregate_type="intent",
                    aggregate_id=intent_id,
                )
            )

            self._audit_service.record(
                action="approval.rejected",
                user_id=decision.approver_id,
                resource_type="approval_request",
                resource_id=request_id,
                details={"intent_id": intent_id, "reason": decision.comment},
            )

            logger.info(
                "Approval request rejected: id=%s approver=%s",
                request_id,
                decision.approver_id,
            )

            return request

        if decision.is_delegated:
            # Record delegation — mark as pending for next level or delegate target
            self._publisher.publish(
                ApprovalDelegated(
                    approval_request_id=request_id,
                    intent_id=intent_id,
                    approver_id=decision.approver_id,
                    delegated_to=decision.comment,
                    aggregate_type="intent",
                    aggregate_id=intent_id,
                )
            )

            self._audit_service.record(
                action="approval.delegated",
                user_id=decision.approver_id,
                resource_type="approval_request",
                resource_id=request_id,
                details={
                    "intent_id": intent_id,
                    "delegated_to": decision.comment,
                },
            )

            logger.info(
                "Approval delegated: id=%s from=%s to=%s",
                request_id,
                decision.approver_id,
                decision.comment,
            )

            return request

        if decision.is_changes_requested:
            # Changes requested — still pending, but record it
            self._repository.save(request)

            self._audit_service.record(
                action="approval.changes_requested",
                user_id=decision.approver_id,
                resource_type="approval_request",
                resource_id=request_id,
                details={"intent_id": intent_id, "comment": decision.comment},
            )

            logger.info(
                "Changes requested: id=%s approver=%s",
                request_id,
                decision.approver_id,
            )

            return request

        # APPROVE — advance to next level
        self._publisher.publish(
            ApprovalGranted(
                approval_request_id=request_id,
                intent_id=intent_id,
                approver_id=decision.approver_id,
                level=request.current_level,
                aggregate_type="intent",
                aggregate_id=intent_id,
            )
        )

        self._audit_service.record(
            action="approval.granted",
            user_id=decision.approver_id,
            resource_type="approval_request",
            resource_id=request_id,
            details={
                "intent_id": intent_id,
                "level": str(request.current_level),
            },
        )

        # Check if all required levels are approved
        required_levels = request.approval_chain.required_levels
        approved_levels = {
            d.level
            for d in request.decisions
            if d.is_approved
        }

        all_approved = all(lv.level in approved_levels for lv in required_levels)

        if all_approved:
            request.status = ApprovalStatus.APPROVED
            request.current_level = request.approval_chain.level_count
            self._repository.save(request)

            self._publisher.publish(
                ApprovalCompleted(
                    approval_request_id=request_id,
                    intent_id=intent_id,
                    intent_type=intent_type,
                    total_decisions=len(request.decisions),
                    aggregate_type="intent",
                    aggregate_id=intent_id,
                )
            )

            self._audit_service.record(
                action="approval.completed",
                user_id="",
                resource_type="approval_request",
                resource_id=request_id,
                details={
                    "intent_id": intent_id,
                    "intent_type": intent_type,
                    "total_decisions": str(len(request.decisions)),
                },
            )

            logger.info(
                "Approval completed: id=%s intent=%s decisions=%d",
                request_id,
                intent_id,
                len(request.decisions),
            )
        else:
            # Advance to next level
            next_level = self._find_next_required_level(request)
            if next_level is not None:
                request.current_level = next_level.level
            self._repository.save(request)

            logger.info(
                "Approval advanced: id=%s level=%d",
                request_id,
                request.current_level,
            )

        return request

    async def cancel(self, request_id: str, user_id: str = "") -> ApprovalRequest:
        """Cancel a pending approval request.

        Args:
            request_id: The approval request ID.
            user_id: The user cancelling the request.

        Returns:
            The updated ApprovalRequest.

        Raises:
            ApprovalRequestNotFoundError: If the request doesn't exist.
            ApprovalAlreadyDecidedError: If the request is terminal.
        """
        request = self._repository.get(request_id)
        if request is None:
            raise ApprovalRequestNotFoundError(f"Approval request '{request_id}' not found")

        if request.is_terminal:
            raise ApprovalAlreadyDecidedError(
                f"Approval request '{request_id}' is already {request.status.value}"
            )

        request.status = ApprovalStatus.CANCELLED
        request.updated_at = __import__("datetime").datetime.now(__import__("datetime").UTC)
        self._repository.save(request)

        self._audit_service.record(
            action="approval.cancelled",
            user_id=user_id,
            resource_type="approval_request",
            resource_id=request_id,
            details={"intent_id": request.intent_id},
        )

        logger.info("Approval cancelled: id=%s user=%s", request_id, user_id)
        return request

    def get_request(self, request_id: str) -> ApprovalRequest | None:
        """Load an approval request by ID."""
        return self._repository.get(request_id)

    def get_request_by_intent(self, intent_id: str) -> ApprovalRequest | None:
        """Load the approval request for a given intent ID."""
        return self._repository.get_by_intent_id(intent_id)

    def list_pending(self) -> list[ApprovalRequest]:
        """Return all pending approval requests."""
        return self._repository.list_pending()

    def _find_next_required_level(self, request: ApprovalRequest) -> ApprovalLevel | None:
        """Find the next required level that hasn't been approved yet."""
        approved_levels = {
            d.level
            for d in request.decisions
            if d.is_approved
        }
        for lv in request.approval_chain.required_levels:
            if lv.level not in approved_levels:
                return lv
        return None
