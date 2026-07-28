"""Approval request repository for MB Nexus.

In-memory storage for approval requests. No business logic.
"""

from __future__ import annotations

import logging

from app.core.approval.models import ApprovalRequest, ApprovalStatus

logger = logging.getLogger(__name__)


class ApprovalRepository:
    """In-memory repository for ApprovalRequests.

    Provides create, load, update, and query operations. No business
    logic — pure data access.
    """

    def __init__(self) -> None:
        self._requests: dict[str, ApprovalRequest] = {}

    def save(self, request: ApprovalRequest) -> ApprovalRequest:
        """Create or update an approval request."""
        self._requests[request.id] = request
        logger.debug("Saved approval request '%s' (status=%s)", request.id, request.status.value)
        return request

    def get(self, request_id: str) -> ApprovalRequest | None:
        """Load an approval request by ID."""
        return self._requests.get(request_id)

    def get_by_intent_id(self, intent_id: str) -> ApprovalRequest | None:
        """Load the approval request for a given intent ID."""
        for req in self._requests.values():
            if req.intent_id == intent_id:
                return req
        return None

    def delete(self, request_id: str) -> bool:
        """Delete an approval request by ID. Returns True if deleted."""
        if request_id in self._requests:
            del self._requests[request_id]
            logger.debug("Deleted approval request '%s'", request_id)
            return True
        return False

    def list_requests(
        self,
        status: ApprovalStatus | None = None,
        created_by: str | None = None,
        limit: int = 100,
    ) -> list[ApprovalRequest]:
        """Query approval requests with optional filters."""
        results: list[ApprovalRequest] = []
        for req in self._requests.values():
            if status is not None and req.status != status:
                continue
            if created_by is not None and req.created_by != created_by:
                continue
            results.append(req)
            if len(results) >= limit:
                break
        return results

    def list_pending(self) -> list[ApprovalRequest]:
        """Return all pending approval requests."""
        return self.list_requests(status=ApprovalStatus.PENDING)

    def count(self, status: ApprovalStatus | None = None) -> int:
        """Count approval requests matching filters."""
        if status is None:
            return len(self._requests)
        return sum(1 for r in self._requests.values() if r.status == status)

    def clear(self) -> None:
        """Remove all approval requests."""
        self._requests.clear()
