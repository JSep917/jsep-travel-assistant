"""持久化装配。"""

from services.database.events import ThreadEventRepository
from services.database.threads import ThreadRepository
from app.core.db import create_pool, init_schema
from services.database.memory import (
    MemoryThreadEventRepository,
    MemoryThreadRepository,
)
from app.core.logging import get_logger
from dataclasses import dataclass
from typing import Any


logger = get_logger("app.persistence")


@dataclass
class Persistence:
    checkpointer: Any
    store: Any
    thread_repo: Any
    event_repo: Any
    pool: Any = None


async def create_persistence(backend: str, postgresql_url: str = "") -> Persistence:
    if backend == "memory":
        return _create_memory()

    return await _create_postgresql(postgresql_url)


def _create_memory() -> Persistence:
    try:
        from langgraph.checkpoint.memory import InMemorySaver as CheckpointSaver
    except ImportError:
        from langgraph.checkpoint.memory import MemorySaver as CheckpointSaver

    from langgraph.store.memory import InMemoryStore

    logger.info("使用内存后端：重启后会话与执行记录会清空")

    return Persistence(
        checkpointer=CheckpointSaver(),
        store=InMemoryStore(),
        thread_repo=MemoryThreadRepository(),
        event_repo=MemoryThreadEventRepository(),
    )


async def _create_postgresql(url: str) -> Persistence:
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from langgraph.store.postgres.aio import AsyncPostgresStore

    pool = await create_pool(url)
    await init_schema(pool)

    checkpointer = AsyncPostgresSaver(pool)
    await checkpointer.setup()
    logger.info("checkpointer 表已就绪")

    store = AsyncPostgresStore(pool)
    await store.setup()
    logger.info("store 表已就绪")

    return Persistence(
        checkpointer=checkpointer,
        store=store,
        thread_repo=ThreadRepository(pool),
        event_repo=ThreadEventRepository(pool),
        pool=pool,
    )


async def close_persistence(persistence: Persistence) -> None:
    if persistence.pool is None:
        return

    await persistence.pool.close()
