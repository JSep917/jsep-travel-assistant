from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from uuid import uuid4

from app.api.deps import (
    EventRepoDep,
    GraphDep,
    PoolDep,
    ThreadRepoDep,
)

router = APIRouter(prefix="/api/threads", tags=["threads"])


class ThreadCreateRequest(BaseModel):
    title: str = Field(default="新会话", max_length=100)


class ThreadRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)


@router.get("")
async def list_threads(
    repo: ThreadRepoDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
    limit: int = 50,
):
    return await repo.list_by_user(x_user_id, limit=limit)


@router.post("")
async def create_thread(
    body: ThreadCreateRequest,
    repo: ThreadRepoDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
):
    thread_id = f"{x_user_id}:{uuid4().hex[:8]}"

    return await repo.create(
        thread_id=thread_id,
        user_id=x_user_id,
        title=body.title,
    )


@router.get("/{thread_id}")
async def get_thread(
    thread_id: str,
    repo: ThreadRepoDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
):
    thread = await repo.get(thread_id, x_user_id)

    if thread is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    return thread


@router.get("/{thread_id}/messages")
async def get_messages(
    thread_id: str,
    repo: ThreadRepoDep,
    event_repo: EventRepoDep,
    graph: GraphDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
):
    thread = await repo.get(thread_id, x_user_id)

    if thread is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    snapshot = await graph.aget_state({
        "configurable": {
            "thread_id": thread_id,
            "user_id": x_user_id,
        }
    })

    messages = [
        {
            "id": message.id,
            "type": message.type,
            "content": message.content,
        }
        for message in (snapshot.values.get('messages') or [])
        if message.type in {"human", "ai"}
        and message.content
        # 带工具调用的 AI 消息是「边想边说」的过程叙述，正文里不要
        and not (message.type == "ai" and getattr(message, "tool_calls", None))
    ]

    event_rows = await event_repo.list_by_thread(thread_id)

    events: dict[str, list[dict]] = {}
    for row in event_rows:
        events.setdefault(str(row["turn"]), []).append({
            "name": row["name"],
            "payload": row["payload"],
        })

    # 挂起的中断：刷新页面后要把审批卡片还回去，否则用户只能重发一遍
    interrupts = [i for task in snapshot.tasks for i in task.interrupts]

    return {
        "thread_id": thread_id,
        "messages": messages,
        "todos": snapshot.values.get('todos') or [],
        "events": events,
        "interrupt": interrupts[0].value if interrupts else None,
    }


@router.patch("/{thread_id}")
async def rename_thread(
    thread_id: str,
    body: ThreadRenameRequest,
    repo: ThreadRepoDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
):
    ok = await repo.rename(
        thread_id=thread_id,
        user_id=x_user_id,
        title=body.title,
    )

    if not ok:
        raise HTTPException(status_code=404, detail="会话不存在")

    return {"ok": True}


@router.post("/{thread_id}/archive")
async def archive_thread(
    thread_id: str,
    repo: ThreadRepoDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
):
    ok = await repo.archive(thread_id, x_user_id)

    if not ok:
        raise HTTPException(status_code=404, detail="会话不存在")

    return {"ok": True}


@router.delete("/{thread_id}")
async def delete_thread(
    thread_id: str,
    repo: ThreadRepoDep,
    event_repo: EventRepoDep,
    pool: PoolDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
):
    ok = await repo.delete(thread_id, x_user_id)

    if not ok:
        raise HTTPException(status_code=404, detail="会话不存在")

    pattern = f"{thread_id}:%"
    tables = {"checkpoint_writes", "checkpoint_blobs", "checkpoints"}

    await event_repo.delete_by_thread(thread_id)

    # 内存后端没有 checkpoint 表，也就没有要清的东西
    if pool is not None:
        async with pool.connection() as conn:
            async with conn.transaction():
                for table in tables:
                    await conn.execute(
                        f"""
                           delete from {table}
                           where thread_id = %s
                              or thread_id like %s
                            """,
                        (thread_id, pattern),
                    )

    return {"ok": True}
