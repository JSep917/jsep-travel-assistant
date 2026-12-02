"""装配主 Agent 图：MCP 工具 + 子 Agent + 工具清单"""

from agents.create_agent import AgentBuildConfig, build_agent_graph
from agents.subagents.loader import build_subagents, init_tools
from langgraph.graph.state import CompiledStateGraph
from agents.main_agent.tools import (
    ask_user,
    make_task,
    read_store,
    update_store,
    write_todos,
)
from agents.state import MainAgent, SubAgent
from app.core.logging import get_logger
from pathlib import Path
from typing import Any

logger = get_logger("app.graph")

ROOT = Path(__file__).resolve().parents[2]
MAIN_PROMPT_PATH = ROOT / "agents" / "main_agent" / "AGENTS.md"


def load_system_prompt() -> str:
    return MAIN_PROMPT_PATH.read_text(encoding="utf-8")


async def build_app_graph(llm: Any, checkpointer: Any, store: Any) -> CompiledStateGraph:
    """建图：子 Agent 先就绪，主 Agent 再把它们包成 tools"""
    await init_tools()
    subagents = await build_subagents(
        llm=llm,
        state_schema=SubAgent,
        checkpointer=checkpointer,
    )
    logger.info("subagents 已就绪 %s 个", len(subagents))

    tools = [
        write_todos,
        ask_user,
        make_task(subagents),
        read_store,
        update_store,
    ]

    graph = await build_agent_graph(
        config=AgentBuildConfig(
            llm=llm,
            tools=tools,
            store=store,
            state_schema=MainAgent,
            checkpointer=checkpointer,
            system_prompt=load_system_prompt(),
        )
    )
    logger.info("main agent 已就绪")

    return graph
