"""Pydantic 数据模型。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ConnectionConfig(BaseModel):
    """OPC UA 服务器连接参数。"""

    endpoint: str = "opc.tcp://127.0.0.1:4840/sinumerik"
    security_policy: str = "None"  # None, Basic128Rsa15, Basic256, Basic256Sha256, Aes128_Sha256_RsaOaep
    security_mode: str = "None"  # None, Sign, SignAndEncrypt
    auth: Literal["anonymous", "username"] = "anonymous"
    username: str = ""
    password: str = ""
    client_cert: str = ""
    client_key: str = ""
    server_cert: str = ""
    auto_reconnect: bool = True
    reconnect_interval: int = Field(default=5, ge=1, le=120)


class Tag(BaseModel):
    """一个采集点位。node_id 为完整 OPC UA NodeId 字符串，如 ns=2;s=/Channel/Spindle/actSpeed。"""

    id: str
    name: str
    node_id: str
    enabled: bool = True
    group: str = "其他"
    unit: str = ""
    scale: float = 1.0
    offset: float = 0.0
    decimals: int = 2
    sample_interval: int = Field(default=200, ge=50, le=10000)
    color: str = "#2563eb"
    note: str = ""


class TagCreate(BaseModel):
    name: str
    node_id: str
    enabled: bool = True
    group: str = "其他"
    unit: str = ""
    scale: float = 1.0
    offset: float = 0.0
    decimals: int = 2
    sample_interval: int = Field(default=200, ge=50, le=10000)
    color: str = "#2563eb"
    note: str = ""


class TagUpdate(BaseModel):
    name: str | None = None
    node_id: str | None = None
    enabled: bool | None = None
    group: str | None = None
    unit: str | None = None
    scale: float | None = None
    offset: float | None = None
    decimals: int | None = None
    sample_interval: int | None = None
    color: str | None = None
    note: str | None = None


class BrowseRequest(BaseModel):
    node_id: str = ""  # 为空则浏览 Objects 根节点
    max_per_node: int = 200
    max_depth: int = 3


class BrowseNode(BaseModel):
    node_id: str
    name: str
    node_class: str
    data_type: str = ""
    children: list["BrowseNode"] = Field(default_factory=list)
    has_children: bool = False
    readable: bool = False
    value: Any = None


BrowseNode.model_rebuild()


class HistoryPoint(BaseModel):
    ts: float
    value: float | None
    quality: str = "good"


class ExportRequest(BaseModel):
    tag_ids: list[str] = Field(default_factory=list)
    start: float | None = None
    end: float | None = None
    limit: int = 10000


class StatusResponse(BaseModel):
    state: str
    endpoint: str
    message: str = ""
    connected_at: float | None = None
    last_data_at: float | None = None
    subscribed_tags: int = 0
    total_points: int = 0
    server_time: str = ""
