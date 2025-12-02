from __future__ import annotations
import logging
from typing import TypeVar, Generic, Optional, List, Dict, Any, Type, Tuple, Iterable, Sequence
from uuid import UUID
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from sqlalchemy import select, update, delete, func, and_, or_, exists
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload
from sqlalchemy.sql import Select
from sqlalchemy.sql.elements import ColumnElement  # ✅ correct import

from core_platform.utils.search import build_tokenized_search

T = TypeVar("T")

def _utcnow():
    return datetime.now(timezone.utc)

class BaseRepository(Generic[T]):
    """Enhanced base repository with common async DB operations."""

    def __init__(self, model: Type[T], session: AsyncSession):
        self.model = model
        self.session = session
        self._model_name = model.__name__ if hasattr(model, '__name__') else str(model)
        self.logger = logging.getLogger(f"{__name__}.{self._model_name}")

    # ========= Transactions =========

    @asynccontextmanager
    async def transaction(self):
        """Begin a transaction and rollback on error."""
        try:
            # Check if a transaction is already active
            if self.session.in_transaction():
                # Use existing transaction
                yield self.session
            else:
                # Start new transaction
                async with self.session.begin():
                    yield self.session
        except Exception as e:
            self.logger.error(f"Transaction failed for {self._model_name}: {e}")
            if self.session.in_transaction():
                await self.session.rollback()
            raise

    async def commit(self) -> None:
        await self.session.commit()

    async def rollback(self) -> None:
        await self.session.rollback()

    async def flush(self) -> None:
        await self.session.flush()

    # ========= Helpers =========

    def _has_attr(self, name: str) -> bool:
        return hasattr(self.model, name)

    def _col(self, name: str):
        if not self._has_attr(name):
            raise ValueError(f"Unknown column '{name}' on {self.model.__name__}")
        return getattr(self.model, name)

    def _apply_soft_delete_filter(self, stmt: Select) -> Select:
        # Exclude soft-deleted rows if model has deleted_at
        if self._has_attr("deleted_at"):
            stmt = stmt.where(getattr(self.model, "deleted_at").is_(None))
        return stmt

    # ========= Create =========

    async def create(self, **kwargs) -> T:
        entity = self.model(**kwargs)
        self.session.add(entity)
        await self.flush()
        return entity

    async def create_entity(self, entity: T) -> T:
        """Create using a pre-constructed entity object."""
        self.session.add(entity)
        await self.flush()
        return entity

    async def create_from_dict(self, data: Dict[str, Any]) -> T:
        return await self.create(**data)

    async def bulk_create(self, entities_data: Sequence[Dict[str, Any]], batch_size: int = 1000) -> List[T]:
        """Create multiple entities with optional batching for large datasets."""
        if not entities_data:
            return []

        all_entities = []
        for i in range(0, len(entities_data), batch_size):
            batch = entities_data[i:i + batch_size]
            entities = [self.model(**data) for data in batch]
            self.session.add_all(entities)
            await self.flush()
            all_entities.extend(entities)

        return all_entities

    # ========= Read =========

    async def get_by_id(self, id: UUID, load_relationships: Optional[List[str]] = None) -> Optional[T]:
        stmt = select(self.model).where(self._col("id") == id)
        stmt = self._apply_soft_delete_filter(stmt)
        if load_relationships:
            for rel in load_relationships:
                if not self._has_attr(rel):
                    raise ValueError(f"Unknown relationship '{rel}'")
                stmt = stmt.options(selectinload(getattr(self.model, rel)))
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_many_by_ids(self, ids: Iterable[UUID], load_relationships: Optional[List[str]] = None) -> List[T]:
        ids_list = list(ids)
        if not ids_list:  # ✅ avoid "IN ()"
            return []
        stmt = select(self.model).where(self._col("id").in_(ids_list))
        stmt = self._apply_soft_delete_filter(stmt)
        if load_relationships:
            for rel in load_relationships:
                if not self._has_attr(rel):
                    raise ValueError(f"Unknown relationship '{rel}'")
                stmt = stmt.options(selectinload(getattr(self.model, rel)))
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def exists_by_id(self, id: UUID, include_deleted: bool = False) -> bool:
        """Check if entity exists, optionally including soft-deleted records."""
        stmt = select(exists().where(self._col("id") == id))
        if not include_deleted and self._has_attr("deleted_at"):
            stmt = select(exists().where(
                and_(
                    self._col("id") == id,
                    self._col("deleted_at").is_(None)
                )
            ))
        res = await self.session.execute(stmt)
        return bool(res.scalar_one())

    async def find_one(self, **filters) -> Optional[T]:
        stmt = select(self.model)
        stmt = self._apply_soft_delete_filter(stmt)
        for key, value in filters.items():
            stmt = stmt.where(self._col(key) == value)
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def find_many(
        self,
        filters: Optional[Dict[str, Any]] = None,
        offset: int = 0,
        limit: int = 100,
        order_by: Optional[Sequence[str]] = None,
        load_relationships: Optional[List[str]] = None,
        joined: bool = False,
    ) -> List[T]:
        """
        Find items by equality filters.
        order_by: list like ["name", "-created_at"] (leading '-' means DESC).
        """
        stmt: Select = select(self.model)
        stmt = self._apply_soft_delete_filter(stmt)

        # Filters (eq only here—use find_advanced for richer ops)
        if filters:
            for key, value in filters.items():
                if value is not None:
                    stmt = stmt.where(self._col(key) == value)

        # Eager loading
        if load_relationships:
            for rel in load_relationships:
                if not self._has_attr(rel):
                    raise ValueError(f"Unknown relationship '{rel}'")
                loader = joinedload if joined else selectinload
                stmt = stmt.options(loader(getattr(self.model, rel)))

        # Ordering
        if order_by:
            order_clauses = []
            for key in order_by:
                desc = key.startswith("-")
                colname = key[1:] if desc else key
                col = self._col(colname)
                order_clauses.append(col.desc() if desc else col.asc())
            stmt = stmt.order_by(*order_clauses)

        stmt = stmt.offset(max(offset, 0)).limit(max(limit, 0))
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def find_all(
        self,
        offset: int = 0,
        limit: int = 1000,
        load_relationships: Optional[List[str]] = None
    ) -> List[T]:
        return await self.find_many(offset=offset, limit=limit, load_relationships=load_relationships)

    async def count(self, **filters) -> int:
        """Count entities with optional filters. Uses COUNT(*) for better performance."""
        stmt = select(func.count()).select_from(self.model)
        stmt = self._apply_soft_delete_filter(stmt)
        for key, value in filters.items():
            if value is not None:
                stmt = stmt.where(self._col(key) == value)
        res = await self.session.execute(stmt)
        return int(res.scalar_one() or 0)

    # ========= Update =========

    async def update_by_id(self, id: UUID, **kwargs) -> Optional[T]:
        entity = await self.get_by_id(id)
        if not entity:
            return None

        # Extract audit fields from kwargs if provided
        current_user_id = kwargs.pop('current_user_id', None)

        for key, value in kwargs.items():
            if not self._has_attr(key):
                continue  # or raise ValueError to be stricter
            setattr(entity, key, value)

        # Set audit fields
        if self._has_attr("updated_at"):
            setattr(entity, "updated_at", _utcnow())
        if self._has_attr("updated_by") and current_user_id:
            setattr(entity, "updated_by", current_user_id)

        await self.flush()
        return entity

    async def update_many(self, filters: Dict[str, Any], updates: Dict[str, Any]) -> int:
        stmt = update(self.model)
        # exclude soft-deleted by default
        if self._has_attr("deleted_at"):
            stmt = stmt.where(getattr(self.model, "deleted_at").is_(None))
        for key, value in filters.items():
            stmt = stmt.where(self._col(key) == value)
        if self._has_attr("updated_at"):
            updates = {**updates, "updated_at": _utcnow()}
        result = await self.session.execute(stmt.values(**updates))
        await self.flush()
        return int(result.rowcount or 0)

    # ========= Delete =========

    async def delete_by_id(self, id: UUID, soft: bool = True, current_user_id: Optional[UUID] = None) -> bool:
        if soft and self._has_attr("deleted_at"):
            entity = await self.get_by_id(id)
            if not entity:
                return False
            setattr(entity, "deleted_at", _utcnow())
            if self._has_attr("updated_at"):
                setattr(entity, "updated_at", _utcnow())
            # Set deleted_by if the field exists and user ID is provided
            if self._has_attr("deleted_by") and current_user_id:
                setattr(entity, "deleted_by", current_user_id)
            if self._has_attr("updated_by") and current_user_id:
                setattr(entity, "updated_by", current_user_id)
            await self.flush()
            return True
        else:
            stmt = delete(self.model).where(self._col("id") == id)
            result = await self.session.execute(stmt)
            await self.flush()
            return bool(result.rowcount)

    async def delete_many(self, filters: Dict[str, Any], soft: bool = True) -> int:
        if soft and self._has_attr("deleted_at"):
            updates = {"deleted_at": _utcnow()}
            if self._has_attr("updated_at"):
                updates["updated_at"] = _utcnow()
            return await self.update_many(filters, updates)
        else:
            stmt = delete(self.model)
            for key, value in filters.items():
                stmt = stmt.where(self._col(key) == value)
            result = await self.session.execute(stmt)
            await self.flush()
            return int(result.rowcount or 0)

    # ========= Advanced =========

    async def find_with_pagination(
        self,
        page: int = 1,
        page_size: int = 20,
        filters: Optional[Dict[str, Any]] = None,
        search: Optional[str] = None,
        search_fields: Optional[List[str]] = None,
        order_by: Optional[Sequence[str]] = None,
    ) -> Tuple[List[T], int, int]:
        """
        Returns (items, total, pages)
        - order_by supports ["field", "-created_at"]
        - search applies ILIKE across provided search_fields
        """
        page = max(1, page)
        page_size = max(1, page_size)

        base: Select = select(self.model)
        base = self._apply_soft_delete_filter(base)

        # Filters
        conditions: List[ColumnElement[bool]] = []
        if filters:
            for key, value in filters.items():
                if value is not None:
                    conditions.append(self._col(key) == value)

        # Search - tokenized multi-word search
        if search and search_fields:
            columns = [self._col(field) for field in search_fields if self._has_attr(field)]
            if columns:
                search_filter = build_tokenized_search(
                    search_term=search,
                    columns=columns,
                    match_all=True
                )
                if search_filter is not None:
                    conditions.append(search_filter)

        # Count
        count_stmt = select(func.count(self._col("id")))
        count_stmt = self._apply_soft_delete_filter(count_stmt)  # ✅ keep totals consistent
        if conditions:
            base = base.where(and_(*conditions))
            count_stmt = count_stmt.where(and_(*conditions))

        # Order
        if order_by:
            order_clauses = []
            for key in order_by:
                desc = key.startswith("-")
                colname = key[1:] if desc else key
                col = self._col(colname)
                order_clauses.append(col.desc() if desc else col.asc())
            base = base.order_by(*order_clauses)

        # Page
        base = base.offset((page - 1) * page_size).limit(page_size)

        res_items = await self.session.execute(base)
        items = list(res_items.scalars().all())

        res_total = await self.session.execute(count_stmt)
        total = int(res_total.scalar_one() or 0)
        pages = (total + page_size - 1) // page_size

        return items, total, pages

    async def upsert(self, conflict_keys: List[str], **kwargs) -> T:
        """Insert or update based on conflict keys (requires PostgreSQL)."""
        from sqlalchemy.dialects.postgresql import insert

        stmt = insert(self.model).values(**kwargs)
        conflict_cols = [self._col(key) for key in conflict_keys]

        # Update all non-conflict columns on conflict
        update_dict = {k: v for k, v in kwargs.items() if k not in conflict_keys}
        if self._has_attr("updated_at"):
            update_dict["updated_at"] = _utcnow()

        stmt = stmt.on_conflict_do_update(
            index_elements=conflict_cols,
            set_=update_dict
        ).returning(self.model)

        result = await self.session.execute(stmt)
        await self.flush()
        return result.scalar_one()

    async def find_or_create(self, defaults: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[T, bool]:
        """Find entity by kwargs or create with defaults. Returns (entity, created)."""
        entity = await self.find_one(**kwargs)
        if entity:
            return entity, False

        create_data = {**kwargs, **(defaults or {})}
        entity = await self.create(**create_data)
        return entity, True

    async def refresh(self, entity: T) -> T:
        """Refresh entity from database."""
        await self.session.refresh(entity)
        return entity
    
    async def restore(self, id: UUID) -> Optional[T]:
        """
        Restore a soft-deleted entity.
        
        Args:
            id: Entity ID to restore
            
        Returns:
            Restored entity or None if not found or not soft-deleted
        """
        if not self._has_attr("deleted_at"):
            self.logger.warning(f"{self._model_name} does not support soft delete")
            return None
        
        # Get the entity including soft-deleted
        stmt = select(self.model).where(self._col("id") == id)
        # Don't apply soft delete filter here - we want deleted items
        res = await self.session.execute(stmt)
        entity = res.scalar_one_or_none()
        
        if not entity:
            self.logger.debug(f"{self._model_name} {id} not found")
            return None
        
        if getattr(entity, "deleted_at") is None:
            self.logger.debug(f"{self._model_name} {id} is not deleted")
            return None
        
        # Restore the entity
        setattr(entity, "deleted_at", None)
        if self._has_attr("updated_at"):
            setattr(entity, "updated_at", _utcnow())
        
        await self.flush()
        self.logger.info(f"Restored {self._model_name} {id}")
        return entity
