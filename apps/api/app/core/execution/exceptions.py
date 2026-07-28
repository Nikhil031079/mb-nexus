"""Execution framework exceptions for MB Nexus."""


class ExecutionError(Exception):
    """Base exception for execution framework errors."""


class ExecutionHandlerNotFoundError(ExecutionError):
    """No handler registered for the given intent type."""


class ExecutionHandlerConflictError(ExecutionError):
    """A handler with the same intent type is already registered."""


class ExecutionDeniedError(ExecutionError):
    """Execution rejected because the PolicyDecision was DENY."""
