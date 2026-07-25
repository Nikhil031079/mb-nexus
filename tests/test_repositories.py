"""Tests for Repository Framework."""

from __future__ import annotations

import pytest

from app.core.repositories.base import (
    AggregateRoot,
    DomainEvent,
    Entity,
    InMemoryRepository,
    PageRequest,
    PageResult,
    Specification,
    ValueObject,
)


class TestEntity:
    def test_equality_by_id(self) -> None:
        e1 = Entity(id="123")
        e2 = Entity(id="123")
        assert e1 == e2

    def test_inequality(self) -> None:
        e1 = Entity(id="123")
        e2 = Entity(id="456")
        assert e1 != e2

    def test_hash(self) -> None:
        e1 = Entity(id="123")
        e2 = Entity(id="123")
        assert hash(e1) == hash(e2)

    def test_default_id(self) -> None:
        e = Entity()
        assert e.id
        assert e.created_at
        assert e.updated_at


class TestAggregateRoot:
    def test_domain_events(self) -> None:
        agg = AggregateRoot(id="1")
        event = DomainEvent(event_type="test", entity_id="1")
        agg.add_event(event)
        assert len(agg.domain_events) == 1
        events = agg.clear_events()
        assert len(events) == 1
        assert len(agg.domain_events) == 0


class TestValueObject:
    def test_frozen(self) -> None:
        vo = ValueObject()
        assert vo == vo


class ConcreteSpec(Specification):
    def __init__(self, min_id: int = 0) -> None:
        self._min_id = min_id

    def is_satisfied_by(self, entity: Entity) -> bool:
        return int(entity.id) >= self._min_id


class TestSpecification:
    def test_and(self) -> None:
        s1 = ConcreteSpec(5)
        s2 = ConcreteSpec(10)
        combined = s1.and_spec(s2)
        assert combined.is_satisfied_by(Entity(id="15"))
        assert not combined.is_satisfied_by(Entity(id="7"))

    def test_or(self) -> None:
        s1 = ConcreteSpec(10)
        s2 = ConcreteSpec(20)
        combined = s1.or_spec(s2)
        assert combined.is_satisfied_by(Entity(id="15"))
        assert not combined.is_satisfied_by(Entity(id="5"))

    def test_not(self) -> None:
        s = ConcreteSpec(10)
        negated = s.not_spec()
        assert negated.is_satisfied_by(Entity(id="5"))
        assert not negated.is_satisfied_by(Entity(id="15"))


class TestPageRequest:
    def test_offset(self) -> None:
        p = PageRequest(page=3, page_size=10)
        assert p.offset == 20
        assert p.limit == 10


class TestPageResult:
    def test_total_pages(self) -> None:
        r = PageResult(items=(), total_count=25, page=1, page_size=10)
        assert r.total_pages == 3

    def test_has_next(self) -> None:
        r = PageResult(items=(), total_count=25, page=1, page_size=10)
        assert r.has_next

    def test_has_previous(self) -> None:
        r = PageResult(items=(), total_count=25, page=2, page_size=10)
        assert r.has_previous
        r2 = PageResult(items=(), total_count=25, page=1, page_size=10)
        assert not r2.has_previous


class TestInMemoryRepository:
    @pytest.mark.asyncio
    async def test_add_and_get(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        entity = Entity(id="1")
        await repo.add(entity)
        found = await repo.get_by_id("1")
        assert found is not None
        assert found.id == "1"

    @pytest.mark.asyncio
    async def test_get_nonexistent(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        assert await repo.get_by_id("nope") is None

    @pytest.mark.asyncio
    async def test_update(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        entity = Entity(id="1")
        await repo.add(entity)
        entity.updated_at = entity.updated_at.replace(year=2030)
        await repo.update(entity)
        found = await repo.get_by_id("1")
        assert found is not None

    @pytest.mark.asyncio
    async def test_delete(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        await repo.add(Entity(id="1"))
        assert await repo.delete("1")
        assert await repo.get_by_id("1") is None

    @pytest.mark.asyncio
    async def test_delete_nonexistent(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        assert not await repo.delete("nope")

    @pytest.mark.asyncio
    async def test_exists(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        await repo.add(Entity(id="1"))
        assert await repo.exists("1")
        assert not await repo.exists("2")

    @pytest.mark.asyncio
    async def test_count(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        await repo.add(Entity(id="1"))
        await repo.add(Entity(id="2"))
        assert await repo.count() == 2

    @pytest.mark.asyncio
    async def test_list_with_pagination(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        for i in range(5):
            await repo.add(Entity(id=str(i)))
        result = await repo.list(page=PageRequest(page=2, page_size=2))
        assert len(result.items) == 2
        assert result.total_count == 5
        assert result.has_next

    @pytest.mark.asyncio
    async def test_list_with_specification(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        await repo.add(Entity(id="5"))
        await repo.add(Entity(id="15"))
        await repo.add(Entity(id="25"))
        result = await repo.list(specification=ConcreteSpec(10))
        assert len(result.items) == 2

    @pytest.mark.asyncio
    async def test_get_by_id_required(self) -> None:
        repo: InMemoryRepository[Entity] = InMemoryRepository()
        await repo.add(Entity(id="1"))
        entity = await repo.get_by_id_required("1")
        assert entity.id == "1"
        from app.core.exceptions import NotFoundError
        with pytest.raises(NotFoundError):
            await repo.get_by_id_required("nope")
