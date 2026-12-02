"""OPC UA 采集工作器：连接、订阅、断线重连、地址空间浏览。"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Callable, Awaitable

from asyncua import Client, ua
from asyncua.common.subscription import Subscription

from backend.config_store import ConfigStore
from backend.models import BrowseNode, ConnectionConfig, Tag
from backend.storage import Storage

STATUS_NODE = ua.NodeId(2256, 0)  # Server_ServerStatus_CurrentTime


def normalize_value(value: Any) -> tuple[float | str | None, str]:
    """将 OPC UA 值转换为可显示的值与质量标记。"""
    if value is None:
        return None, "bad"
    if isinstance(value, ua.StatusCode):
        if not value.is_good():
            return None, "bad"
        return None, "good"
    if isinstance(value, bool):
        return float(value), "good"
    if isinstance(value, (int, float)):
        return float(value), "good"
    if isinstance(value, str):
        return value, "good"
    if isinstance(value, (bytes, bytearray)):
        try:
            return bytes(value).decode("utf-8", errors="replace"), "good"
        except Exception:  # noqa: BLE001
            return str(value), "good"
    if isinstance(value, (list, tuple)) or hasattr(value, "__iter__"):
        try:
            return ", ".join(str(v) for v in list(value)[:20]), "good"
        except Exception:  # noqa: BLE001
            return str(value), "good"
    try:
        return float(value), "good"
    except (TypeError, ValueError):
        return str(value), "good"


class _DataHandler:
    """订阅回调，把数据变更转发给 Worker。"""

    def __init__(self, worker: "OPCUAWorker") -> None:
        self.worker = worker

    def datachange_notification(self, node: Any, value: Any, data: Any) -> None:
        # 与主动轮询共用去重缓存，避免同一变化被推送两次
        key = node.nodeid.to_string()
        if self.worker._last_values.get(key) == value:
            return
        self.worker._last_values[key] = value
        self.worker.on_data_change(node, value)

    def status_change_notification(self, status: Any) -> None:
        print(f"[opcua] 订阅状态变化: {status}")


class OPCUAWorker:
    def __init__(
        self,
        config_store: ConfigStore,
        storage: Storage,
        on_point: Callable[[dict], Awaitable[None]] | None = None,
        on_state: Callable[[dict], Awaitable[None]] | None = None,
    ) -> None:
        self.config_store = config_store
        self.storage = storage
        self.on_point = on_point
        self.on_state = on_state

        self.client: Client | None = None
        self.subscription: Subscription | None = None
        self._sub_handles: list[Any] = []
        self._node_tag_map: dict[str, Tag] = {}
        self._poll_nodes: list[Any] = []          # 主动轮询的节点列表（订阅不推送时的兜底）
        self._poll_interval: float = 0.2          # 轮询周期（秒）
        self._last_values: dict[str, Any] = {}    # 上次值缓存，避免重复推送
        self._poll_task: asyncio.Task | None = None
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._wake = asyncio.Event()

        self.state = "disconnected"
        self.message = ""
        self.endpoint = ""
        self.connected_at: float | None = None
        self.last_data_at: float | None = None
        self.subscribed_tags = 0
        self.total_points = 0
        self._want_connected = True  # 软件启动后默认尝试连接
        self._health_failures = 0

    # ---------------- 生命周期 ----------------
    async def start(self) -> None:
        self._stop.clear()
        self._task = asyncio.create_task(self._supervisor(), name="opcua-supervisor")

    async def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self._disconnect()

    async def connect(self) -> None:
        """手动请求连接（若已连接则先断开）。"""
        await self._disconnect()
        self._want_connected = True
        self._health_failures = 0
        self._wake.set()

    async def disconnect(self) -> None:
        """手动断开，并暂停自动重连。"""
        self._want_connected = False
        await self._disconnect()
        await self._publish_state("disconnected", "已手动断开连接")

    async def trigger_reconnect(self) -> None:
        """点位配置变更后重载订阅。"""
        if self.state == "connected":
            await self._resubscribe()
        else:
            self._wake.set()

    async def _supervisor(self) -> None:
        """监控连接状态，按需要进行连接或重连。"""
        cfg = self.config_store.connection
        self.endpoint = cfg.endpoint
        attempt = 0
        while not self._stop.is_set():
            cfg = self.config_store.connection
            if self.state != "connected" and self._want_connected:
                if cfg.auto_reconnect or attempt == 0:
                    attempt += 1
                    await self._publish_state("connecting", f"正在连接 {cfg.endpoint}（第 {attempt} 次）")
                    try:
                        await self._connect_once(cfg)
                        attempt = 0
                        self._health_failures = 0
                        await self._publish_state("connected", "连接成功", connected_at=time.time())
                        continue
                    except Exception as exc:  # noqa: BLE001
                        await self._publish_state("error", f"连接失败: {exc}")
                        await self.storage.log("ERROR", f"连接 {cfg.endpoint} 失败: {exc}")
                else:
                    await self._publish_state("disconnected", "未连接")
            elif self.state == "connected":
                healthy = await self.health_check()
                if not healthy:
                    self._health_failures += 1
                    if self._health_failures >= 2:
                        await self.storage.log("WARNING", "检测到与服务器的连接中断，正在重连")
                        await self._disconnect()
                        await self._publish_state("error", "连接中断，正在重连")
                        self._health_failures = 0
                else:
                    self._health_failures = 0
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=2.0)
                self._wake.clear()
            except asyncio.TimeoutError:
                pass

    async def _connect_once(self, cfg: ConnectionConfig) -> None:
        client = Client(url=cfg.endpoint, timeout=20)
        # 安全策略配置
        if cfg.security_policy and cfg.security_policy != "None":
            # SINUMERIK 要求客户端证书里的 ApplicationUri 与会话一致，
            # 未手动指定证书时自动生成合规证书。
            cert_path = cfg.client_cert
            key_path = cfg.client_key
            if not cert_path or not key_path:
                from backend.cert_helper import ensure_client_cert

                cert_path, key_path = ensure_client_cert()
            # asyncua 2.x: set_security_string 需要 "Policy,Mode,cert,key[,server_cert]"
            # server_cert 留空时必须省略第 5 段，否则空字符串会被当成证书路径解析失败。
            parts = [
                cfg.security_policy,
                cfg.security_mode if cfg.security_mode and cfg.security_mode != "None" else "Sign",
                cert_path,
                key_path,
            ]
            if cfg.server_cert:
                parts.append(cfg.server_cert)
            await client.set_security_string(",".join(parts))
        if cfg.auth == "username" and cfg.username:
            client.set_user(cfg.username)
            client.set_password(cfg.password)

        await client.connect()
        self.client = client
        self.endpoint = cfg.endpoint
        self.connected_at = time.time()
        await self._resubscribe()
        await self.storage.log("INFO", f"已连接 OPC UA 服务器: {cfg.endpoint}")

    async def _disconnect(self) -> None:
        if self._poll_task:
            self._poll_task.cancel()
            self._poll_task = None
        self._poll_nodes = []
        self._last_values = {}
        self.subscription = None
        self._sub_handles = []
        self._node_tag_map = {}
        self.subscribed_tags = 0
        client = self.client
        self.client = None
        if client is not None:
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
        self.connected_at = None

    async def _resubscribe(self) -> None:
        if not self.client:
            return
        if self.subscription:
            try:
                await self.subscription.delete()
            except Exception:  # noqa: BLE001
                pass
            self.subscription = None
        self._sub_handles = []
        self._node_tag_map = {}

        enabled = [t for t in self.config_store.tags if t.enabled]
        nodes: list[Any] = []
        for tag in enabled:
            try:
                node = self.client.get_node(ua.NodeId.from_string(tag.node_id))
                # 验证节点存在且可读
                await node.read_node_class()
                nodes.append(node)
                self._node_tag_map[node.nodeid.to_string()] = tag
            except Exception as exc:  # noqa: BLE001
                await self.storage.log("WARNING", f"点位 [{tag.name}] 节点无效 {tag.node_id}: {exc}")

        if nodes:
            handler = _DataHandler(self)
            try:
                self.subscription = await self.client.create_subscription(200, handler)
                interval = min((t.sample_interval for t in enabled), default=200)
                self._sub_handles = await self.subscription.subscribe_data_change(
                    nodes, queuesize=1, sampling_interval=interval
                )
                # 主动读一次初值（写入缓存，避免轮询首轮重复推送）
                for node in nodes:
                    try:
                        value = await node.read_value()
                        self._last_values[node.nodeid.to_string()] = value
                        self.on_data_change(node, value)
                    except Exception:  # noqa: BLE001
                        pass
            except Exception as exc:  # noqa: BLE001
                await self.storage.log("ERROR", f"创建订阅失败: {exc}")
                raise
        self.subscribed_tags = len(nodes)
        # 主动轮询：SINUTRAIN 等仿真服务端的订阅机制常常不推送 DataChange，
        # 因此用批量 read_values 定时读取作为兜底，确保实时值跟得上机床变化。
        self._poll_nodes = nodes
        self._poll_interval = max(0.05, min((t.sample_interval for t in enabled), default=200) / 1000.0)
        self._start_poller()
        await self._publish_state(self.state, self.message)

    # ---------------- 主动轮询 ----------------
    def _start_poller(self) -> None:
        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()
        if self._poll_nodes:
            self._poll_task = asyncio.create_task(self._poll_loop(), name="opcua-poller")

    async def _poll_loop(self) -> None:
        """定时批量读取所有点位，值变化时走统一的数据回调。"""
        interval = self._poll_interval
        while not self._stop.is_set():
            client = self.client
            if not client or self.state != "connected" or not self._poll_nodes:
                await asyncio.sleep(0.5)
                continue
            try:
                values = await client.read_values(self._poll_nodes)
                for node, value in zip(self._poll_nodes, values):
                    nid = node.nodeid.to_string()
                    key = nid
                    # 与上次值比较：相同则跳过，避免无意义写库/推送
                    if key in self._last_values and self._last_values[key] == value:
                        continue
                    self._last_values[key] = value
                    self.on_data_change(node, value)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                # 轮询失败不致命，健康检查会处理断线重连
                pass
            await asyncio.sleep(interval)

    # ---------------- 数据回调 ----------------
    def on_data_change(self, node: Any, value: Any) -> None:
        tag = self._node_tag_map.get(node.nodeid.to_string())
        if tag is None:
            return
        raw, quality = normalize_value(value)
        ts = time.time()
        display: float | str | None = raw
        numeric: float | None = None
        if isinstance(raw, (int, float)):
            numeric = round(float(raw) * tag.scale + tag.offset, max(0, min(6, tag.decimals)))
            display = numeric
        self.last_data_at = ts
        self.total_points += 1
        if numeric is not None:
            asyncio.create_task(self.storage.add_point(tag.id, ts, numeric, quality))
        if self.on_point:
            asyncio.create_task(
                self.on_point(
                    {
                        "id": tag.id,
                        "name": tag.name,
                        "group": tag.group,
                        "unit": tag.unit,
                        "value": display,
                        "quality": quality,
                        "ts": ts,
                    }
                )
            )

    # ---------------- 状态与浏览 ----------------
    async def _publish_state(
        self, state: str, message: str, connected_at: float | None = None
    ) -> None:
        self.state = state
        self.message = message
        if connected_at is not None:
            self.connected_at = connected_at
        if self.on_state:
            try:
                await self.on_state(self.status())
            except Exception:  # noqa: BLE001
                pass

    def status(self) -> dict:
        return {
            "state": self.state,
            "endpoint": self.endpoint or self.config_store.connection.endpoint,
            "message": self.message,
            "connected_at": self.connected_at,
            "last_data_at": self.last_data_at,
            "subscribed_tags": self.subscribed_tags,
            "total_points": self.total_points,
        }

    async def browse(self, node_id: str = "", max_per_node: int = 200, max_depth: int = 3) -> BrowseNode:
        if not self.client:
            raise RuntimeError("尚未连接 OPC UA 服务器，无法浏览节点")
        target = ua.NodeId.from_string(node_id) if node_id else ua.NodeId(85, 0)  # Objects 文件夹
        node = self.client.get_node(target)
        return await self._browse_node(node, max_per_node, max_depth, 0)

    async def _browse_node(self, node: Any, per_node: int, max_depth: int, depth: int) -> BrowseNode:
        try:
            node_class = await node.read_node_class()
            bn = await node.read_browse_name()
            class_name = node_class.name.replace("NodeClass", "")
            data_type = ""
            readable = False
            value = None
            if node_class == ua.NodeClass.Variable:
                try:
                    dt = await node.read_data_type()
                    data_type = dt.to_string() if hasattr(dt, "to_string") else str(dt)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    value, _ = normalize_value(await node.read_value())
                    readable = True
                except Exception:  # noqa: BLE001
                    pass
            children: list[BrowseNode] = []
            if depth < max_depth:
                refs = await node.get_children()
                for child in refs[:per_node]:
                    try:
                        children.append(await self._browse_node(child, per_node, max_depth, depth + 1))
                    except Exception:  # noqa: BLE001
                        continue
            return BrowseNode(
                node_id=node.nodeid.to_string(),
                name=bn.Name,
                node_class=class_name,
                data_type=data_type,
                children=children,
                has_children=bool(children),
                readable=readable,
                value=value,
            )
        except Exception as exc:  # noqa: BLE001
            return BrowseNode(node_id=node.nodeid.to_string(), name=f"<读取失败: {exc}>", node_class="Unknown")

    async def health_check(self) -> bool:
        """检查服务端是否仍然存活。"""
        if not self.client:
            return False
        try:
            await self.client.get_node(STATUS_NODE).read_value()
            return True
        except Exception:  # noqa: BLE001
            return False
