"""Repository Framework for MB Nexus.

Base domain model classes and generic repository interfaces.
No business entities are created here — only reusable abstractions.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Generic, TypeVar

from app.core.exceptions import NotFoundError

T = TypeVar("T", bound="Entity")


@dataclass
class Entity:
    """Base class for all domain entities.

    Provides identity, timestamps, and equality by ID.
    """

    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Entity):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


@dataclass
class AggregateRoot(Entity):
    """Base class for aggregate roots.

    Aggregate roots are the entry points for modifying domain state.
    They collect domain events that are dispatched after persistence.
    """

    _domain_events: list[DomainEvent] = field(default_factory=list, repr=False)

    def add_event(self, event: DomainEvent) -> None:
        """Record a domain event."""
        self._domain_events.append(event)

    def clear_events(self) -> list[DomainEvent]:
        """Clear and return recorded domain events."""
        events = list(self._domain_events)
        self._domain_events.clear()
        return events

    @property
    def domain_events(self) -> list[DomainEvent]:
        return list(self._domain_events)


@dataclass(frozen=True)
class ValueObject:
    """Base class for value objects.

    Value objects are immutable and compared by their attributes.
    """


@dataclass(frozen=True)
class DomainEvent:
    """A domain event that occurred on an entity."""

    event_type: str = ""
    entity_type: str = ""
    entity_id: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PageRequest:
    """Pagination request parameters."""

    page: int = 1
    page_size: int = 20
    sort_by: str = ""
    sort_desc: bool = False

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


@dataclass(frozen=True)
class PageResult(Generic[T]):
    """Paginated result set."""

    items: tuple[T, ...] = ()
    total_count: int = 0
    page: int = 1
    page_size: int = 20

    @property
    def total_pages(self) -> int:
        if self.page_size <= 0:
            return 0
        return -(-self.total_count // self.page_size)

    @property
    def has_next(self) -> bool:
        return self.page < self.total_pages

    @property
    def has_previous(self) -> bool:
        return self.page > 1


class Specification(ABC):
    """Base class for query specifications.

    Specifications encapsulate query logic as reusable, composable objects.
    """

    @abstractmethod
    def is_satisfied_by(self, entity: Entity) -> bool:
        """Check if an entity satisfies this specification."""

    def and_spec(self, other: Specification) -> AndSpecification:
        return AndSpecification(self, other)

    def or_spec(self, other: Specification) -> OrSpecification:
        return OrSpecification(self, other)

    def not_spec(self) -> NotSpecification:
        return NotSpecification(self)


class AndSpecification(Specification):
    """Combines two specifications with AND logic."""

    def __init__(self, left: Specification, right: Specification) -> None:
        self._left = left
        self._right = right

    def is_satisfied_by(self, entity: Entity) -> bool:
        return self._left.is_satisfied_by(entity) and self._right.is_satisfied_by(entity)


class OrSpecification(Specification):
    """Combines two specifications with OR logic."""

    def __init__(self, left: Specification, right: Specification) -> None:
        self._left = left
        self._right = right

    def is_satisfied_by(self, entity: Entity) -> bool:
        return self._left.is_satisfied_by(entity) or self._right.is_satisfied_by(entity)


class NotSpecification(Specification):
    """Negates a specification."""

    def __init__(self, spec: Specification) -> None:
        self._spec = spec

    def is_satisfied_by(self, entity: Entity) -> bool:
        return not self._spec.is_satisfied_by(entity)


class Repository(ABC, Generic[T]):
    """Generic repository interface.

    All repositories implement this interface for CRUD operations,
    pagination, and specification-based queries.
    """

    @abstractmethod
    async def get_by_id(self, entity_id: str) -> T | None:
        """Get an entity by ID."""

    @abstractmethod
    async def add(self, entity: T) -> T:
        """Add a new entity."""

    @abstractmethod
    async def update(self, entity: T) -> T:
        """Update an existing entity."""

    @abstractmethod
    async def delete(self, entity_id: str) -> bool:
        """Delete an entity by ID.

        Returns:
            True if the entity was deleted, False if not found.
        """

    @abstractmethod
    async def list(
        self,
        page: PageRequest | None = None,
        specification: Specification | None = None,
    ) -> PageResult[T]:
        """List entities with optional pagination and filtering."""

    @abstractmethod
    async def count(self, specification: Specification | None = None) -> int:
        """Count entities matching a specification."""

    @abstractmethod
    async def exists(self, entity_id: str) -> bool:
        """Check if an entity exists."""

    async def get_by_id_required(self, entity_id: str) -> T:
        """Get an entity by ID, raising NotFoundError if not found."""
        entity = await self.get_by_id(entity_id)
        if entity is None:
            raise NotFoundError(f"Entity '{entity_id}' not found")
        return entity


class InMemoryRepository(Repository[T]):
    """In-memory repository implementation for testing.

    Stores entities in a dictionary. No database required.
    """

    def __init__(self, entity_cls: type[T] | None = None) -> None:
        self._entities: dict[str, T] = {}
        self._entity_cls = entity_cls

    async def get_by_id(self, entity_id: str) -> T | None:
        return self._entities.get(entity_id)

    async def add(self, entity: T) -> T:
        self._entities[entity.id] = entity
        return entity

    async def update(self, entity: T) -> T:
        self._entities[entity.id] = entity
        return entity

    async def delete(self, entity_id: str) -> bool:
        if entity_id in self._entities:
            del self._entities[entity_id]
            return True
        return False

    async def list(
        self,
        page: PageRequest | None = None,
        specification: Specification | None = None,
    ) -> PageResult[T]:
        items = list(self._entities.values())
        if specification is not None:
            items = [e for e in items if specification.is_satisfied_by(e)]
        total = len(items)
        if page is not None:
            items = items[page.offset: page.offset + page.limit]
        return PageResult(
            items=tuple(items),
            total_count=total,
            page=page.page if page else 1,
            page_size=page.page_size if page else 20,
        )

    async def count(self, specification: Specification | None = None) -> int:
        if specification is None:
            return len(self._entities)
        return sum(1 for e in self._entities.values() if specification.is_satisfied_by(e))

    async def exists(self, entity_id: str) -> bool:
        return entity_id in self._entities
