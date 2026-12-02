"""本地 SINUMERIK OPC UA 模拟服务器。

用于在未连接真实 SINUMERIK / SINUTRAIN 时验证采集软件的数据链路。
本服务器暴露与默认点位模板一致的字符串 NodeId（ns=2;s=/Channel/...），
并周期性地生成仿真的主轴转速、负载、功率、各轴位置与速度数据。

运行：
    python simulator/sinumerik_sim.py --port 4841
"""
from __future__ import annotations

import argparse
import asyncio
import math
import sys
import time
from pathlib import Path

from asyncua import Server, ua

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.default_tags import DEFAULT_TAGS  # noqa: E402


def parse_node_id(node_id: str) -> tuple[int, str]:
    """解析 ns=<n>;s=<identifier> 形式的 NodeId。"""
    try:
        ns_part, id_part = node_id.split(";", 1)
        ns = int(ns_part.split("=", 1)[1])
        identifier = id_part.split("=", 1)[1]
        return ns, identifier
    except Exception:  # noqa: BLE001
        return 2, node_id


def initial_value(tag_id: str) -> float | str:
    """根据点位 ID 返回一个合理的初始值。"""
    defaults: dict[str, float | str] = {
        "spindle_speed": 0.0,
        "spindle_speed_set": 2500.0,
        "spindle_load": 0.0,
        "spindle_power": 0.0,
        "spindle_torque": 0.0,
        "axis_x_pos": 0.0,
        "axis_y_pos": 0.0,
        "axis_z_pos": 0.0,
        "axis_x_speed": 0.0,
        "axis_y_speed": 0.0,
        "axis_z_speed": 0.0,
        "axis_x_load": 0.0,
        "axis_y_load": 0.0,
        "axis_z_load": 0.0,
        "axis_x_power": 0.0,
        "axis_y_power": 0.0,
        "axis_z_power": 0.0,
        "feed_rate": 0.0,
        "feed_set": 1200.0,
        "op_mode": 3.0,
        "prog_status": 2.0,
        "prog_name": "SIM_TEST.MPF",
        "act_block": "N10 G01 X100 Y50 F1200",
        "tool_no": 1.0,
        "alarm_code": 0.0,
        "r1": 0.0,
        "r2": 0.0,
        "r3": 0.0,
    }
    return defaults.get(tag_id, 0.0)


class SimServer:
    def __init__(self, port: int = 4841, path: str = "/sinumerik") -> None:
        self.port = port
        self.endpoint = f"opc.tcp://0.0.0.0:{port}{path}"
        self.server = Server()
        self.variables: dict[str, ua.Node] = {}
        self.tag_ids: dict[str, str] = {}  # node_id_string -> tag_id

    async def setup(self) -> None:
        await self.server.init()
        self.server.set_endpoint(self.endpoint)
        self.server.set_server_name("SINUMERIK 840D sl Simulator (for testing)")
        # 默认模板使用 ns=2，注册命名空间直到下一个索引为 2
        while len(await self.server.get_namespace_array()) < 2:
            await self.server.register_namespace(f"placeholder-{len(await self.server.get_namespace_array())}")
        idx = await self.server.register_namespace("http://www.siemens.com/sinumerik")
        self.ns = idx

        root = self.server.nodes.objects
        folders: dict[str, ua.Node] = {}

        for tag in DEFAULT_TAGS:
            ns, identifier = parse_node_id(tag.node_id)
            if ns != idx:
                # 默认模板使用 ns=2，register_namespace 两次后通常即为 2
                print(f"[warn] 命名空间不匹配: 模板 ns={ns}, 实际 ns={idx}，按实际命名空间创建")
            node_id = ua.NodeId(identifier, idx)

            # 按路径创建层级文件夹，便于在客户端中浏览
            parts = identifier.strip("/").split("/")
            parent = root
            current_path = ""
            for part in parts[:-1]:
                current_path += "/" + part
                if current_path not in folders:
                    folder_id = ua.NodeId("sim_folder_" + current_path.replace("/", "_"), idx)
                    folders[current_path] = await parent.add_object(folder_id, part)
                parent = folders[current_path]

            value = initial_value(tag.id)
            var = await parent.add_variable(node_id, parts[-1], value)
            await var.set_writable()
            self.variables[tag.id] = var
            self.tag_ids[node_id.to_string()] = tag.id

        print(f"[sim] 已在 {self.endpoint} 启动，暴露 {len(self.variables)} 个变量（ns={idx}）")

    async def run(self) -> None:
        """周期性地更新仿真数据。"""
        start = time.time()
        while True:
            t = time.time() - start
            cycle = t % 40.0
            running = cycle < 32.0  # 8 秒待机，32 秒加工

            speed = 2400.0 + 180.0 * math.sin(t * 0.7) if running else 0.0
            load = (48.0 + 12.0 * math.sin(t * 1.1) + 5.0 * math.sin(t * 3.3)) if running else 0.0
            power = max(0.0, (speed / 2400.0) * 4.2 * (load / 100.0) * 1000.0)  # W
            feed = 1200.0 + 200.0 * math.sin(t * 0.5) if running else 0.0

            x = 50.0 * math.sin(t * 0.35)
            y = 30.0 * math.cos(t * 0.35)
            z = -10.0 + 5.0 * math.sin(t * 0.9)
            xs = 3000.0 * math.cos(t * 0.35) if running else 0.0
            ys = -1800.0 * math.sin(t * 0.35) if running else 0.0
            zs = 450.0 * math.cos(t * 0.9) if running else 0.0
            xload = 35.0 + 10.0 * math.sin(t * 0.8) if running else 0.0
            yload = 28.0 + 8.0 * math.cos(t * 0.7) if running else 0.0
            zload = 18.0 + 6.0 * math.sin(t * 1.3) if running else 0.0

            values: dict[str, float | str] = {
                "spindle_speed": speed,
                "spindle_load": load,
                "spindle_power": power,
                "spindle_torque": load * 0.8,
                "axis_x_pos": x,
                "axis_y_pos": y,
                "axis_z_pos": z,
                "axis_x_speed": xs,
                "axis_y_speed": ys,
                "axis_z_speed": zs,
                "axis_x_load": xload,
                "axis_y_load": yload,
                "axis_z_load": zload,
                "axis_x_power": power * 0.12,
                "axis_y_power": power * 0.09,
                "axis_z_power": power * 0.05,
                "feed_rate": feed,
                "op_mode": 3.0,
                "prog_status": 2.0 if running else 1.0,
                "prog_name": "SIM_TEST.MPF",
                "act_block": f"N{int(t) % 100 + 10} G01 X{int(x)} Y{int(y)} F1200",
                "tool_no": 3.0,
                "alarm_code": 0.0,
                "r1": t,
                "r2": load,
                "r3": power,
            }
            for tag_id, value in values.items():
                var = self.variables.get(tag_id)
                if var:
                    try:
                        await var.set_value(value)
                    except Exception:  # noqa: BLE001
                        pass
            await asyncio.sleep(0.2)

    async def serve(self) -> None:
        await self.setup()
        async with self.server:
            await self.run()


def main() -> None:
    parser = argparse.ArgumentParser(description="SINUMERIK OPC UA 模拟服务器")
    parser.add_argument("--port", type=int, default=4841, help="监听端口，默认 4841")
    parser.add_argument("--path", default="/sinumerik", help="端点路径，默认 /sinumerik")
    args = parser.parse_args()
    sim = SimServer(args.port, args.path)
    try:
        asyncio.run(sim.serve())
    except KeyboardInterrupt:
        print("\n[sim] 模拟服务器已停止")


if __name__ == "__main__":
    main()
