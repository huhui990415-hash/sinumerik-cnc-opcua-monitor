# SINUMERIK OPC UA 机床数据采集与监控系统

一套基于 Python 的 OPC UA 客户端软件，用于采集西门子 SINUMERIK 840D sl / 828D 数控系统的  
主轴转速、进给轴位置、速度、主轴功率、负载（扭矩）、程序状态、刀具号、报警等实时数据，  
并提供 Web 监控界面、实时曲线、历史数据存储与 CSV 导出。

本机安装的 SINUTRAIN 可作为测试环境，验证整条采集链路。

---

## 一、功能特性

- **OPC UA 采集**：订阅（Subscription）+ 主动轮询双机制——订阅实时推送，同时对订阅不推送的服务端（如 SINUTRAIN）以可配置周期主动批量读取兜底，确保实时值跟得上机床变化；支持匿名 / 用户名密码认证、4 种安全策略、断线自动重连
- **实时数据**：WebSocket 推送，秒级刷新，支持 8 个关键指标卡片 + 全部点位实时表格
- **实时曲线**：Canvas 绘制，多曲线叠加，可选时间窗口（1/5/15 分钟），支持暂停
- **点位管理**：可视化增删改点位，支持缩放系数（如功率 W→kW）、偏移量、小数位、采样周期、颜色
- **节点浏览**：浏览 OPC UA 服务器地址空间树，一键将变量加入采集点位
- **历史数据**：SQLite 持久化，历史查询与曲线回放，CSV 导出
- **命名空间适配**：一键批量替换 NodeId 命名空间索引（如 ns=2 改为 ns=4），适配不同系统版本
- **本地模拟器**：内置 SINUMERIK 风格 OPC UA 模拟服务器，无需真实机床即可测试

---

## 二、快速开始（用模拟器测试，推荐先跑通）

### 1. 环境要求

- Windows 10/11，Python 3.10+（本项目已用 Python 3.13 验证）
- 首次使用需安装依赖（若已创建 `.venv` 可跳过）：

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

### 2. 启动模拟服务器（终端 1）

双击 `start_simulator.bat`，或命令行运行：

```bash
.venv\Scripts\python.exe -u simulator/sinumerik_sim.py --port 4841
```

它会暴露 28 个与默认点位一致的变量，并周期性生成仿真的加工数据（约 32 秒加工 + 8 秒待机循环）。

### 3. 启动采集软件（终端 2）

双击 `start.bat`，或命令行运行：

```bash
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 \*\*<http://127.0.0.1:8000\*\*。>

### 4. 连接到模拟器

进入「连接设置」，把端点改为：

```
opc.tcp://127.0.0.1:4841/sinumerik
```

安全策略与模式保持 `None`，点击「保存并重连」。回到「实时监控」，应能看到主轴转速、  
负载、X/Y/Z 位置等数据持续变化，曲线开始滚动。

> 提示：程序默认端点为 `opc.tcp://127.0.0.1:4840/sinumerik`（真实 SINUMERIK / SINUTRAIN  
> 的常用端口）。修改后会自动保存到 `data/config.json`，下次启动无需重设。

---

## 三、连接 SINUTRAIN（作为虚拟机床测试）

SINUTRAIN 不同版本的 OPC UA 启用方式差别很大，请按你的版本号选择对应步骤。

### 版本 A：SINUTRAIN 4.95 HF1（本机已安装版本）

本机实际安装路径为：

```
C:\Siemens\SinuTrain\SINUMERIK CNC-SW 840D sl 4.95 HF1\
```

这个版本**已经内置 OPC UA 服务器**，无需手动复制任何 `miniweb` 文件（该版本根本没有
`miniweb` 目录）。相关文件位置：

| 作用 | 路径（相对于安装根目录） |
|------|--------------------------|
| OPC UA 服务器程序 | `hmi\addon\sinumerik\hmi\opcuas\appl\uaserverc.exe` |
| 服务启动配置模板 | `hmi\addon\sinumerik\hmi\opcuas\template\cfg\systemconfiguration.ini` |
| 用户侧配置 | `hmi\user\sinumerik\hmi\opcua\cfg\`（client_settings.ini、opcuiaccess.ini） |
| 变量定义 | `hmi\addon\sinumerik\hmi\opcuas\appl\SinumerikVars.xml` |

启用步骤：

1. 打开 SINUTRAIN，创建/打开一台机床（建议选择带制造商权限的模板）。
2. 在 HMI 中进入「调试 → 授权」，确认 **OPC UA** 选件已激活。SINUTRAIN 中可用仿真方式激活，无需真实加密狗。
3. 启动机床后，OPC UA 服务进程 `uaserverc.exe` 会随 HMI 启动并监听 4840 端口。
4. 用本软件的「发现端点」或 UAExpert 测试 `opc.tcp://127.0.0.1:4840/sinumerik`。

