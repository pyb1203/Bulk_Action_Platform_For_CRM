import taskiq_fastapi
from taskiq import TaskiqScheduler
from taskiq.schedule_sources import LabelScheduleSource
from taskiq_pg.asyncpg import AsyncpgBroker, AsyncpgResultBackend, AsyncpgScheduleSource

from app.core.config import settings


def get_asyncpg_dsn() -> str:
    """Strip SQLAlchemy's '+asyncpg' dialect suffix for raw asyncpg / taskiq-postgres DSNs."""
    dsn = settings.DATABASE_URL
    if "+asyncpg://" in dsn:
        return dsn.replace("+asyncpg://", "://", 1)
    return dsn


ASYNCPG_DSN = get_asyncpg_dsn()

result_backend = AsyncpgResultBackend(dsn=ASYNCPG_DSN, min_size=1, max_size=3)
broker = AsyncpgBroker(dsn=ASYNCPG_DSN).with_result_backend(result_backend)

schedule_source = AsyncpgScheduleSource(dsn=ASYNCPG_DSN)

scheduler = TaskiqScheduler(
    broker=broker,
    sources=[
        LabelScheduleSource(broker),
        schedule_source,
    ],
)

taskiq_fastapi.init(broker, "app.main:app")
