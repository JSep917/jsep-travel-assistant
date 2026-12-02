from psycopg.rows import dict_row
import json


class ThreadEventRepository:
    """一轮对话里 Agent 的执行过程（custom 事件流）的存取。

    存的是原始事件，不是翻译后的文案 —— 前端回放时用和实时同一套映射，
    以后改文案或加事件类型，历史会话会自动跟着变。
    """

    def __init__(self, pool):
        self.pool = pool

    async def next_turn(self, thread_id: str) -> int:
        """新开一轮：拿到下一个轮次号（从 1 开始）。"""
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    select coalesce(max(turn), 0) + 1
                    from thread_events
                    where thread_id = %s
                    """,
                    (thread_id,),
                )
                row = await cur.fetchone()
                return int(row[0]) if row else 1

    async def current_turn(self, thread_id: str) -> int:
        """续跑（resume）：沿用当前轮次。"""
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    select coalesce(max(turn), 0)
                    from thread_events
                    where thread_id = %s
                    """,
                    (thread_id,),
                )
                row = await cur.fetchone()
                current = int(row[0]) if row else 0
                return current if current > 0 else 1

    async def load(self, thread_id: str, turn: int) -> list[dict]:
        async with self.pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    select name, payload
                    from thread_events
                    where thread_id = %s
                      and turn = %s
                    order by seq
                    """,
                    (thread_id, turn),
                )
                return await cur.fetchall()

    async def replace(self, thread_id: str, turn: int, events: list[dict]) -> None:
        """整轮覆盖写：先删这一轮，再按顺序插入，重试/中断都不会写重。"""
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    delete from thread_events
                    where thread_id = %s
                      and turn = %s
                    """,
                    (thread_id, turn),
                )

                for index, event in enumerate(events):
                    await cur.execute(
                        """
                        insert into thread_events (
                            thread_id, turn, seq, name, payload
                        )
                        values (%s, %s, %s, %s, %s::jsonb)
                        """,
                        (
                            thread_id,
                            turn,
                            index,
                            str(event.get("name") or ""),
                            json.dumps(
                                event.get("payload") or {},
                                ensure_ascii=False,
                                default=str,
                            ),
                        ),
                    )

    async def list_by_thread(self, thread_id: str) -> list[dict]:
        async with self.pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    select turn, seq, name, payload
                    from thread_events
                    where thread_id = %s
                    order by turn, seq
                    """,
                    (thread_id,),
                )
                return await cur.fetchall()

    async def delete_by_thread(self, thread_id: str) -> None:
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    delete from thread_events
                    where thread_id = %s
                    """,
                    (thread_id,),
                )
