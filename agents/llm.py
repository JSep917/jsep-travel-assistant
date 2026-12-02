"""模型客户端。"""

from functools import lru_cache

from langchain_openai import ChatOpenAI

from settings import settings


@lru_cache(maxsize=1)
def get_main_llm() -> ChatOpenAI:
    """主 Agent 用：流式输出"""
    return ChatOpenAI(
        model="deepseek-flash",
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=0.2,
        streaming=True,
        timeout=60,
    )


@lru_cache(maxsize=1)
def get_summary_llm() -> ChatOpenAI:
    """摘要用：不需要逐字输出"""
    return ChatOpenAI(
        model="deepseek-chat",
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=0.1,
        streaming=False,
        timeout=60,
    )
