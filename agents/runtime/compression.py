"""上下文的压缩"""

from langchain_core.messages.utils import count_tokens_approximately
from langchain_core.messages import SystemMessage
from agents.llm import get_summary_llm
import logging

logger = logging.getLogger(__name__)

# 压缩阈值、保留最近轮数
MODEL_CONTEXT_WINDOWS = 1_000_000
KEEP_TURNS = 3
MAX_TOKENS = int(MODEL_CONTEXT_WINDOWS * 0.6)


def split_into_turns(messages: list) -> list[list]:
    """按 HumanMessage 把消息切分成对话轮次。"""
    turns = []

    for message in messages:
        if message.type == "human":
            turns.append([])

        if turns:
            turns[-1].append(message)

    return turns


def build_recent_context(messages: list) -> tuple[list, list]:
    """返回最近 KEEP_TURNS 轮的上下文，以及更早的待摘要消息。"""
    conversation = [
        message
        for message in messages
        if message.additional_kwargs.get("lc_source") != "summarization"
    ]

    total_turns = split_into_turns(conversation)
    recent_turns = total_turns[-KEEP_TURNS:]
    older_turns = total_turns[:-KEEP_TURNS]
    recent_context = []
    # 最近 1 轮完整保留 KEEP_TURNS - 1 轮压缩过长工具消息
    for turn in recent_turns[:-1]:
        for message in turn:
            content = str(message.content)

            if message.type == "tool" and len(content) > 250:
                message = message.model_copy(update={
                    "content": f"{content[:100]}...{content[-150:]}",
                })

            recent_context.append(message)

    recent_context.extend(recent_turns[-1])

    messages_to_summarize = [
        message
        for turn in older_turns
        for message in turn
        if message.type != "tool" and message.content
    ]

    return recent_context, messages_to_summarize


async def summarize_messages(messages: list, previous_summary: SystemMessage | None = None) -> list:
    """把旧摘要和更早消息合并成一条新的 SystemMessage。"""
    transcript = "\n".join(
        f"{message.type}:{message.content}"
        for message in messages
    )

    context = previous_summary.content

    try:
        response = await get_summary_llm().ainvoke([
            SystemMessage(content=(
                f"已有摘要:\n{context}\n\n"
                f"新增对话:\n{transcript}\n\n"
                "请把已有摘要和新增对话合并成一份完整摘要，去重并覆盖旧版本。\n"
                "最终输出格式:\n"
                "【用户目标】...\n"
                "【关键事实】...\n"
                "【关键结论】...\n"
                "【未决问题】...\n"
            )),
        ])
        summary = response.content
    except Exception:
        logger.exception("历史摘要失败")
        return []

    if not summary:
        return []

    return [
        SystemMessage(
            content=f"更早对话摘要:\n{summary}",
            additional_kwargs={"lc_source": "summarization"}
        )
    ]


def estimate_message_tokens(messages: list) -> int:
    """估算消息 token；不计算工具 schema。"""
    try:
        return get_summary_llm().get_num_tokens_from_messages(messages)
    except Exception:
        return count_tokens_approximately(messages)


async def compress_context_if_needed(messages: list, writer=None) -> list:
    """超过消息 token 预算时，保留最近轮次并摘要更早历史。"""
    if estimate_message_tokens(messages) < MAX_TOKENS:
        return messages

    if writer:
        writer({
            "event": "compress",
            "message": "上下文已自动压缩",
        })

    previous_summary = next(
        (
            message
            for message in messages
            if message.additional_kwargs.get("lc_source") == "summarization"
        ),
        None,
    )

    recent_context, messages_to_summarize = build_recent_context(messages)

    if not messages_to_summarize:
        return [previous_summary, *recent_context] if previous_summary else recent_context

    summary = await summarize_messages(
        messages=messages_to_summarize,
        previous_summary=previous_summary,
    )

    return [*summary, *recent_context]
