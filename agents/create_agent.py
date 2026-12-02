from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from agents.context import compress_context_if_needed
from langgraph.prebuilt.tool_node import ToolCallRequest
from openai import APIConnectionError, APITimeoutError, APIStatusError
from langgraph.graph.state import CompiledStateGraph
from langgraph.errors import GraphInterrupt
from langgraph.prebuilt import ToolNode
from langgraph.graph import StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command
from dataclasses import dataclass
from typing import Literal, Any
import asyncio
import logging
import json
import time

logger = logging.getLogger(__name__)


@dataclass
class AgentBuildConfig:
    llm: Any
    tools: list
    state_schema: type
    system_prompt: str
    store: Any = None
    checkpointer: Any = None


async def build_agent_graph(config: AgentBuildConfig) -> CompiledStateGraph:
    """build agent graph"""
    llm = config.llm
    tools = config.tools
    store = config.store
    state_schema = config.state_schema
    checkpointer = config.checkpointer
    from agents.subagents.loader import render_subagent_catalog
    system_prompt = config.system_prompt + "\n\n" + render_subagent_catalog()

    async def agent_node(state, runtime: Runtime) -> Command[Literal['tools', '__end__']]:
        """Agent node"""
        messages = await compress_context_if_needed(
            messages=state["messages"],
            writer=runtime.stream_writer,
        )
        runtime.stream_writer({"event": "thinking"})

        try:
            response = await ainvoke_with_retry(
                runnable=llm.bind_tools(tools),
                messages=[SystemMessage(content=system_prompt), *messages],
                max_attempts=3,
                writer=runtime.stream_writer
            )
        except Exception as e:
            logger.error(f"模型调用失败: {str(e)}")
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
            goto="tools" if response.tool_calls else "__end__"
        )

    async def ainvoke_with_retry(runnable, max_attempts, messages, writer = None):
        """模型重试"""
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
                        "message": f"已重试模型调用（{attempt + 1}/{max_attempts}）..."
                    })

                if attempt == max_attempts - 1:
                    raise

                await asyncio.sleep(2 ** attempt)


    async def wrapper(request: ToolCallRequest, execute) -> ToolMessage:
        """工具执行 发事件、统一错误格式"""
        request.runtime.stream_writer({
            "event": "tool_start",
            "id": request.tool_call['id'],
            "tool": request.tool_call.get('name'),
        })
        started = time.perf_counter()

        try:
            result = await execute(request)
            request.runtime.stream_writer({
                "event": "tool_end",
                "id": request.tool_call['id'],
                "tool": request.tool_call.get('name'),
                "ok": True,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            })
            return result
        except GraphInterrupt:
            raise
        except Exception as e:
            logger.exception("工具 %s 执行失败", request.tool_call.get('name'))
            request.runtime.stream_writer({
                "event": "tool_end",
                "id": request.tool_call['id'],
                "tool": request.tool_call.get('name'),
                "ok": False,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "error": str(e)[:300],
            })
            return ToolMessage(
                content=json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False),
                name=request.tool_call.get('name'),
                tool_call_id=request.tool_call['id'],
                status="error",
            )


    return (
        StateGraph(state_schema=state_schema)
        .add_node("agent", agent_node)
        .add_node("tools", ToolNode(
            tools=tools,
            awrap_tool_call=wrapper,
            handle_tool_errors=False,
        ))
        .add_edge("__start__", "agent")
        .add_edge("tools", "agent")
        .compile(checkpointer=checkpointer, store=store)
    )