**导入配套点位预设（重要）**：4.95 的节点路径与软件默认模板不同（例如主轴在
`/Channel/LogicalSpindle/actSpeed`，位置在 `/Channel/GeometricAxis/actToolBasePos`），
直接用默认模板可能读不到数据。我已经从本机的 `SinumerikVars.xml`（3307 个 ns=2 节点）
核对出真实路径，内置了专用预设。在 Web 界面「点位配置」页点击
**「导入 SINUTRAIN 4.95 预设」** 即可一键替换（27 个点位，路径均已核对）。
完整节点清单见 `docs/sinutrain_vars_4.95.txt`。

**本机已完成的修复（2026-11-29）**：排查发现用户配置
`hmi\user\sinumerik\hmi\cfg\systemconfiguration.ini` 的 `[processes]` 段里**缺少 `PROC101`**，
导致 `uaserverc.exe` 从未启动、4840 端口无服务，点「发现端点」会报
`[WinError 1225] 远程计算机拒绝网络连接`。已备份原文件为 `systemconfiguration.ini.bak`，
并写入官方模板中的这一行：

```ini
PROC101= image:=uaserverc.exe, process:=uaserverc, startupTime:=afterServices, workingdir:="..\..\..\..\addon\sinumerik\hmi\opcuas\appl", background:=true
```

**下一步必须重启机床**（关闭并重新打开机床，或退出 SINUTRAIN 重开），HMI 才会按新配置拉起服务。
`uaserverc.exe` 依赖 HMI 进程环境，不能双击单独运行（会立即退出）。重启后在 CMD 执行：

```
netstat -ano | findstr 4840
```

看到 `LISTENING` 即说明服务已就绪，回到软件点「发现端点」即可。
若仍无监听，请确认 HMI「调试 → 授权」里 **OPC UA** 选件已激活。

**第二轮修复（同一天，服务起来但不监听 4840）**：重启后 `uaserverc.exe` 已被拉起，
但只监听内部端口 54682，4840 仍拒绝。迁移日志显示 `settings.ini does not exist`，
即服务端配置文件缺失——模板里有，但没被复制进用户目录。已补齐以下文件到
`hmi\user\sinumerik\hmi\opcua\cfg\`：

- `settings.ini`（从模板复制，定义 `opc.tcp://127.0.0.1:4840` 端点，路径已修正为实际安装位置）
- `group`、`passwd`（用户凭据，`anonymous` 可用）

`settings.ini` 中 `GenerateCertificate=true`，服务首次启动会自动生成服务器证书。
修改后需**再次重启机床**。如仍失败，可查看 `hmi\user\sinumerik\hmi\log\opcua\uaserverc.log`
（若已生成）定位原因。

如需回退：把 `systemconfiguration.ini.bak` 覆盖回 `systemconfiguration.ini` 即可。

### 第三轮：安全策略与认证（BadSecurityPolicyRejected）

4840 端口通了之后，连接报 `BadSecurityPolicyRejected`。探测服务端得到 6 个端点，
**全部要求** `Basic128Rsa15` / `Basic256` / `Basic256Sha256` + `Sign` 或 `SignAndEncrypt`，
且认证方式只有 `UserName` / `Certificate`（无匿名）。软件默认用"无安全策略"，因此被拒。

已完成的软件侧修复：

1. `set_security_string()` 在 asyncua 2.x 是 **async 方法**，改为 `await`；并修正传参格式
   （`Policy,Mode,cert,key`，`server_cert` 为空时必须省略，否则空字符串被当路径解析失败）。
2. 新增 `backend/cert_helper.py`：SINUMERIK 会校验客户端证书的 ApplicationUri，
   普通自签名证书会报 `BadCertificateUriInvalid`。该模块生成包含正确 URI 的合规证书，
   存于 `data/pki/`，连接时自动使用。
3. 默认连接配置改为 `Basic256Sha256` + `Sign` + 用户名 `OpcUaClient`。

**第四轮：账号权限（BadUserAccessDenied）—— 已解决，实测连通**

