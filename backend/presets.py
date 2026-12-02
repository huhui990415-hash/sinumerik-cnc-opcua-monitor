"""SINUTRAIN 4.95 专用点位预设。

节点路径来自本机 SINUTRAIN 4.95 HF1 的 SinumerikVars.xml（ns=2 命名空间），
已验证该文件中确实存在以下节点。数组型变量（如 actToolBasePos）在节点列表中没有
[u1,n] 下标，但在 OPC UA 客户端中可通过追加下标访问单个元素，读取时请先浏览确认。
"""

from __future__ import annotations

from backend.models import Tag

# 4.95 版本真实节点（ns=2），路径与旧模板不同
SINUTRAIN_495_TAGS: list[Tag] = [
    # ---- 主轴（4.95 使用 LogicalSpindle）----
    Tag(id="495_spindle_speed", name="主轴实际转速", node_id="ns=2;s=/Channel/LogicalSpindle/actSpeed",
        group="主轴", unit="r/min", decimals=0, color="#dc2626", note="4.95 路径；若为空改用 /Channel/Spindle/actSpeed"),
    Tag(id="495_spindle_load", name="主轴负载率", node_id="ns=2;s=/Channel/LogicalSpindle/driveLoad",
        group="主轴", unit="%", decimals=1, color="#ea580c", note="主轴驱动负载，近似反映扭矩"),
    Tag(id="495_spindle_dir", name="主轴旋转方向", node_id="ns=2;s=/Channel/LogicalSpindle/acSDir",
        group="主轴", unit="", decimals=0, color="#f97316", enabled=False),
    Tag(id="495_spindle_power", name="主轴功率", node_id="ns=2;s=/Channel/MachineAxis/aaPower[u1,4]",
        group="主轴", unit="kW", scale=0.001, decimals=2, color="#0891b2",
        note="4.95 中功率在 MachineAxis 下，第4个通常为电主轴；下标请按机床实际调整"),
    Tag(id="495_spindle_torque", name="主轴扭矩", node_id="ns=2;s=/Channel/MachineAxis/aaTorque[u1,4]",
        group="主轴", unit="N·m", decimals=1, color="#7c3aed", enabled=False,
        note="若驱动不提供该值，请改用负载率"),
    # ---- 进给轴位置（4.95 路径在 GeometricAxis）----
    Tag(id="495_axis_x_pos", name="X 轴实际位置", node_id="ns=2;s=/Channel/GeometricAxis/actToolBasePos[u1,1]",
        group="进给轴", unit="mm", decimals=3, color="#2563eb"),
    Tag(id="495_axis_y_pos", name="Y 轴实际位置", node_id="ns=2;s=/Channel/GeometricAxis/actToolBasePos[u1,2]",
        group="进给轴", unit="mm", decimals=3, color="#16a34a"),
    Tag(id="495_axis_z_pos", name="Z 轴实际位置", node_id="ns=2;s=/Channel/GeometricAxis/actToolBasePos[u1,3]",
        group="进给轴", unit="mm", decimals=3, color="#9333ea"),
    Tag(id="495_axis_x_meas", name="X 轴测量位置", node_id="ns=2;s=/Channel/MachineAxis/measPos1[u1,1]",
        group="进给轴", unit="mm", decimals=3, color="#60a5fa", enabled=False),
    Tag(id="495_axis_y_meas", name="Y 轴测量位置", node_id="ns=2;s=/Channel/MachineAxis/measPos1[u1,2]",
        group="进给轴", unit="mm", decimals=3, color="#4ade80", enabled=False),
    Tag(id="495_axis_z_meas", name="Z 轴测量位置", node_id="ns=2;s=/Channel/MachineAxis/measPos1[u1,3]",
        group="进给轴", unit="mm", decimals=3, color="#c084fc", enabled=False),
    Tag(id="495_axis_x_power", name="X 轴功率", node_id="ns=2;s=/Channel/MachineAxis/aaPower[u1,1]",
        group="进给轴", unit="kW", scale=0.001, decimals=2, color="#0ea5e9", enabled=False),
    Tag(id="495_axis_y_power", name="Y 轴功率", node_id="ns=2;s=/Channel/MachineAxis/aaPower[u1,2]",
        group="进给轴", unit="kW", scale=0.001, decimals=2, color="#14b8a6", enabled=False),
    Tag(id="495_axis_z_power", name="Z 轴功率", node_id="ns=2;s=/Channel/MachineAxis/aaPower[u1,3]",
        group="进给轴", unit="kW", scale=0.001, decimals=2, color="#8b5cf6", enabled=False),
    Tag(id="495_axis_x_torque", name="X 轴扭矩", node_id="ns=2;s=/Channel/MachineAxis/aaTorque[u1,1]",
        group="进给轴", unit="N·m", decimals=1, color="#6366f1", enabled=False),
    Tag(id="495_axis_y_torque", name="Y 轴扭矩", node_id="ns=2;s=/Channel/MachineAxis/aaTorque[u1,2]",
        group="进给轴", unit="N·m", decimals=1, color="#818cf8", enabled=False),
    Tag(id="495_axis_z_torque", name="Z 轴扭矩", node_id="ns=2;s=/Channel/MachineAxis/aaTorque[u1,3]",
        group="进给轴", unit="N·m", decimals=1, color="#a5b4fc", enabled=False),
    # ---- 加工状态 ----
    Tag(id="495_feed_rate", name="实际进给速度", node_id="ns=2;s=/Channel/GeometricAxis/actFeedRate[u1,1]",
        group="加工状态", unit="mm/min", decimals=1, color="#059669",
        note="4.95 路径在 GeometricAxis"),
    Tag(id="495_op_mode", name="操作方式", node_id="ns=2;s=/Bag/State/opMode",
        group="加工状态", unit="", decimals=0, color="#64748b", note="4.95 路径在 /Bag/State"),
    Tag(id="495_prog_status", name="程序运行状态", node_id="ns=2;s=/Channel/State/progStatus",
        group="加工状态", unit="", decimals=0, color="#64748b"),
    Tag(id="495_prog_name", name="当前程序名", node_id="ns=2;s=/Channel/ProgramInfo/progName",
        group="加工状态", unit="", decimals=0, color="#475569"),
    Tag(id="495_act_block", name="当前程序段", node_id="ns=2;s=/Channel/ProgramInfo/actBlock",
        group="加工状态", unit="", decimals=0, color="#475569", enabled=False),
    Tag(id="495_tool_no", name="当前刀具号", node_id="ns=2;s=/Channel/State/actTNumber",
        group="加工状态", unit="T", decimals=0, color="#b45309"),
    Tag(id="495_alarm", name="最近报警号", node_id="ns=2;s=/Nck/AlarmEvent/textIndex",
        group="加工状态", unit="", decimals=0, color="#dc2626"),
    Tag(id="495_r1", name="R1 用户参数", node_id="ns=2;s=/Channel/Parameter/R[u1,1]",
        group="R参数", unit="", decimals=3, color="#6366f1", enabled=False),
    Tag(id="495_r2", name="R2 用户参数", node_id="ns=2;s=/Channel/Parameter/R[u1,2]",
        group="R参数", unit="", decimals=3, color="#818cf8", enabled=False),
    Tag(id="495_r3", name="R3 用户参数", node_id="ns=2;s=/Channel/Parameter/R[u1,3]",
        group="R参数", unit="", decimals=3, color="#a5b4fc", enabled=False),
]


def clone_495_tags() -> list[Tag]:
    return [tag.model_copy(deep=True) for tag in SINUTRAIN_495_TAGS]
