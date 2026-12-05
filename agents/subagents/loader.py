from agents.runtime.build import AgentBuildConfig, build_agent_graph
from services.mcp.amap_service import get_amap_tools
from pydantic import BaseModel, Field
from typing import Literal, Any
from pathlib import Path
import logging
import yaml


CONFIG_DIR = Path(__file__).resolve().parent / "configs"

logger = logging.getLogger(__name__)

TOOL_REGISTRY = {}

class InterruptRule(BaseModel):
    label: str | None = None
    allowed_decisions: list[Literal['approve', 'reject']] = Field(default=['approve', 'reject'])

class AgentConfig(BaseModel):
    name: str
    description: str
    tools: list[str] = Field(default_factory=list)
    interrupt_on: dict[str, InterruptRule] = Field(default_factory=dict)
    system_prompt: str
    source_path: str | None = None


async def init_tools() -> None:
    global TOOL_REGISTRY
    TOOL_REGISTRY = await get_amap_tools()
    logger.info("MCP 工具已就绪 %s 个", len(TOOL_REGISTRY))


def resolve_tools(names: list[str]) -> list:
    """把工具名解析成工具对象"""
    return [
        TOOL_REGISTRY[name]
        for name in names
        if TOOL_REGISTRY.get(name) is not None
    ]


def load_configs() -> dict[str, AgentConfig]:
    """读取固定目录下的 yaml 配置文件 并按 name 去重"""
    configs = {}

    for path in CONFIG_DIR.glob("*.yaml"):
        with path.open(mode="r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        config = AgentConfig.model_validate({**data, "source_path": str(path)})
        configs.setdefault(config.name, config)

    return configs

def render_subagent_catalog() -> str:
    """拼接 subagent 描述"""
    configs: dict[str, AgentConfig] = load_configs()
    lines = ['## 可用子 Agent', '']

    for config in configs.values():
        description = " ".join(config.description.strip().split())
        lines.append(f"- `{config.name}`：{description}")

    return "\n".join(lines)


async def build_subagents(llm: Any, state_schema: type, checkpointer: Any) -> dict:
    """加载所有 subagent"""
    configs: dict[str, AgentConfig] = load_configs()
    subagents = {}

    for name, config in configs.items():
        subagents[name] = await build_agent_graph(
            config=AgentBuildConfig(
                llm=llm,
                tools=resolve_tools(config.tools),
                interrupt_on=config.interrupt_on,
                state_schema=state_schema,
                checkpointer=checkpointer,
                system_prompt=config.system_prompt,
            )
        )
        logger.info("已加载子 Agent 配置: %s <- %s", name, Path(config.source_path).name)

    return subagents
