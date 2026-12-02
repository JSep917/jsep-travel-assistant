"""数据库连接与建表"""

from psycopg_pool import AsyncConnectionPool

from app.db.schema import SCHEMA_STATEMENTS
from app.core.logging import get_logger

logger = get_logger("app.db")


async def create_pool(url: str) -> AsyncConnectionPool:
    pool = AsyncConnectionPool(
        conninfo=url,
        open=False,
        kwargs={"autocommit": True},
    )
    await pool.open()
    return pool


async def init_schema(pool: AsyncConnectionPool) -> None:
    """逐条执行建表语句；表已存在时是空操作"""
    for statement in SCHEMA_STATEMENTS:
        async with pool.connection() as conn:
            await conn.execute(statement)

    logger.info("数据表已就绪（threads / thread_events）")
