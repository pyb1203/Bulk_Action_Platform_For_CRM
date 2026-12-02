from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from contextvars import ContextVar
from typing import Any, TypeVar

from sqlalchemy import ColumnElement, bindparam, delete, func, insert, select, text, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm.interfaces import ORMOption

from app.core.config import settings
from app.models.base import Base

ModelT = TypeVar("ModelT", bound=Base)

_MAX_BIND_PARAMS_PER_CHUNK = 10000

engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_pre_ping=True,
    echo=settings.DEBUG,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def init_db_connection() -> None:
    """Verify database connectivity on application startup."""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


async def close_db_connection() -> None:
    """Dispose the database engine and connection pool on shutdown or crash."""
    await engine.dispose()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create all tables on startup (for rapid dev/demo; use Alembic in production)."""
    import app.models  # noqa: F401  # ensure all models are registered on Base.metadata

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def _apply_filters(
    stmt: Any,
    model: type[ModelT],
    *where: ColumnElement[bool],
    filters: dict[str, Any] | None = None,
) -> Any:
    """Apply SQLAlchemy expressions and dict-based equality/IN filters uniformly."""
    for expr in where:
        stmt = stmt.where(expr)
    if filters:
        for field_name, value in filters.items():
            column = getattr(model, field_name, None)
            if column is None:
                raise ValueError(f"Unknown column '{field_name}' on model {model.__name__}.")
            if isinstance(value, (list, tuple, set)):
                stmt = stmt.where(column.in_(list(value)))
            elif value is None:
                stmt = stmt.where(column.is_(None))
            else:
                stmt = stmt.where(column == value)
    return stmt


class DatabaseCRUD:
    """Concurrency-safe repository providing transactional single and bulk CRUD operations.

    Uses per-operation or ContextVar-scoped AsyncSessions with ``session.begin()`` so writes
    automatically commit on success and roll back on error without sharing one global session.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session_ctx: ContextVar[AsyncSession | None] = ContextVar(
            "db_crud_active_session",
            default=None,
        )

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[AsyncSession]:
        """Group multiple CRUD calls into one atomic transaction (nested calls use savepoints)."""
        active_session = self._session_ctx.get()
        if active_session is not None:
            async with active_session.begin_nested():
                yield active_session
            return

        async with self._session_factory() as session:
            token = self._session_ctx.set(session)
            try:
                async with session.begin():
                    yield session
            finally:
                self._session_ctx.reset(token)

    @asynccontextmanager
    async def _operation_session(self, *, write: bool) -> AsyncGenerator[AsyncSession]:
        """Reuse the active ContextVar transaction session or open an isolated one."""
        active_session = self._session_ctx.get()
        if active_session is not None:
            yield active_session
            return

        async with self._session_factory() as session:
            if write:
                async with session.begin():
                    yield session
            else:
                yield session

    async def get_one(
        self,
        model: type[ModelT],
        *where: ColumnElement[bool],
        filters: dict[str, Any] | None = None,
        options: Sequence[ORMOption] | None = None,
    ) -> ModelT | None:
        """Fetch a single ORM record matching the given predicates."""
        stmt = _apply_filters(select(model), model, *where, filters=filters)
        if options:
            stmt = stmt.options(*options)
        async with self._operation_session(write=False) as session:
            return await session.scalar(stmt)

    async def get_by_id(
        self,
        model: type[ModelT],
        record_id: Any,
        *,
        options: Sequence[ORMOption] | None = None,
    ) -> ModelT | None:
        """Fetch a single ORM record by primary key."""
        async with self._operation_session(write=False) as session:
            return await session.get(model, record_id, options=options)

    async def get_many(
        self,
        model: type[ModelT],
        *where: ColumnElement[bool],
        filters: dict[str, Any] | None = None,
        order_by: Sequence[Any] | None = None,
        limit: int | None = None,
        offset: int | None = None,
        options: Sequence[ORMOption] | None = None,
    ) -> list[ModelT]:
        """Fetch multiple ORM records matching optional filters, ordering, and pagination."""
        stmt = _apply_filters(select(model), model, *where, filters=filters)
        if options:
            stmt = stmt.options(*options)
        if order_by:
            stmt = stmt.order_by(*order_by)
        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        async with self._operation_session(write=False) as session:
            result = await session.scalars(stmt)
            return list(result.all())

    async def count(
        self,
        model: type[ModelT],
        *where: ColumnElement[bool],
        filters: dict[str, Any] | None = None,
    ) -> int:
        """Count records matching optional filters."""
        stmt = _apply_filters(select(func.count()).select_from(model), model, *where, filters=filters)
        async with self._operation_session(write=False) as session:
            total = await session.scalar(stmt)
            return int(total or 0)

    async def create(self, instance: ModelT, *, refresh: bool = True) -> ModelT:
        """Persist a single ORM instance inside a transaction."""
        async with self._operation_session(write=True) as session:
            session.add(instance)
            await session.flush()
            if refresh:
                await session.refresh(instance)
            return instance

    async def create_many(
        self,
        instances: Sequence[ModelT],
        *,
        refresh: bool = False,
    ) -> list[ModelT]:
        """Persist multiple ORM instances inside one transaction."""
        items = list(instances)
        if not items:
            return []
        async with self._operation_session(write=True) as session:
            session.add_all(items)
            await session.flush()
            if refresh:
                for item in items:
                    await session.refresh(item)
            return items

    async def update_by_id(
        self,
        model: type[ModelT],
        record_id: Any,
        values: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> ModelT | None:
        """Update a single record by primary key and return the updated ORM instance."""
        update_values = {**(values or {}), **kwargs}
        if not update_values:
            raise ValueError("update_by_id requires at least one field to update.")
        pk_cols = list(model.__table__.primary_key.columns)
        if len(pk_cols) != 1:
            raise ValueError(f"update_by_id requires a single-column primary key on {model.__name__}.")
        stmt = (
            update(model)
            .where(pk_cols[0] == record_id)
            .values(**update_values)
            .returning(model)
        )
        async with self._operation_session(write=True) as session:
            return await session.scalar(stmt)

    async def bulk_insert(
        self,
        model: type[ModelT],
        mappings: Sequence[dict[str, Any]],
        *,
        returning_cols: Sequence[Any] | None = None,
    ) -> list[Any] | int:
        """Bulk insert dictionaries using SQLAlchemy Core INSERT."""
        rows = list(mappings)
        if not rows:
            return [] if returning_cols else 0
        async with self._operation_session(write=True) as session:
            if returning_cols:
                stmt = insert(model).values(rows).returning(*returning_cols)
                result = await session.execute(stmt)
                return list(result.all())
            result = await session.execute(insert(model), rows)
            return int(result.rowcount if result.rowcount is not None and result.rowcount >= 0 else len(rows))

    async def bulk_update(
        self,
        model: type[ModelT],
        *,
        values: dict[str, Any] | None = None,
        where: Sequence[ColumnElement[bool]] = (),
        filters: dict[str, Any] | None = None,
        mappings: Sequence[dict[str, Any]] | None = None,
        key_columns: Sequence[str] = ("id",),
        allow_unfiltered: bool = False,
    ) -> int:
        """Perform a filter-based or mappings-based bulk update inside a transaction."""
        if mappings is not None and (values is not None or where or filters):
            raise ValueError("Provide either 'mappings' or 'values' with filters, not both.")

        if mappings is not None:
            rows = list(mappings)
            if not rows:
                return 0
            if not key_columns:
                raise ValueError("key_columns cannot be empty for mappings-based bulk_update.")

            for row in rows:
                missing_keys = [k for k in key_columns if k not in row]
                if missing_keys:
                    raise ValueError(f"Mapping row is missing key column(s): {missing_keys}")
                if len(row) <= len(key_columns):
                    raise ValueError("Each mapping row must include at least one column to update.")

            pk_names = tuple(col.key for col in model.__table__.primary_key.columns)
            async with self._operation_session(write=True) as session:
                if tuple(key_columns) == pk_names:
                    result = await session.execute(update(model), rows)
                    return int(result.rowcount if result.rowcount is not None and result.rowcount >= 0 else len(rows))

                stmt = update(model)
                for key_col in key_columns:
                    col = getattr(model, key_col, None)
                    if col is None:
                        raise ValueError(f"Unknown key column '{key_col}' on model {model.__name__}.")
                    stmt = stmt.where(col == bindparam(f"_key_{key_col}"))

                bound_rows = [
                    {
                        **(
                            {f"_key_{k}": row[k] for k in key_columns}
                        ),
                        **{col_k: col_v for col_k, col_v in row.items() if col_k not in key_columns},
                    }
                    for row in rows
                ]
                result = await session.execute(stmt, bound_rows)
                return int(result.rowcount if result.rowcount is not None and result.rowcount >= 0 else len(rows))

        if not values:
            raise ValueError("bulk_update requires 'values' (filter-based) or 'mappings'.")
        if not where and not filters and not allow_unfiltered:
            raise ValueError(
                "Filter-based bulk_update requires at least one predicate unless allow_unfiltered=True."
            )

        stmt = _apply_filters(update(model), model, *where, filters=filters).values(**values)
        async with self._operation_session(write=True) as session:
            result = await session.execute(stmt)
            return int(result.rowcount or 0)

    async def delete_by_id(self, model: type[ModelT], record_id: Any) -> bool:
        """Delete a single record by primary key."""
        pk_cols = list(model.__table__.primary_key.columns)
        if len(pk_cols) != 1:
            raise ValueError(f"delete_by_id requires a single-column primary key on {model.__name__}.")
        stmt = delete(model).where(pk_cols[0] == record_id)
        async with self._operation_session(write=True) as session:
            result = await session.execute(stmt)
            return (result.rowcount or 0) > 0

    async def bulk_delete(
        self,
        model: type[ModelT],
        *,
        where: Sequence[ColumnElement[bool]] = (),
        filters: dict[str, Any] | None = None,
        mappings: Sequence[dict[str, Any]] | None = None,
        key_columns: Sequence[str] = ("id",),
        allow_unfiltered: bool = False,
    ) -> int:
        """Perform a filter-based or mappings-based bulk delete inside a transaction."""
        if mappings is not None and (where or filters):
            raise ValueError("Provide either 'mappings' or filter/where predicates, not both.")

        if mappings is not None:
            rows = list(mappings)
            if not rows:
                return 0
            if not key_columns:
                raise ValueError("key_columns cannot be empty for mappings-based bulk_delete.")

            cols = []
            for key_col in key_columns:
                col = getattr(model, key_col, None)
                if col is None:
                    raise ValueError(f"Unknown key column '{key_col}' on model {model.__name__}.")
                cols.append(col)

            for row in rows:
                missing_keys = [k for k in key_columns if k not in row]
                if missing_keys:
                    raise ValueError(f"Mapping row is missing key column(s): {missing_keys}")
                if any(row[k] is None for k in key_columns):
                    raise ValueError("Mapping key column values cannot be None for bulk_delete.")

            chunk_size = max(1, _MAX_BIND_PARAMS_PER_CHUNK // len(key_columns))
            total_deleted = 0
            async with self._operation_session(write=True) as session:
                if len(key_columns) == 1:
                    key_name = key_columns[0]
                    unique_keys = list(dict.fromkeys(row[key_name] for row in rows))
                    for i in range(0, len(unique_keys), chunk_size):
                        chunk = unique_keys[i : i + chunk_size]
                        stmt = delete(model).where(cols[0].in_(chunk))
                        result = await session.execute(stmt)
                        total_deleted += int(result.rowcount or 0)
                else:
                    unique_tuples = list(
                        dict.fromkeys(tuple(row[k] for k in key_columns) for row in rows)
                    )
                    key_tuple_expr = tuple_(*cols)
                    for i in range(0, len(unique_tuples), chunk_size):
                        chunk = unique_tuples[i : i + chunk_size]
                        stmt = delete(model).where(key_tuple_expr.in_(chunk))
                        result = await session.execute(stmt)
                        total_deleted += int(result.rowcount or 0)
            return total_deleted

        if not where and not filters and not allow_unfiltered:
            raise ValueError(
                "Filter-based bulk_delete requires at least one predicate unless allow_unfiltered=True."
            )

        stmt = _apply_filters(delete(model), model, *where, filters=filters)
        async with self._operation_session(write=True) as session:
            result = await session.execute(stmt)
            return int(result.rowcount or 0)


db_crud = DatabaseCRUD(AsyncSessionLocal)
