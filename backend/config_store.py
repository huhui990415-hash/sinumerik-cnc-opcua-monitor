"""连接参数与点位配置的 JSON 持久化。"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from backend.default_tags import clone_default_tags
from backend.models import ConnectionConfig, Tag

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CONFIG_FILE = DATA_DIR / "config.json"


class ConfigStore:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self.connection = ConnectionConfig()
        self.tags: list[Tag] = []
        DATA_DIR.mkdir(parents=True, exist_ok=True)

    async def load(self) -> None:
        async with self._lock:
            if CONFIG_FILE.exists():
                try:
                    raw = json.loads(await asyncio.to_thread(CONFIG_FILE.read_text, "utf-8"))
                    self.connection = ConnectionConfig(**raw.get("connection", {}))
                    tags_raw = raw.get("tags")
                    self.tags = [Tag(**t) for t in tags_raw] if isinstance(tags_raw, list) else []
                except Exception as exc:  # noqa: BLE001 - 配置损坏时回退默认值
                    print(f"[config] 读取配置失败，使用默认配置: {exc}")
                    self.connection = ConnectionConfig()
                    self.tags = []
            if not self.tags:
                self.tags = clone_default_tags()
                await self._save_unlocked()

    async def save(self) -> None:
        async with self._lock:
            await self._save_unlocked()

    async def _save_unlocked(self) -> None:
        payload = {
            "connection": self.connection.model_dump(),
            "tags": [t.model_dump() for t in self.tags],
        }
        tmp = CONFIG_FILE.with_suffix(".json.tmp")
        await asyncio.to_thread(tmp.write_text, json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
        await asyncio.to_thread(tmp.replace, CONFIG_FILE)

    async def update_connection(self, cfg: ConnectionConfig) -> None:
        async with self._lock:
            self.connection = cfg
            await self._save_unlocked()

    async def add_tag(self, tag: Tag) -> None:
        async with self._lock:
            self.tags.append(tag)
            await self._save_unlocked()

    async def update_tag(self, tag_id: str, changes: dict) -> Tag | None:
        async with self._lock:
            for tag in self.tags:
                if tag.id == tag_id:
                    updated = tag.model_copy(update={k: v for k, v in changes.items() if v is not None})
                    idx = self.tags.index(tag)
                    self.tags[idx] = updated
                    await self._save_unlocked()
                    return updated
            return None

    async def replace_all_tags(self, tags: list[Tag]) -> None:
        """用给定的点位列表替换当前所有点位。"""
        async with self._lock:
            self.tags = list(tags)
            await self._save_unlocked()

    async def delete_tag(self, tag_id: str) -> bool:
        async with self._lock:
            before = len(self.tags)
            self.tags = [t for t in self.tags if t.id != tag_id]
            await self._save_unlocked()
            return len(self.tags) != before

    async def replace_namespace(self, old: int, new: int) -> int:
        """批量替换所有点位 NodeId 的命名空间索引，返回替换数量。"""
        import re

        async with self._lock:
            pattern = re.compile(rf"^ns={old};")
            count = 0
            for tag in self.tags:
                new_node_id, n = pattern.subn(f"ns={new};", tag.node_id)
                if n:
                    tag.node_id = new_node_id
                    count += 1
            await self._save_unlocked()
            return count
