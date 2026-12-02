from app.core.logging import get_logger
from fastapi import APIRouter, Header
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage
from pydantic import BaseModel, Field
from langgraph.types import Command
from uuid import uuid4
import json
import time

from app.api.deps import EventRepoDep, GraphDep, ThreadRepoDep


router = APIRouter(prefix="/api/chat", tags=["chat"])
logger = get_logger("app.chat")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = None


class ResumeRequest(BaseModel):
    thread_id: str
    resume: dict | str


class CancelRequest(BaseModel):
    thread_id: str


def sse(event: str, data: dict) -> str:
    return (
        f"event: {event}\n"
        f"data: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
    )


async def event_stream(
    graph,
    event_repo,
    thread_repo,
    thread_id: str,
    user_id: str,
    graph_input,
    new_turn: bool = True,
):
    config = {
        "configurable": {
            "thread_id": thread_id,
            "user_id": user_id,
        },
        "recursion_limit": 50,
    }

    # 一次请求 = 一轮对话；resume 续跑沿用同一轮
    if new_turn:
        turn = await event_repo.next_turn(thread_id)
        events: list[dict] = []
    else:
        turn = await event_repo.current_turn(thread_id)
        events = [
            {"name": row["name"], "payload": row["payload"]}
            for row in await event_repo.load(thread_id, turn)
        ]

    yield sse(event="meta", data={"thread_id": thread_id, "turn": turn})

    current_message_id = None

    try:
        async for mode, chunk in graph.astream(
            input=graph_input,
            config=config,
            stream_mode=["custom", "messages", "updates"],
        ):
            if mode == "custom":
                data = chunk if isinstance(chunk, dict) else {"data": chunk}
                # 带上时间戳，前端据此判断哪些调用是并行跑的
                data = {**data, "ts": int(time.time() * 1000)}
                # 存原始事件，前端回放时用和实时同一套映射
                events.append({
                    "name": str(data.get("event") or "custom"),
                    "payload": data,
                })
                yield sse(event="custom", data=data)
                continue

            if mode == "messages":
                token, metadata = chunk

                if not isinstance(token, AIMessageChunk):
                    continue

                if tuple(metadata.get("langgraph_path") or ()) != (
                    "__pregel_pull",
                    "agent",
                ):
                    continue

                text = token.content
                if not text:
                    continue

                message_id = getattr(token, "id", None)
                if message_id != current_message_id:
                    if current_message_id is not None:
                        yield sse(
                            event="token",
                            data={"content": "\n\n", "mid": message_id},
                        )
                    current_message_id = message_id

                yield sse(
                    event="token",
                    data={"content": text, "mid": message_id},
                )
                continue

            if not isinstance(chunk, dict):
                continue

            if "__interrupt__" in chunk:
                interrupts = chunk['__interrupt__']
                yield sse(
                    event="interrupt",
                    data={"payload": interrupts[0].value or {}}
                )
                return

            for update in chunk.values():
                if not isinstance(update, dict):
                    continue

                if update.get('todos'):
                    yield sse(event="todos", data={"todos": update['todos']})

        snapshot = await graph.aget_state(config)
        messages = snapshot.values.get('messages') or []

        if messages:
            await thread_repo.touch_thread(
                thread_id=thread_id,
                user_id=user_id,
                preview=messages[-1].content,
            )

        # 模型调用失败时没有 token 流，正文只在图状态里；
        # 一起带出去，前端才不会出现「要刷新才看到错误」
        final_content = ""
        if messages:
            last = messages[-1]
            content = getattr(last, "content", "")

            if getattr(last, "type", "") == "ai" and isinstance(content, str):
                final_content = content

        yield sse(
            event="done",
            data={"thread_id": thread_id, "content": final_content},
        )
    except Exception as e:
        yield sse(
            event="error",
            data={
                "message": str(e),
                "type": type(e).__name__,
            }
        )
    finally:
        # 中断、报错、正常结束都要落库
        if events:
            try:
                await event_repo.replace(
                    thread_id=thread_id,
                    turn=turn,
                    events=events,
                )
            except Exception:
                logger.exception(
                    "执行事件落库失败 thread_id=%s turn=%s", thread_id, turn
                )


@router.post("/stream")
async def chat_stream(
    body: ChatRequest,
    graph: GraphDep,
    event_repo: EventRepoDep,
    thread_repo: ThreadRepoDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
):
    thread_id = body.thread_id or f"{x_user_id}:{uuid4().hex[:8]}"

    thread = await thread_repo.create(
        thread_id=thread_id,
        user_id=x_user_id,
    )

    if thread and thread.get("title_source") == "auto":
        await thread_repo.update_title_auto(
            thread_id=thread_id,
            user_id=x_user_id,
            title=body.message[:30],
        )

    return StreamingResponse(
        event_stream(
            graph=graph,
            event_repo=event_repo,
            thread_repo=thread_repo,
            thread_id=thread_id,
            user_id=x_user_id,
            graph_input={"messages": [HumanMessage(content=body.message)]},
            new_turn=True,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/resume")
async def chat_resume(
    body: ResumeRequest,
    graph: GraphDep,
    event_repo: EventRepoDep,
    thread_repo: ThreadRepoDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
):
    return StreamingResponse(
        event_stream(
            graph=graph,
            event_repo=event_repo,
            thread_repo=thread_repo,
            thread_id=body.thread_id,
            user_id=x_user_id,
            graph_input=Command(resume=body.resume),
            new_turn=False,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/cancel")
async def chat_cancel(
    body: CancelRequest,
    graph: GraphDep,
    x_user_id: str = Header(default="test-user", alias="X-User-Id"),
):
    """用户中途停止"""
    config = {
        "configurable": {
            "thread_id": body.thread_id,
            "user_id": x_user_id,
        },
        "recursion_limit": 50,
    }

    try:
        snapshot = await graph.aget_state(config)
    except Exception as e:
        logger.warning("取消时读取 state 失败: %s", e)
        return {"ok": False, "patched": 0, "message": str(e)}

    values = snapshot.values or {}
    messages = list(values.get('messages') or [])
    todos = list(values.get('todos') or [])

    pending_ai = None
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            pending_ai = message
            break

    answered = {
        message.tool_call_id
        for message in messages
        if isinstance(message, ToolMessage)
    }

    patches = [
        ToolMessage(
            content=json.dumps(
                {"ok": False, "error": "用户取消了本次操作"},
                ensure_ascii=False,
            ),
            tool_call_id=call["id"],
            name=call.get("name"),
            status="error",
        )
        for call in (pending_ai.tool_calls if pending_ai else [])
        if call["id"] not in answered
    ]

    # 计划里还在进行中的步骤，跟着这一轮一起标成已取消
    cancelled_todos = [
        {**todo, "status": "cancelled"}
        if todo.get('status') == "in_progress"
        else todo
        for todo in todos
    ]
    changed_todos = sum(
        1 for before, after in zip(todos, cancelled_todos) if before != after
    )

    update = {}
    if patches:
        update['messages'] = patches
    if changed_todos:
        update['todos'] = cancelled_todos

    if not update:
        return {"ok": True, "patched": 0}

    try:
        await graph.aupdate_state(config, update)
    except Exception as e:
        # 图还在跑的时候写 state 会冲突，交给前端重试
        logger.warning("取消时写 state 失败: %s", e)
        return {"ok": False, "patched": 0, "message": str(e)}

    logger.info(
        "已取消 %s：%s 个挂起调用、%s 条计划",
        body.thread_id,
        len(patches),
        changed_todos,
    )
    return {"ok": True, "patched": len(patches)}
