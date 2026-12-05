from contextlib import asynccontextmanager
import asyncio
import time
import sys
if sys.platform == "win32":
    asyncio.set_event_loop_policy(
        asyncio.WindowsSelectorEventLoopPolicy()
    )

from app.core.persistence import close_persistence, create_persistence
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.logging import get_logger, setup_logging
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from app.core.graph import build_app_graph
from agents.llm import get_main_llm
from fastapi import FastAPI, Request
from app.api import chat, threads
from settings import settings

setup_logging()
logger = get_logger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("应用启动，正在初始化（后端：%s）...", settings.database_backend)

    persistence = await create_persistence(
        settings.database_backend,
        settings.postgresql_url,
    )

    app.state.pool = persistence.pool
    app.state.checkpointer = persistence.checkpointer
    app.state.store = persistence.store
    app.state.thread_repo = persistence.thread_repo
    app.state.event_repo = persistence.event_repo
    app.state.graph = await build_app_graph(
        llm=get_main_llm(),
        checkpointer=persistence.checkpointer,
        store=persistence.store,
    )

    logger.info("初始化完成")
    yield

    logger.info("服务关闭，释放资源")
    await close_persistence(persistence)


class RequestLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "请求异常 %s %s",
                request.method,
                request.url.path,
            )
            raise

        elapsed = time.perf_counter() - start
        logger.info(
            "%s %s -> %s %.3fs",
            request.method,
            request.url.path,
            response.status_code,
            elapsed,
        )
        return response


def create_app() -> FastAPI:
    app = FastAPI(title="Agent", lifespan=lifespan)

    app.add_middleware(RequestLogMiddleware)

    # 本地前后端分离开发
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/", include_in_schema=False)
    async def root():
        # 直接进接口文档，省得每次手动敲 /docs
        return RedirectResponse(url="/docs")

    @app.get("/health", include_in_schema=False)
    async def health():
        return {"ok": True, "service": "agent-api"}

    app.include_router(chat.router)
    app.include_router(threads.router)

    return app


app = create_app()
