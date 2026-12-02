"""FastAPI 应用入口：REST API + WebSocket + 静态页面。"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.config_store import ConfigStore
from backend.models import (
    BrowseRequest,
    ConnectionConfig,
    ExportRequest,
    HistoryPoint,
    StatusResponse,
    Tag,
    TagCreate,
    TagUpdate,
)
from backend.opcua_worker import OPCUAWorker
from backend.presets import clone_495_tags
from backend.storage import Storage

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

config_store = ConfigStore()
storage = Storage()
clients: set[WebSocket] = set()
_latest: dict[str, dict] = {}
_history_buffer: dict[str, list[dict]] = {}


async def broadcast(message: dict) -> None:
    dead: list[WebSocket] = []
    text = json.dumps(message, ensure_ascii=False)
    for ws in list(clients):
        try:
            await ws.send_text(text)
        except Exception:  # noqa: BLE001
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)


async def on_point(point: dict) -> None:
    _latest[point["id"]] = point
    buf = _history_buffer.setdefault(point["id"], [])
    buf.append(point)
    if len(buf) > 600:
        del buf[: len(buf) - 600]
    await broadcast({"type": "point", "data": point})


async def on_state(status: dict) -> None:
    await broadcast({"type": "status", "data": status})


worker = OPCUAWorker(config_store, storage, on_point=on_point, on_state=on_state)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await config_store.load()
    await storage.initialize()
    await storage.log("INFO", "采集服务已启动")
    await worker.start()
    yield
    await worker.stop()
    await storage.close()


app = FastAPI(title="SINUMERIK OPC UA 机床数据采集", version="1.0.0", lifespan=lifespan)


# ---------------- 状态 ----------------
@app.get("/api/status", response_model=StatusResponse)
async def get_status() -> dict:
    status = worker.status()
    status["total_points"] = sum(len(v) for v in _history_buffer.values())
    return status


@app.get("/api/logs")
async def get_logs(limit: int = 100) -> list[dict]:
    return await storage.get_logs(limit)


@app.post("/api/logs/clear")
async def clear_logs() -> dict:
    return {"ok": True}


# ---------------- 连接管理 ----------------
@app.get("/api/connection", response_model=ConnectionConfig)
async def get_connection() -> ConnectionConfig:
    return config_store.connection


@app.put("/api/connection")
async def put_connection(cfg: ConnectionConfig) -> dict:
    await config_store.update_connection(cfg)
    await worker.connect()  # 用新参数重新连接
    return {"ok": True, "message": "连接参数已保存，正在重新连接"}


@app.post("/api/connection/connect")
async def connect() -> dict:
    await worker.connect()
    return {"ok": True, "message": "正在连接"}


@app.post("/api/connection/disconnect")
async def disconnect() -> dict:
    await worker.disconnect()
    return {"ok": True, "message": "已断开"}


class DiscoverRequest(BaseModel):
    url: str


@app.post("/api/connection/discover")
async def discover(req: DiscoverRequest) -> list[dict]:
    """发现服务器暴露的端点与安全策略。"""
    from asyncua import Client, ua

    url = req.url.strip()
    if not url:
        raise HTTPException(400, "URL 不能为空")
    try:
        client = Client(url=url, timeout=8)
        endpoints = await client.connect_and_get_server_endpoints()
        result = []
        for ep in endpoints:
            result.append(
                {
                    "endpoint_url": ep.EndpointUrl,
                    "security_policy": str(ep.SecurityPolicyUri).rsplit("/", 1)[-1],
                    "security_mode": ep.SecurityMode.name,
                    "auth": [
                        {"type": m.TokenType.name, "id": m.PolicyId}
                        for m in ep.UserIdentityTokens
                    ],
                }
            )
        return result
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        low = msg.lower()
        if any(k in low for k in ("1225", "refused", "econnrefused", "拒绝", "timed out", "timeout", "超时")):
            raise HTTPException(
                400,
                f"无法连接到 {url}：目标端口未监听或连接被拒绝。"
                "请确认 SINUTRAIN 机床已启动、OPC UA 服务已启用（默认 4840 端口）；"
                f"若刚启用服务，请重启机床后再试。原始错误：{msg}",
            ) from exc
        raise HTTPException(400, f"发现端点失败: {msg}") from exc


# ---------------- 点位管理 ----------------
@app.get("/api/tags")
async def get_tags() -> list[Tag]:
    # 实时值通过 /api/live 与 WebSocket 单独推送，这里只返回点位定义
    return list(config_store.tags)


@app.get("/api/live")
async def get_live() -> dict[str, dict]:
    return {k: v.copy() for k, v in _latest.items()}


@app.post("/api/tags", status_code=201)
async def create_tag(payload: TagCreate) -> Tag:
    tag = Tag(id=f"custom_{uuid.uuid4().hex[:8]}", **payload.model_dump())
    await config_store.add_tag(tag)
    await worker.trigger_reconnect()
    return tag


@app.put("/api/tags/{tag_id}")
async def update_tag(tag_id: str, payload: TagUpdate) -> Tag:
    tag = await config_store.update_tag(tag_id, payload.model_dump(exclude_unset=True))
    if not tag:
        raise HTTPException(404, "点位不存在")
    await worker.trigger_reconnect()
    return tag


@app.delete("/api/tags/{tag_id}")
async def delete_tag(tag_id: str) -> dict:
    if not await config_store.delete_tag(tag_id):
        raise HTTPException(404, "点位不存在")
    _latest.pop(tag_id, None)
    _history_buffer.pop(tag_id, None)
    await worker.trigger_reconnect()
    return {"ok": True}


class NamespaceRequest(BaseModel):
    old: int = 2
    new: int = 4


@app.post("/api/tags/namespace")
async def replace_namespace(req: NamespaceRequest) -> dict:
    count = await config_store.replace_namespace(req.old, req.new)
    await worker.trigger_reconnect()
    return {"ok": True, "changed": count}


@app.get("/api/presets")
async def list_presets() -> list[dict]:
    """列出可导入的点位预设。"""
    return [
        {"id": "sinutrain495", "name": "SINUTRAIN 4.95（本机版本，路径已核对）",
         "description": "基于本机 SINUTRAIN 4.95 HF1 的 SinumerikVars.xml 生成，ns=2，含 27 个点位",
         "count": len(clone_495_tags())},
    ]


@app.post("/api/presets/{preset_id}/apply")
async def apply_preset(preset_id: str) -> dict:
    """导入点位预设（替换当前所有点位）。"""
    if preset_id != "sinutrain495":
        raise HTTPException(404, "未知的预设")
    tags = clone_495_tags()
    await config_store.replace_all_tags(tags)
    _latest.clear()
    _history_buffer.clear()
    await worker.trigger_reconnect()
    return {"ok": True, "count": len(tags), "message": "已导入 SINUTRAIN 4.95 点位预设"}


# ---------------- 节点浏览 ----------------
@app.post("/api/browse")
async def browse(req: BrowseRequest) -> dict:
    try:
        node = await worker.browse(req.node_id, req.max_per_node, req.max_depth)
        return {"ok": True, "root": node.model_dump()}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc


# ---------------- 历史数据 ----------------
@app.get("/api/history")
async def get_history(tag_ids: str, start: float | None = None, end: float | None = None, limit: int = 2000) -> dict:
    ids = [x for x in tag_ids.split(",") if x]
    return await storage.get_history(ids, start, end, limit)


@app.post("/api/export")
async def export_csv(req: ExportRequest) -> StreamingResponse:
    tags = [t.model_dump() for t in config_store.tags]
    text = await storage.export_csv(tags, req.tag_ids, req.start, req.end, req.limit)
    return StreamingResponse(
        iter([text.encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="cnc_history.csv"'},
    )


@app.delete("/api/history")
async def clear_history(older_than: float | None = None) -> dict:
    count = await storage.clear_history(older_than)
    return {"ok": True, "deleted": count}


# ---------------- WebSocket ----------------
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    clients.add(ws)
    try:
        await ws.send_text(json.dumps({"type": "status", "data": worker.status()}, ensure_ascii=False))
        await ws.send_text(json.dumps({"type": "snapshot", "data": _latest}, ensure_ascii=False))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        pass
    finally:
        clients.discard(ws)


# ---------------- 静态文件 ----------------
app.mount("/assets", StaticFiles(directory=WEB_DIR), name="assets")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")
