"""
图状态的残缺修复。
- patch：补一条占位结果。保留历史。
- reset：删掉这个线程的 checkpoint。彻底清空。
"""

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import Command
from typing import Literal
import logging
import json


logger = logging.getLogger(__name__)


def find_orphan_tool_calls(messages: list) -> list[dict]:
    """找出没有对应 ToolMessage 的工具调用"""
    answered = {
        message.tool_call_id
        for message in messages
        if isinstance(message, ToolMessage)
    }

    return [
        call
        for message in messages
        if isinstance(message, AIMessage)
        for call in message.tool_calls
        if call["id"] not in answered
    ]


async def repair_orphan_tool_calls(
    graph,
    config: dict,
    mode: Literal['patch', 'reset'] = "patch",
    reason: str = "该工具调用未执行（会话中断或用户取消）",
) -> int:
    """修复残缺的工具调用，返回处理了多少个"""
    try:
        snapshot = await graph.aget_state(config)
    except Exception:
        logger.warning("读取图状态失败，跳过工具调用配对检查")
        return 0

    messages = snapshot.values.get('messages') or []
    orphans = find_orphan_tool_calls(messages)

    if not orphans:
        return 0

    thread_id = config['configurable']['thread_id']

    if any(task.interrupts for task in snapshot.tasks):
        logger.info("线程 %s 有挂起中断，跳过修补", thread_id)
        return 0

    if mode == "reset":
        logger.warning("线程 %s 有 %d 个未应答的工具调用，重建线程", thread_id, len(orphans))
        await graph.checkpointer.adelete_thread(thread_id)
        return len(orphans)

    logger.warning("线程 %s 修补 %d 个未应答的工具调用", thread_id, len(orphans))

    await graph.aupdate_state(
        config,
        {
            "messages": [
                ToolMessage(
                    content=json.dumps({"ok": False, "error": reason}, ensure_ascii=False),
                    tool_call_id=call["id"],
                    name=call.get("name"),
                    status="error",
                )
                for call in orphans
            ]
        },
    )

    return len(orphans)
async def reject_pending_interrupts(graph, config: dict, max_rounds: int = 5) -> int:
    """用户没处理审批就直接发新消息时，把挂起的中断按「拒绝 / 跳过」收尾。"""
    resume_map = {"inquire": {"skipped": True}, "tool_approval": {"approval": False}}

    thread_id = config["configurable"]["thread_id"]
    count = 0

    while count < max_rounds:
        snapshot = await graph.aget_state(config)
        interrupts = [i for task in snapshot.tasks for i in task.interrupts]

        if not interrupts:
            break

        value = interrupts[0].value if isinstance(interrupts[0].value, dict) else {}
        await graph.ainvoke(
            Command(resume=resume_map.get(value.get("type"), {"approval": False})),
            config,
        )
        count += 1

    if count:
        logger.warning("线程 %s 有 %d 个挂起中断，已按拒绝收尾", thread_id, count)

    return count