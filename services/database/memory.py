"""内存版仓储：不依赖数据库。"""

from datetime import datetime, timezone
from copy import deepcopy


def _now() -> datetime:
    return datetime.now(timezone.utc)


class MemoryThreadRepository:
    """会话业务表的替代实现"""

    def __init__(self) -> None:
        self._rows: dict[str, dict] = {}

    async def create(self, thread_id: str, user_id: str, title: str = "新会话") -> dict:
        row = self._rows.get(thread_id)

        if row is None:
            row = {
                "thread_id": thread_id,
                "user_id": user_id,
                "title": title,
                "preview": "",
                "created_at": _now(),
                "updated_at": _now(),
                "archived_at": None,
                "title_source": "auto",
            }
            self._rows[thread_id] = row
        else:
            row["updated_at"] = _now()

        return deepcopy(row)

    async def touch_thread(self, thread_id: str, user_id: str, preview: str = "") -> bool:
        row = self._find(thread_id, user_id)
        if row is None:
            return False

        row["preview"] = (preview or "").strip()[:100]
        row["updated_at"] = _now()
        return True

    async def list_by_user(self, user_id: str, limit: int = 50) -> list[dict]:
        rows = [
            row
            for row in self._rows.values()
            if row["user_id"] == user_id and row["archived_at"] is None
        ]
        rows.sort(key=lambda row: row["updated_at"], reverse=True)
        return [deepcopy(row) for row in rows[:limit]]

    async def update_title_auto(self, thread_id: str, user_id: str, title: str) -> bool:
        row = self._find(thread_id, user_id)
        title = (title or "").strip()[:50]

        if row is None or not title or row["title_source"] != "auto":
            return False

        row["title"] = title
        row["updated_at"] = _now()
        return True

    async def rename(self, thread_id: str, user_id: str, title: str) -> bool:
        row = self._find(thread_id, user_id)
        if row is None:
            return False

        row["title"] = title[:50]
        row["title_source"] = "user"
        row["updated_at"] = _now()
        return True

    async def archive(self, thread_id: str, user_id: str) -> bool:
        row = self._find(thread_id, user_id)
        if row is None:
            return False

        row["archived_at"] = _now()
        return True

    async def get(self, thread_id: str, user_id: str) -> dict | None:
        row = self._find(thread_id, user_id)
        return deepcopy(row) if row else None

    async def delete(self, thread_id: str, user_id: str) -> bool:
        row = self._find(thread_id, user_id)
        if row is None:
            return False

        del self._rows[thread_id]
        return True

    def _find(self, thread_id: str, user_id: str) -> dict | None:
        row = self._rows.get(thread_id)
        if row is None or row["user_id"] != user_id:
            return None
        return row


class MemoryThreadEventRepository:
    """执行事件流的替代实现"""

    def __init__(self) -> None:
        # thread_id -> 按 (turn, seq) 排好序的事件列表
        self._rows: dict[str, list[dict]] = {}

    async def next_turn(self, thread_id: str) -> int:
        turns = [row["turn"] for row in self._rows.get(thread_id, [])]
        return max(turns) + 1 if turns else 1

    async def current_turn(self, thread_id: str) -> int:
        turns = [row["turn"] for row in self._rows.get(thread_id, [])]
        current = max(turns) if turns else 0
        return current if current > 0 else 1

    async def load(self, thread_id: str, turn: int) -> list[dict]:
        return [
            {"name": row["name"], "payload": deepcopy(row["payload"])}
            for row in self._rows.get(thread_id, [])
            if row["turn"] == turn
        ]

    async def replace(self, thread_id: str, turn: int, events: list[dict]) -> None:
        kept = [
            row
            for row in self._rows.get(thread_id, [])
            if row["turn"] != turn
        ]
        kept.extend(
            {
                "turn": turn,
                "seq": index,
                "name": str(event.get("name") or ""),
                "payload": deepcopy(event.get("payload") or {}),
            }
            for index, event in enumerate(events)
        )
        kept.sort(key=lambda row: (row["turn"], row["seq"]))
        self._rows[thread_id] = kept

    async def list_by_thread(self, thread_id: str) -> list[dict]:
        return [
            {
                "turn": row["turn"],
                "seq": row["seq"],
                "name": row["name"],
                "payload": deepcopy(row["payload"]),
            }
            for row in self._rows.get(thread_id, [])
        ]

    async def delete_by_thread(self, thread_id: str) -> None:
        self._rows.pop(thread_id, None)
