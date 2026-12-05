"""建图：把 agent 节点和 tools 节点连起来，并处理模型调用的重试、工具执行的包装。"""

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from openai import APIConnectionError, APIStatusError, APITimeoutError
from agents.runtime.compression import compress_context_if_needed
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt
from langgraph.errors import GraphInterrupt
from dataclasses import dataclass, field
from langgraph.prebuilt import ToolNode
from langgraph.graph import StateGraph
from langgraph.runtime import Runtime
from typing import Any, Literal
import logging
import asyncio
import time
import json


logger = logging.getLogger(__name__)


@dataclass
class AgentBuildConfig:
    llm: Any
    tools: list
    state_schema: type
    system_prompt: str
    interrupt_on: dict = field(default_factory=dict)
    store: Any = field(default=None)
    checkpointer: Any = field(default=None)


async def build_agent_graph(config: AgentBuildConfig) -> CompiledStateGraph:
    """组一张「模型 ↔ 工具」循环的图"""
    from agents.subagents.loader import render_subagent_catalog
    # 末尾拼接 subagent 描述
    system_prompt = config.system_prompt + "\n\n" + render_subagent_catalog()

    async def agent_node(state, runtime: Runtime) -> Command[Literal['tools', '__end__']]:
        # 超预算时先压缩
        messages = await compress_context_if_needed(
            messages=state["messages"],
            writer=runtime.stream_writer,
        )
        # 思考开始事件
        runtime.stream_writer({"event": "thinking"})

        try:
            response = await ainvoke_with_retry(
                runnable=config.llm.bind_tools(config.tools),
                messages=[SystemMessage(content=system_prompt), *messages],
                max_attempts=3,
                writer=runtime.stream_writer,
            )
        except Exception as e:
            logger.error("模型调用失败: %s", e)
            response = (
                AIMessage(content=f"错误码: {e.status_code}")
                if isinstance(e, APIStatusError)
                else AIMessage(content=str(e)[:200])
            )
        finally:
            # 思考结束 附上轮标题
            runtime.stream_writer({
                "event": "thinking_done",
                "title": (
                    " ".join(response.content.split())
                    if response.tool_calls and isinstance(response.content, str)
                    else ""
                ),
            })

        return Command(
            update={"messages": [response]},
            goto="tools" if response.tool_calls else "__end__",
        )


    async def ainvoke_with_retry(runnable, max_attempts, messages, writer=None):
        """模型调用重试：只对超时/连接类错误退避重试"""
        for attempt in range(max_attempts):
            try:
                return await runnable.ainvoke(messages)
            except (APITimeoutError, APIConnectionError) as e:
                logger.warning("已重试模型调用 %s/%s: %s", attempt + 1, max_attempts, e)
                if writer:
                    writer({
                        "event": "retry",
                        "attempt": attempt + 1,
                        "max_attempts": max_attempts,
                        "message": f"已重试模型调用（{attempt + 1}/{max_attempts}）...",
                    })

                if attempt == max_attempts - 1:
                    raise

                await asyncio.sleep(2 ** attempt)


    async def wrapper(request: ToolCallRequest, execute) -> ToolMessage | Command:
        """工具执行：发事件、拦截审批、统一错误格式"""
        name = request.tool_call.get('name')
        call_id = request.tool_call.get('id')

        request.runtime.stream_writer({
            "event": "tool_start",
            "id": call_id,
            "tool": name,
        })

        started = time.perf_counter()

        try:
            # 审批工具拦截
            rule = config.interrupt_on.get(name)
            if rule is not None:
                # 异常上抛
                decision = interrupt({
                    "type": "tool_approval",
                    "tool": name,
                    "title": rule.label or name,
                    "args": request.tool_call.get('args'),
                    "allowed_decisions": rule.allowed_decisions,
                })
                if not isinstance(decision, dict) or not decision.get('approval'):
                    request.runtime.stream_writer({
                        "event": "tool_end",
                        "id": call_id,
                        "tool": name,
                        "ok": False,
                        "error": "用户拒绝执行该操作",
                    })
                    return ToolMessage(
                        content=json.dumps({"ok": False, "error": "用户拒绝执行该操作"}, ensure_ascii=False),
                        name=name,
                        tool_call_id=call_id,
                        status="error",
                    )
            # 工具执行
            result = await execute(request)
            request.runtime.stream_writer({
                "event": "tool_end",
                "id": call_id,
                "tool": name,
                "ok": True,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            })
            return result
        except GraphInterrupt:
            raise
        except Exception as e:
            logger.exception("工具 %s 执行失败", name)
            request.runtime.stream_writer({
                "event": "tool_end",
                "id": call_id,
                "tool": name,
                "ok": False,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "error": str(e)[:300],
            })
            return ToolMessage(
                content=json.dumps({"ok": False, "error": str(e)[:300]}, ensure_ascii=False),
                name=name,
                tool_call_id=call_id,
                status="error",
            )

    return (
        StateGraph(state_schema=config.state_schema)
        .add_node("agent", agent_node)
        .add_node("tools", ToolNode(
            tools=config.tools,
            awrap_tool_call=wrapper,
            handle_tool_errors=False,
        ))
        .add_edge("__start__", "agent")
        .add_edge("tools", "agent")
        .compile(checkpointer=config.checkpointer, store=config.store)
    )