之前所有密码都报"权限不足"，根因是：服务端 `uaserverc.exe` 在 07:34 启动时，
账号文件 `passwd`/`group` 尚未放到 `hmi\user\sinumerik\hmi\opcua\user\`（08:10 才放好），
服务一直用内置受限账号。Unified Automation 的 `passwd` 第 4 列是密码的 SHA1 哈希，
可直接改写。已把 `OpcUaClient` 的哈希改为密码 `opcua` 的 SHA1，并同步软件配置：

- 服务器：`hmi\user\sinumerik\hmi\opcua\user\passwd` 中 `OpcUaClient` 行
- 软件：连接配置用户名 `OpcUaClient`、密码 `opcua`、安全策略 `Basic256Sha256` / `Sign`

**实测结果（2026-11-29）**：连接成功，12 个启用点位全部读到真实数据且质量 good
（X 轴 98.4mm、Y 轴 200.8mm、Z 轴 1000mm、程序名 `_N_YU_RE_MPF` 等）。整条链路已打通。

**重要提醒**：`uaserverc.exe` 是由 HMI 在启动时拉起的 external task，**手动停止后不会自动重启**。
排查中若停掉了它，必须完整重启机床（或退出 SINUTRAIN 重开）才能恢复 4840 监听。
恢复后直接用现有配置连接即可，无需再做任何设置。

官方说明提到服务器"不能通过 localhost 访问"，但本机实测 `127.0.0.1:4840` 完全可用，
优先用 127.0.0.1；若某次连不上，可改试网卡 IP `opc.tcp://192.168.227.130:4840`。

### 版本 B：SINUTRAIN 4.7 SP6（旧版本参考）

老版本需要手动补配 miniweb 组件，步骤如下（路径以默认安装位置为例）：

1. 创建机床时选择带制造商权限的模板（第二个模板），否则部分配置不可改。
2. 在 HMI「调试 → 授权」中激活 **OPC UA** 选件，重启机床。
3. 把 `...\hmi\siemens\sinumerik\hmi\template\cfg\miniweb\` 下的所有文件复制到
   `...\hmi\user\sinumerik\hmi\miniweb\cfg\`。
4. 编辑 `...\hmi\user\sinumerik\hmi\cfg\systemconfiguration.ini`，在 `[processes]` 段增加：

   ```ini
   PROC100= image:="C:/Siemens/SinuTrain/SINUMERIK CNC-SW 840D sl 4.7 SP6/hmi/siemens/sinumerik/hmi/miniweb/release/miniweb.exe", process:=MiniWebServer, cmdline:="..\System ..\WWWRoot", startupTime:=afterServices, workingdir:="C:/Siemens/SinuTrain/SINUMERIK CNC-SW 840D sl 4.7 SP6/hmi/siemens/sinumerik/hmi/miniweb/release/"
   ```

5. 把 `...\hmi\siemens\sinumerik\hmi\miniweb\System\UserDataBase\UserDataBase.xml` 复制到
   `...\hmi\user\sinumerik\hmi\miniweb\` 对应目录。
6. 修改 `...\hmi\user\sinumerik\hmi\miniweb\cfg\OPC_UAApplication.xml` 中的端点 IP 为本机 IP
   或 `127.0.0.1`，端口保持 4840。
7. 重启机床后测试 `opc.tcp://127.0.0.1:4840/sinumerik`。

> 注意：SINUTRAIN 只能模拟 NC 数据，没有 PLC 数据；部分驱动相关数据（如扭矩）可能不提供。
> 如果连接后点位值为空，请用「节点浏览」确认该版本实际暴露的节点路径，并用
> 「批量改命名空间」功能适配 NodeId 的 ns 索引。

参考：西门子 CNC4YOU 社区教程《Sinutrain OPCUA 配置及通信》、
CSDN《西门子 SinuTrain 840Dsl OPC UA 模拟》。
---

## 四、连接真实 SINUMERIK 840D sl / 828D

1. 确认系统已安装 **Access MyMachine / OPC UA** 选件（MLFB `6FC5800-0AP67-0YB0`），  
   在 HMI「调试 → 授权」中该选项显示为已设置。
2. 在 HMI 中启用 OPC UA 服务器，设置 NCU X120 口 IP（例如 `192.168.214.10`）。
3. 端点地址通常为：`opc.tcp://192.168.214.10:4840/sinumerik`
4. 若服务器启用了安全策略，需在「连接设置」中选择对应安全策略/模式，并填写客户端证书、  
   私钥与服务器证书路径；首次连接需在服务器端信任客户端证书。
5. 不同系统版本/机床厂家的节点命名空间索引可能不同。默认模板使用 `ns=2`，  
   若读不到数据，请用「节点浏览」查看真实 NodeId，再用「批量改命名空间」统一替换  
   （例如改为 `ns=4`）。

---

## 五、点位说明

默认模板已配置 28 个常用点位（其中部分默认关闭），主要集中在：

