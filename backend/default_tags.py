"""SINUMERIK 840D sl / 828D 常用 OPC UA 点位模板。

说明：
- 西门子 NC 变量在 OPC UA 地址空间中通常以字符串 NodeId 暴露，路径形如
  "/Channel/Spindle/actSpeed[u1]"，命名空间索引取决于服务器配置（常见为 2，
  部分版本为 4）。本模板统一使用 ns=2;s=...，可在界面中一键批量替换命名空间。
- 主轴扭矩在多数系统中没有直接的 NC 变量，常用主轴负载率 driveLoad（%）
  或驱动功率 aaPower（W）间接反映；模板中两者都列出，用户可自行增删。
- 数组下标 [u1] 表示通道 1，[u1,1]/[u1,2]/[u1,3] 一般对应第 1/2/3 轴，
  具体轴序请以机床实际配置为准。
"""

from __future__ import annotations

from backend.models import Tag

DEFAULT_TAGS: list[Tag] = [
    # ---- 主轴 ----
    Tag(id="spindle_speed", name="主轴实际转速", node_id="ns=2;s=/Channel/Spindle/actSpeed[u1]",
        group="主轴", unit="r/min", decimals=0, color="#dc2626", note="S1 主轴实际转速"),
    Tag(id="spindle_speed_set", name="主轴设定转速", node_id="ns=2;s=/Channel/Spindle/setSpeed[u1]",
        group="主轴", unit="r/min", decimals=0, color="#f97316", note="S1 主轴编程转速"),
    Tag(id="spindle_load", name="主轴负载率", node_id="ns=2;s=/Channel/Spindle/driveLoad[u1]",
        group="主轴", unit="%", decimals=1, color="#ea580c", note="主轴驱动负载百分比，可近似反映切削扭矩"),
    Tag(id="spindle_power", name="主轴功率", node_id="ns=2;s=/Channel/Spindle/aaPower[u1]",
        group="主轴", unit="kW", scale=0.001, decimals=2, color="#0891b2", note="原始单位 W，模板按 W→kW 缩放"),
    Tag(id="spindle_torque", name="主轴扭矩", node_id="ns=2;s=/Channel/Spindle/aaTorque[u1]",
        group="主轴", unit="N·m", decimals=1, color="#7c3aed", enabled=False,
        note="部分系统/驱动不提供该变量，默认关闭；可改用负载率或功率估算"),
    # ---- 进给轴 ----
    Tag(id="axis_x_pos", name="X 轴实际位置", node_id="ns=2;s=/Channel/GeometricAxis/actToolBasePos[u1,1]",
        group="进给轴", unit="mm", decimals=3, color="#2563eb"),
    Tag(id="axis_y_pos", name="Y 轴实际位置", node_id="ns=2;s=/Channel/GeometricAxis/actToolBasePos[u1,2]",
        group="进给轴", unit="mm", decimals=3, color="#16a34a"),
    Tag(id="axis_z_pos", name="Z 轴实际位置", node_id="ns=2;s=/Channel/GeometricAxis/actToolBasePos[u1,3]",
        group="进给轴", unit="mm", decimals=3, color="#9333ea"),
    Tag(id="axis_x_speed", name="X 轴实际速度", node_id="ns=2;s=/Channel/MachineAxis/actSpeed[u1,1]",
        group="进给轴", unit="m/min", decimals=2, color="#60a5fa", enabled=False),
    Tag(id="axis_y_speed", name="Y 轴实际速度", node_id="ns=2;s=/Channel/MachineAxis/actSpeed[u1,2]",
        group="进给轴", unit="m/min", decimals=2, color="#4ade80", enabled=False),
    Tag(id="axis_z_speed", name="Z 轴实际速度", node_id="ns=2;s=/Channel/MachineAxis/actSpeed[u1,3]",
        group="进给轴", unit="m/min", decimals=2, color="#c084fc", enabled=False),
    Tag(id="axis_x_load", name="X 轴负载", node_id="ns=2;s=/Channel/MachineAxis/driveLoad[u1,1]",
        group="进给轴", unit="%", decimals=1, color="#3b82f6", enabled=False),
    Tag(id="axis_y_load", name="Y 轴负载", node_id="ns=2;s=/Channel/MachineAxis/driveLoad[u1,2]",
        group="进给轴", unit="%", decimals=1, color="#22c55e", enabled=False),
    Tag(id="axis_z_load", name="Z 轴负载", node_id="ns=2;s=/Channel/MachineAxis/driveLoad[u1,3]",
        group="进给轴", unit="%", decimals=1, color="#a855f7", enabled=False),
    Tag(id="axis_x_power", name="X 轴功率", node_id="ns=2;s=/Channel/MachineAxis/aaPower[u1,1]",
        group="进给轴", unit="kW", scale=0.001, decimals=2, color="#0ea5e9", enabled=False),
    Tag(id="axis_y_power", name="Y 轴功率", node_id="ns=2;s=/Channel/MachineAxis/aaPower[u1,2]",
        group="进给轴", unit="kW", scale=0.001, decimals=2, color="#14b8a6", enabled=False),
    Tag(id="axis_z_power", name="Z 轴功率", node_id="ns=2;s=/Channel/MachineAxis/aaPower[u1,3]",
        group="进给轴", unit="kW", scale=0.001, decimals=2, color="#8b5cf6", enabled=False),
    # ---- 加工状态 ----
    Tag(id="feed_rate", name="实际进给速度", node_id="ns=2;s=/Channel/State/actFeedRate[u1]",
        group="加工状态", unit="mm/min", decimals=1, color="#059669"),
    Tag(id="feed_set", name="设定进给速度", node_id="ns=2;s=/Channel/State/progFeedRate[u1]",
        group="加工状态", unit="mm/min", decimals=1, color="#84cc16", enabled=False),
    Tag(id="op_mode", name="操作方式", node_id="ns=2;s=/Channel/State/opMode[u1]",
        group="加工状态", unit="", decimals=0, color="#64748b", note="1=手动, 2=MDA, 3=自动"),
    Tag(id="prog_status", name="程序运行状态", node_id="ns=2;s=/Channel/State/progStatus[u1]",
        group="加工状态", unit="", decimals=0, color="#64748b", note="0=复位, 1=停止, 2=运行, 3=中断"),
    Tag(id="prog_name", name="当前程序名", node_id="ns=2;s=/Channel/ProgramInfo/progName[u1]",
        group="加工状态", unit="", decimals=0, color="#475569"),
    Tag(id="act_block", name="当前程序段", node_id="ns=2;s=/Channel/ProgramInfo/actBlock[u1]",
        group="加工状态", unit="", decimals=0, color="#475569", enabled=False),
    Tag(id="tool_no", name="当前刀具号", node_id="ns=2;s=/Channel/State/actTNumber[u1]",
        group="加工状态", unit="T", decimals=0, color="#b45309"),
    Tag(id="alarm_code", name="最近报警号", node_id="ns=2;s=/Nck/LastAlarm/textIndex[u1]",
        group="加工状态", unit="", decimals=0, color="#dc2626"),
    # ---- R 参数（用户自定义数据常用）----
    Tag(id="r1", name="R1 用户参数", node_id="ns=2;s=/Channel/Parameter/R[u1,1]",
        group="R参数", unit="", decimals=3, color="#6366f1", enabled=False,
        note="机床厂家常把温度、压力、计数等外部数据映射到 R 参数"),
    Tag(id="r2", name="R2 用户参数", node_id="ns=2;s=/Channel/Parameter/R[u1,2]",
        group="R参数", unit="", decimals=3, color="#818cf8", enabled=False),
    Tag(id="r3", name="R3 用户参数", node_id="ns=2;s=/Channel/Parameter/R[u1,3]",
        group="R参数", unit="", decimals=3, color="#a5b4fc", enabled=False),
]


def clone_default_tags() -> list[Tag]:
    """返回默认点位的独立副本。"""
    return [tag.model_copy(deep=True) for tag in DEFAULT_TAGS]
