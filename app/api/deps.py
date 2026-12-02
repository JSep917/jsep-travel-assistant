"""路由的依赖注入入口。"""

from services.database.events import ThreadEventRepository
from services.database.threads import ThreadRepository
from langgraph.graph.state import CompiledStateGraph
from psycopg_pool import AsyncConnectionPool
from fastapi import Depends, Request
from typing import Annotated



def get_graph(request: Request) -> CompiledStateGraph:
    return request.app.state.graph


def get_thread_repo(request: Request) -> ThreadRepository:
    return request.app.state.thread_repo


def get_event_repo(request: Request) -> ThreadEventRepository:
    return request.app.state.event_repo


def get_pool(request: Request) -> AsyncConnectionPool | None:
    """只有 postgres 后端才有连接池，内存后端为 None"""
    return getattr(request.app.state, "pool", None)


GraphDep = Annotated[CompiledStateGraph, Depends(get_graph)]
ThreadRepoDep = Annotated[ThreadRepository, Depends(get_thread_repo)]
EventRepoDep = Annotated[ThreadEventRepository, Depends(get_event_repo)]
PoolDep = Annotated[AsyncConnectionPool | None, Depends(get_pool)]
