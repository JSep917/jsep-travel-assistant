from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class MainAgent(TypedDict):
    """主 Agent 的状态"""
    messages: Annotated[list[BaseMessage], add_messages]
    todos: list[dict] | None


class SubAgent(TypedDict):
    """子 Agent 的状态"""
    messages: Annotated[list[BaseMessage], add_messages]
