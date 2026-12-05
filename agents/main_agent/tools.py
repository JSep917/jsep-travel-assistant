from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.types import interrupt, Command
from langchain.tools import tool, ToolRuntime
from agents.runtime.repair import repair_orphan_tool_calls
from langgraph.errors import GraphInterrupt
from pydantic import BaseModel, Field
from typing import Literal
import logging
import json

logger = logging.getLogger(__name__)

class Todos(BaseModel):
    task_id: str = Field(description="任务ID 如 't1' ")
    content: str = Field(description="任务内容")
    status: Literal[
        'pending',
        'in_progress',
        'completed',
        'cancelled'
    ] = Field(default="pending", description="任务状态")
    depends_on: list[str] = Field(description="前置依赖的任务ID列表")

class WriteTodosInput(BaseModel):
    todos: list[Todos] = Field(description="完整任务列表")

@tool(args_schema=WriteTodosInput)
async def write_todos(todos: list[Todos], runtime: ToolRuntime) -> Command:
    """写入或更新当前任务状态列表，所有参数均为必填。"""
    data = [todo.model_dump() for todo in todos]

    runtime.stream_writer({
        "event": "todos",
        "todos": data,
    })

    return Command(
        update={
            "messages": [
                ToolMessage(
                    content=json.dumps({"ok": True, "content": data}, ensure_ascii=False),
                    name="write_todos",
                    tool_call_id=runtime.tool_call_id,
                    status="success",
                )
            ],
            "todos": data
        },
    )



class TaskInput(BaseModel):
    subagent_type: Literal[
        'poi_agent',
        'geo_agent',
        'route_agent',
    ] = Field(description="任务要交给的子 Agent")
    description: str = Field(
        description=(
            "按以下格式组织:\n"
            "【任务内容】...（包含依赖任务数据）\n"
            "【任务约束】...\n"
        )
    )

def make_task(subagents: dict):
    @tool(args_schema=TaskInput)
    async def task(subagent_type: str, description: str, runtime: ToolRuntime) -> str:
        """把任务交给指定子 Agent执行。"""
        subagent = subagents[subagent_type]
        parent_thread_id = runtime.config['configurable']['thread_id']
        child_config = {"configurable": {"thread_id": f"{parent_thread_id}:{subagent_type}"}}

        runtime.stream_writer({
            "event": "subagent_start",
            "id": runtime.tool_call_id,
            "agent": subagent_type,
        })

        try:
            snapshot = await subagent.aget_state(child_config)
            # 子图内部是否有挂起中断任务
            interrupts = [i for t in snapshot.tasks for i in t.interrupts]

            if not interrupts:
                # 残缺状态（有调用、无结果）
                await repair_orphan_tool_calls(subagent, child_config, mode="reset")
                # 正常委派执行任务
                result = await subagent.ainvoke(
                    input={"messages": [HumanMessage(content=description)]},
                    config=child_config
                )
                # 内部触发审批 顶层调用不会抛 GraphInterrupt 反之为空列表
                interrupts = result.get('__interrupt__') or []

            while interrupts:
                # interrupt 审批
                # 首次 -> GraphInterrupt 异常 冒泡到工具执行
                # 重跑 -> 主图调用Command(resume=...) resume 值
                decision = interrupt({**interrupts[0].value, "agent": subagent_type})
                # 回到子图工具执行
                result = await subagent.ainvoke(
                    Command(resume=decision),
                    config=child_config
                )
                # 恢复内部执行 再次出现审批 -> 循环 反之为空列表
                interrupts = result.get('__interrupt__') or []
        except GraphInterrupt:
            raise
        except Exception:
            logger.exception("子任务 %s 执行失败", subagent_type)
            runtime.stream_writer({
                "event": "subagent_end",
                "id": runtime.tool_call_id,
                "agent": subagent_type,
                "ok": False,
            })
            raise

        runtime.stream_writer({
            "event": "subagent_end",
            "id": runtime.tool_call_id,
            "agent": subagent_type,
            "ok": True,
        })

        return json.dumps({"ok": True, "content": result['messages'][-1].content}, ensure_ascii=False)

    return task



class Details(BaseModel):
    field: str = Field(description="缺失信息字段")
    question: str = Field(description="友好、简短的向用户提问")
    required: bool = Field(
        default=True,
        description=(
            "用户是否必须填写。"
            "不填就没法干活的信息设为 true；"
            "口味、预算、兴趣这类可有可无的偏好设为 false。"
        ),
    )

class AskUserInput(BaseModel):
    details: list[Details] = Field(description="缺失必要信息列表")

@tool(args_schema=AskUserInput)
async def ask_user(details: list[Details]) -> str:
    """
    缺少必要信息（导致无法执行）、信息冲突、用户要求你提问时调用。
    有合理默认值时不要问，直接用默认值，并在回答里说明用了什么默认值。
    """
    user_input = interrupt({
        "type": "inquire",
        "details": [d.model_dump() for d in details],
    })

    return json.dumps(
        {
            "ok": True,
            "content": user_input if not user_input.get('skipped') else "用户跳过了补充信息"
        },
        ensure_ascii=False
    )



class UserPreference(BaseModel):
    city: str = ""
    food: list[str] = Field(default_factory=list)
    transport: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)

@tool
async def read_store(runtime: ToolRuntime) -> str:
    """
    查看当前用户的长期偏好，需要用户偏好约束时调用。
    首次使用可能没有记录，此时返回空对象，不要编造偏好。
    """
    user_id = runtime.config['configurable']['user_id']
    namespace, key = ("users", user_id), "preference"

    item = await runtime.store.aget(namespace, key)

    item_value = UserPreference.model_validate(item.value) if item else UserPreference()

    return json.dumps({"ok": True, "content": item_value.model_dump()}, ensure_ascii=False)



class UpdatePreference(BaseModel):
    city: str | None = Field(default=None, description="用户常驻城市")
    food: list[str] | None = Field(default=None, description="口味偏好")
    transport: list[str] | None = Field(default=None, description="出行方式偏好")
    interests: list[str] | None = Field(default=None, description="游玩兴趣")

class UpdateStoreInput(BaseModel):
    patch: UpdatePreference = Field(description="要更新的用户偏好")

@tool(args_schema=UpdateStoreInput)
async def update_store(patch: UpdatePreference, runtime: ToolRuntime) -> str:
    """
    更新当前用户的长期偏好，优先 read_store 查看偏好。
    仅在用户明确表达稳定偏好时调用。
    不要记录一次性需求、临时情绪、模型推测。
    只传需要更新的字段，未传字段保持不变。
    显式传 null 表示清空该偏好。
    """
    user_id = runtime.config['configurable']['user_id']
    namespace, key = ("users", user_id), "preference"

    item = await runtime.store.aget(namespace, key)

    item_value = UserPreference.model_validate(item.value) if item else UserPreference()

    defaults = UserPreference().model_dump()

    updates = {
        field: defaults[field] if value is None else value
        for field, value in patch.model_dump(exclude_unset=True).items()
    }

    preference = item_value.model_dump()
    preference.update(updates)

    await runtime.store.aput(namespace, key, preference)

    return json.dumps({"ok": True, "content": preference}, ensure_ascii=False)
