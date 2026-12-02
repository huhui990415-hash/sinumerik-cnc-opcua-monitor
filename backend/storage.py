"""基于 SQLite 的时序数据存储。"""
from __future__ import annotations

import asyncio
import csv
import io
import time
from pathlib import Path

import aiosqlite

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_FILE = DATA_DIR / "history.db"


class Storage:
    def __init__(self) -> None:
        self.db: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()
        self._buffer: list[tuple[str, float, float | None, str]] = []
        self._flush_task: asyncio.Task | None = None

    async def initialize(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.db = await aiosqlite.connect(DB_FILE)
        await self.db.execute("PRAGMA journal_mode=WAL")
        await self.db.execute("PRAGMA synchronous=NORMAL")
        await self.db.execute(
            """CREATE TABLE IF NOT EXISTS points (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   tag_id TEXT NOT NULL,
                   ts REAL NOT NULL,
                   value REAL,
                   quality TEXT NOT NULL DEFAULT 'good'
               )"""
        )
        await self.db.execute("CREATE INDEX IF NOT EXISTS idx_points_tag_ts ON points(tag_id, ts)")
        await self.db.execute(
            """CREATE TABLE IF NOT EXISTS logs (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   ts REAL NOT NULL,
                   level TEXT NOT NULL,
                   message TEXT NOT NULL
               )"""
        )
        await self.db.commit()
        self._flush_task = asyncio.create_task(self._flush_loop())

    async def close(self) -> None:
        await self.flush()
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
        if self.db:
            await self.db.close()
            self.db = None

    async def add_point(self, tag_id: str, ts: float, value: float | None, quality: str = "good") -> None:
        """写入内存缓冲区，由后台任务批量落库，降低 SQLite 写入压力。"""
        self._buffer.append((tag_id, ts, value, quality))

    async def _flush_loop(self) -> None:
        while True:
            await asyncio.sleep(1.0)
            try:
                await self.flush()
            except Exception as exc:  # noqa: BLE001
                print(f"[storage] 写入失败: {exc}")

    async def flush(self) -> None:
        if not self._buffer or not self.db:
            return
        async with self._lock:
            batch, self._buffer = self._buffer, []
            await self.db.executemany(
                "INSERT INTO points(tag_id, ts, value, quality) VALUES (?, ?, ?, ?)", batch
            )
            await self.db.commit()

    async def log(self, level: str, message: str) -> None:
        if not self.db:
            return
        async with self._lock:
            await self.db.execute(
                "INSERT INTO logs(ts, level, message) VALUES (?, ?, ?)", (time.time(), level, message)
            )
            await self.db.commit()

    async def get_logs(self, limit: int = 100) -> list[dict]:
        if not self.db:
            return []
        await self.flush()
        async with self.db.execute(
            "SELECT ts, level, message FROM logs ORDER BY id DESC LIMIT ?", (limit,)
        ) as cur:
            rows = await cur.fetchall()
        return [{"ts": r[0], "level": r[1], "message": r[2]} for r in rows]

    async def get_history(
        self,
        tag_ids: list[str] | None = None,
        start: float | None = None,
        end: float | None = None,
        limit: int = 5000,
    ) -> dict[str, list[dict]]:
        if not self.db:
            return {}
        await self.flush()
        result: dict[str, list[dict]] = {}
        ids = tag_ids or []
        if not ids:
            return result
        placeholders = ",".join("?" for _ in ids)
        sql = f"SELECT tag_id, ts, value, quality FROM points WHERE tag_id IN ({placeholders})"
        params: list = list(ids)
        if start is not None:
            sql += " AND ts >= ?"
            params.append(start)
        if end is not None:
            sql += " AND ts <= ?"
            params.append(end)
        sql += " AND id IN (SELECT id FROM points"
        inner = f" WHERE tag_id IN ({placeholders})"
        inner_params: list = list(ids)
        if start is not None:
            inner += " AND ts >= ?"
            inner_params.append(start)
        if end is not None:
            inner += " AND ts <= ?"
            inner_params.append(end)
        inner += " ORDER BY id DESC LIMIT ?)"
        inner_params.append(limit)
        sql += inner + " ORDER BY ts ASC"
        params.extend(inner_params)
        async with self.db.execute(sql, params) as cur:
            rows = await cur.fetchall()
        for tag_id in ids:
            result[tag_id] = []
        for tag_id, ts, value, quality in rows:
            result.setdefault(tag_id, []).append({"ts": ts, "value": value, "quality": quality})
        return result

    async def export_csv(
        self,
        tags: list[dict],
        tag_ids: list[str] | None = None,
        start: float | None = None,
        end: float | None = None,
        limit: int = 10000,
    ) -> str:
        ids = tag_ids or [t["id"] for t in tags]
        history = await self.get_history(ids, start, end, limit)
        names = {t["id"]: t["name"] for t in tags}
        units = {t["id"]: t["unit"] for t in tags}
        buf = io.StringIO(newline="")
        writer = csv.writer(buf)
        header = ["time", "timestamp"]
        for tid in ids:
            header.append(f"{names.get(tid, tid)} ({units.get(tid, '')})".strip())
        writer.writerow(header)
        all_ts = sorted({p["ts"] for points in history.values() for p in points})
        series = {
            tid: {round(p["ts"], 3): p["value"] for p in history.get(tid, [])}
            for tid in ids
        }
        for ts in all_ts:
            row = [time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)), round(ts, 3)]
            for tid in ids:
                row.append(series[tid].get(round(ts, 3), ""))
            writer.writerow(row)
        return buf.getvalue()

    async def clear_history(self, older_than: float | None = None) -> int:
        if not self.db:
            return 0
        async with self._lock:
            cur = await self.db.execute(
                "DELETE FROM points WHERE (? IS NULL OR ts < ?)", (older_than, older_than)
            )
            count = cur.rowcount
            await self.db.commit()
            return count if count > 0 else 0