| 类别   | 点位         | 典型 NodeId                                     | 单位           |
| ---- | ---------- | --------------------------------------------- | ------------ |
| 主轴   | 主轴实际转速     | `/Channel/Spindle/actSpeed[u1]`               | r/min        |
| 主轴   | 主轴设定转速     | `/Channel/Spindle/setSpeed[u1]`               | r/min        |
| 主轴   | 主轴负载率      | `/Channel/Spindle/driveLoad[u1]`              | %            |
| 主轴   | 主轴功率       | `/Channel/Spindle/aaPower[u1]`                | kW（缩放 0.001） |
| 主轴   | 主轴扭矩       | `/Channel/Spindle/aaTorque[u1]`               | N·m（默认关闭）    |
| 进给轴  | X/Y/Z 实际位置 | `/Channel/GeometricAxis/actToolBasePos[u1,n]` | mm           |
| 进给轴  | 各轴速度/负载/功率 | `/Channel/MachineAxis/...`                    | 多种           |
| 加工状态 | 实际进给       | `/Channel/State/actFeedRate[u1]`              | mm/min       |
| 加工状态 | 操作方式/程序状态  | `/Channel/State/opMode[u1]` 等                 | 枚举           |
| 加工状态 | 程序名/当前段    | `/Channel/ProgramInfo/...`                    | 字符串          |
| 加工状态 | 当前刀具号      | `/Channel/State/actTNumber[u1]`               | T            |
| 报警   | 最近报警号      | `/Nck/LastAlarm/textIndex[u1]`                | —            |
| R 参数 | R1/R2/R3   | `/Channel/Parameter/R[u1,n]`                  | 自定义          |

**关于扭矩**：多数 SINUMERIK 系统没有直接的主轴扭矩 NC 变量。可用主轴负载率（%）  
或主轴功率（kW）间接评估切削负荷；若你的系统/驱动支持 `aaTorque` 等变量，可在点位配置中启用。

**关于数组下标**：`[u1]` 表示通道 1；轴下标 `[u1,1]`/`[u1,2]`/`[u1,3]` 通常对应第 1/2/3 轴，  
具体轴序以机床实际配置为准。

---

## 六、项目结构

```
cnc-opcua-monitor/
├── backend/
│   ├── main.py              # FastAPI 入口、REST API、WebSocket
│   ├── models.py            # Pydantic 数据模型
│   ├── config_store.py      # 连接与点位配置持久化 (data/config.json)
│   ├── default_tags.py      # SINUMERIK 默认点位模板
│   ├── opcua_worker.py      # OPC UA 连接、订阅、重连、节点浏览
│   └── storage.py           # SQLite 时序存储、CSV 导出
├── simulator/
│   └── sinumerik_sim.py     # 本地 SINUMERIK OPC UA 模拟服务器
├── web/
│   ├── index.html           # 界面结构
│   ├── styles.css           # 浅色主题样式
│   └── app.js               # 前端交互、实时曲线
├── data/                    # 运行时生成：config.json、history.db
├── requirements.txt
├── start.bat                # 一键启动采集软件
└── start_simulator.bat      # 一键启动模拟器
```

---

## 七、常见问题

**Q：状态一直显示"连接失败 / 远程计算机拒绝连接"？**  
A：确认服务器已启动、端点地址与端口正确、防火墙未拦截 4840/4841 端口。  
SINUTRAIN 需按第三节步骤启用 miniweb 组件。可先用「发现端点」测试。

**Q：连接成功但没有数据？**  
A：用「节点浏览」查看实际节点路径；检查点位是否启用、NodeId 命名空间索引是否正确。  
SINUMERIK 828D 最多同时监控 100 个变量，840D sl 最多 200 个，超出的点会报 BadNodeIdUnknown。

**Q：功率读数很小（比如 0.004）？**  
A：默认模板对功率设置了 0.001 缩放（W→kW）。若你的服务器直接返回 kW，把该点位缩放改为 1。

**Q：如何把数据接到其他系统？**  
A：`GET /api/live` 返回所有点位最新值，`GET /api/history` 返回历史数据，  
`POST /api/export` 导出 CSV；也可订阅 `ws://<host>:8000/ws` 实时推送。  
API 文档见 <http://127.0.0.1:8000/docs>。

---

## 八、上传到 GitHub

`.gitignore` 已排除虚拟环境、运行数据、证书私钥和 `data/config.json`，**不会上传账号密码**。
仓库中保留的是脱敏模板 `data/config.example.json`。

克隆后的首次运行：

```bat
copy data\config.example.json data\config.json
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
start.bat
```

然后在页面「连接配置」中填入实际的端点、账号与密码，证书会自动生成到 `data/pki/`。

推送到自己的 GitHub 仓库：

```bat
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git branch -M main
git push -u origin main
```

后续更新：`git add .` → `git commit -m "说明"` → `git push`。