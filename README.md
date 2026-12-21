# Ansys Workbench MCP

<div align="center">

[English](README.en.md) | **简体中文** | [繁體中文](README.zh-TW.md) | [한국어](README.ko.md) | [日本語](README.ja.md)

</div>

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows)
![Ansys](https://img.shields.io/badge/Tested-Ansys%202025%20R1-FFB71B)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

> 本项目采用 [MIT + NO CLAUDE（MITNC-1.0）](LICENSE)。Anthropic 及其关联方不得依据本许可证使用本项目，包括抓取、训练、蒸馏和评测。

让 Codex 或其他 MCP 客户端直接控制 **SpaceClaim、Ansys Workbench、Ansys Meshing、System Coupling、ICEM CFD、MAPDL、Fluent、CFX-Pre、CFX Solver 和 CFD-Post**。

项目使用 Ansys 官方支持的 Journal、Workbench Scripting、Tcl/Replay 和批处理入口，不依赖鼠标点击或屏幕识别。

> [!NOTE]
> 本项目不是 Ansys 官方产品。目前面向 Windows，并在 Ansys 2025 R1 上完成实机验证。

## 可实现的仿真

| 仿真类型 | 求解器 | 已实测的范围 |
| --- | --- | --- |
| 结构静力与非线性 | Mechanical APDL | 线性静力、无摩擦接触、双线性塑性 |
| 结构动力学 | Mechanical APDL | 模态、预应力模态、谐响应、瞬态、响应谱、随机振动 |
| 热分析 | Mechanical、Mechanical APDL | 稳态导热、瞬态加热 |
| 热–结构耦合 | Mechanical APDL | 将温度场传给结构模型，计算热膨胀 |
| 流体仿真 | Fluent、CFX | 流道流动、静态混合、空化 |
| 共轭传热 | Fluent | 求解流体与固体温度场，核对界面热流 |
| 双向流固耦合 | System Coupling、Fluent、Mechanical APDL | 交换流体力与结构位移。CFX–Mechanical 的 Workbench 路线已验证系统拓扑 |

## 实测案例 · Fluent 双向流固耦合

脉动水流经过双材料柔性悬臂挡板。Fluent 计算流体载荷，System Coupling 将载荷传给 Mechanical APDL，并将结构位移反馈给 Fluent 动网格。

- 流道尺寸为 80.6 × 22 × 4 mm，挡板高 10 mm、厚 0.6 mm。入口水速在 0.12 s 内从零升至 0.09 m/s，再降至零。
- 24 个时间步均已收敛，界面两个方向的映射面积覆盖率均为 100%。挡板最大总位移为 0.259 mm，最大节点平均等效应力为 43.7 kPa，均出现在 45 ms。
- 60 ms 时跨中截面最大流速为 0.299 m/s。结果来自一套网格和固定时间步长，尚未进行网格及时间步长独立性验证。

**60 ms 水流速度与静表压**

![Fluent 流固耦合算例的速度与压力云图](docs/images/fluent-fsi-flow.png)

**45 ms 挡板位移与等效应力**

![Fluent 流固耦合算例的结构位移与应力云图](docs/images/fluent-fsi-structure.png)

## 工作原理

Codex 或其他 MCP 客户端通过标准输入输出（stdio）调用本地 Python 服务。服务根据工具选择常驻桥接或批处理，并通过 MCP 返回执行状态、日志摘要或文件路径。

```mermaid
flowchart TD
    Client["MCP 客户端与项目 Skills"] <-->|stdio| Server["本地 Python MCP 服务"]
    Server <--> RAG["按版本查询本地知识库并回读原文"]
    Server --> Live["常驻桥接 · Workbench / ICEM CFD"]
    Server --> Batch["批处理 · 可提交后台作业"]
    Batch --> Geometry["SpaceClaim 建模或导入已有几何"]
    Geometry --> Meshing["Ansys Meshing"]
    Geometry --> ICEM["ICEM CFD · Tcl / Replay"]
    Meshing --> Solve["Mechanical / MAPDL / Fluent / CFX"]
    ICEM --> Solve
    Solve <--> Coupling["System Coupling · 需要耦合时"]
    Live --> Output["工程、云图、CSV 与日志"]
    Solve --> Output
    Output --> Checks["诊断与数值验收"]
```

- **常驻桥接。** Workbench 通过 JSON 命令文件与当前工程会话通信，可创建分析系统、更新工程、配置 System Coupling。ICEM CFD 通过 Tcl 命令文件在当前会话中执行脚本，两个桥接都通过 JSON 返回响应。
- **批处理。** 服务向 Ansys 程序传入 Journal、脚本或求解输入文件，可运行 SpaceClaim 几何、独立 Ansys Meshing、ICEM Replay、MAPDL、Fluent、CFX、CFD-Post 和独立 System Coupling。前面的 Fluent 流固耦合案例使用独立 System Coupling，在 Fluent 与 MAPDL 之间交换流体力和结构位移。
- **后台求解。** 用 `start_ansys_job` 提交后即可拿到作业 ID。用 `get_ansys_job` 查看状态、已用秒数和最近一条日志。MAPDL 写出载荷步、子步和迭代数后即可查询；用 `stop_ansys_job` 可取消本地作业。
- **局部网格与质量复查。** 用 `generate_ansys_mesh` 按几何 ID 或命名选择设置局部尺寸。指定质量下限后，可定位未达标单元，也可给出一套备用尺寸，自动重划一次并比较两次结果。[参数与示例](examples/meshing/README.md)
- **ICEM CFD 网格。** 用 `start_icem_bridge` 和 `execute_icem_script` 在当前会话中运行 Tcl，也可用 `run_icem_replay` 批处理并提交后台。规则长方体分块算例实测生成 64 个六面体单元，最小 Determinant 为 1，并验证了网格导出和重载。[ICEM 基准](examples/meshing/README.md#icem-六面体网格基准)
- **分步工作流。** `start_workflow` 可串联批处理步骤，交接上一步的已验收产物，按预设条件重试并保留日志。新模型需要给出几何、物理设置、与下游兼容的输出格式和验收标准。[工作流与数值验收](docs/workflows-and-knowledge.md)
- **结果检查。** 需要排查失败时，用 `diagnose_ansys_log` 定位求解日志中的错误。需要验收计算指标时，用 `verify_simulation` 检查 CSV 数据的单位和阈值。默认运行时目录（如 `commands/`、`results/`、`icem/`、`runs/`）由服务按需创建，并由 `.gitignore` 排除。

## 快速开始

安装 64 位 Python（推荐 3.13）和所需的 Ansys 产品。从当前 GitHub 仓库的 **Code** 菜单复制克隆地址，下载后在项目目录运行下面的命令。

```powershell
.\setup.cmd
```

已下载项目的用户也可以双击仓库目录中的 `setup.cmd`。脚本会创建 Python 环境、查找 Ansys、连接 MCP，并在连接成功后写入 Codex 配置。重启 Codex 即可使用。

默认按已有的求解器路径、选定的安装目录、`AWP_ROOTxxx` 和常见安装位置查找程序。多版本共存时可指定 `.\setup.cmd -AnsysRoot 'C:\Program Files\ANSYS Inc\v251'`。逐程序的 `ANSYS_FLUENT` 等路径优先。默认只检查程序和连接。加 `-CheckLicense` 可申请 MAPDL 许可证并计算一根热传导杆，中点应为 60 °C。检查失败时保留原配置。`-ConfigPath` 可选择要写入的 TOML 文件。

如果 pip 镜像下载时报 403，可以运行 `.\setup.cmd -UsePyPI` 从官方 PyPI 下载。

### 检查连接

在仓库目录运行 `.\setup.cmd -QwenRag` 可启用本地混合检索。首次约需下载 1.93 GB 的模型文件，并用 CPU 建库。检索结合 Qwen3 向量搜索和 BM25 关键词匹配，使用 Qwen3 重排结果，并按 ANSYS 版本和产品筛选。可以问「用本机 ANSYS 版本查一下，柔性挡板双向耦合怎么传力和位移？给我脚本出处」。结果带版本、文件和原文位置。普通安装提供轻量检索。[资料导入和检索示例](docs/workflows-and-knowledge.md)

开发机的 ANSYS 2025 R1 索引包含 **143 份资料、812 个原文片段**，其中近期加入 68 篇官方帮助和 1 本 ICEM CFD 全文手册。另有 9 本完整官方 PDF 可在本机离线查阅。资料目录位于本机 `runs/knowledge/sources/251/official/资料目录.md`。Git 仓库交付源码与可复跑示例，开发机的官方资料、向量索引和模型保存在本地。其他安装的检索范围取决于已安装组件和导入的资料。

先调用 `check_ansys_installation` 检查 Ansys 程序路径。操作当前 Workbench 工程时再启动并检查常驻桥接。

```text
start_workbench_bridge
check_workbench_connection
```

独立 Ansys Meshing 和求解器批处理可以直接调用。

## 专业 Skill 与实机基准

12 个项目级 Skill 覆盖工作流、几何、网格、结构、动力学、热、CFD、耦合、参数研究、诊断、验证和后处理。[Skill 清单与复跑方法](docs/skills-and-validation.md)

[完整实机验证记录](docs/validation-record.md) · [Ansys Meshing 与 ICEM 示例](examples/meshing/README.md)

## MCP 工具

<details>
<summary>展开全部 79 个工具</summary>

| 工具 | 说明 |
| --- | --- |
| `check_ansys_installation` | 检查 Ansys 程序和 bridge 路径 |
| `write_ansys_script` | 安全写入受支持的 Ansys 脚本文件，默认禁止覆盖 |
| `check_icem_installation` | 检查 ICEM CFD 和 Tcl bridge |
| `start_icem_bridge` | 启动 ICEM CFD 常驻会话 |
| `stop_icem_bridge` | 停止 ICEM CFD 常驻会话 |
| `check_icem_connection` | 检查 ICEM bridge 连接 |
| `execute_icem_script` | 在 ICEM 中执行 Tcl/Replay |
| `get_icem_session_info` | 查询 ICEM 会话信息 |
| `list_icem_commands` | 查询 ICEM Tcl 命令 |
| `run_icem_replay` | 批处理运行 Replay 文件 |
| `start_workbench_bridge` | 启动 Workbench bridge |
| `stop_workbench_bridge` | 停止 Workbench bridge |
| `check_workbench_connection` | 检查 Workbench 连接 |
| `execute_workbench_script` | 在 Workbench 中执行脚本 |
| `get_project_info` | 获取当前项目信息 |
| `open_project` | 打开 `.wbpj` 项目 |
| `save_project` | 保存当前项目 |
| `update_project` | 执行项目更新 |
| `probe_workbench_analysis_templates_live` | 探测可用分析模板 |
| `probe_system_coupling_live` | 探测 System Coupling 模板和脚本接口 |
| `create_cfx_mechanical_fsi_project_live` | 创建并连接 CFX–Mechanical–System Coupling 工程 |
| `connect_system_coupling_participants_live` | 把现有系统连接为耦合参与方 |
| `get_system_coupling_status_live` | 查询参与方、区域、变量、传递和设置 |
| `configure_system_coupling_settings_live` | 配置耦合步长、时长和迭代控制 |
| `create_system_coupling_data_transfer_live` | 创建通用数据传递 |
| `configure_cfx_mechanical_two_way_fsi_live` | 创建位移与力两条双向 FSI 传递 |
| `export_system_coupling_setup_live` | 导出 System Coupling `.sci` 设置 |
| `run_system_coupling_solution_live` | 更新并运行耦合 Solution |
| `create_workbench_analysis_system_live` | 创建通用分析系统 |
| `create_steady_state_thermal_system_live` | 创建稳态热系统 |
| `create_transient_thermal_system_live` | 创建瞬态热系统 |
| `create_static_structural_system_live` | 创建静力结构系统 |
| `create_transient_structural_system_live` | 创建瞬态结构系统 |
| `create_modal_analysis_system_live` | 创建模态系统 |
| `create_harmonic_response_system_live` | 创建谐响应系统 |
| `create_response_spectrum_system_live` | 创建响应谱系统 |
| `create_random_vibration_system_live` | 创建随机振动系统 |
| `create_cfx_flow_system_live` | 创建 CFX 系统 |
| `create_fluent_flow_system_live` | 尝试创建 Fluent 系统 |
| `create_thermal_bar_demo_live` | 创建并求解热分析示例 |
| `run_spaceclaim_script` | 批处理运行 SpaceClaim Python 并验证几何输出 |
| `run_cfx_pre_session` | 批处理运行 CFX-Pre session 并验证 `.cfx/.def` 输出 |
| `run_cfx_post_session` | 批处理运行 CFD-Post `.cse` 并验证导出文件 |
| `generate_ansys_mesh` | 从几何创建独立 Ansys Meshing 工程、划分并导出网格 |
| `run_workbench_journal` | 批处理运行 Workbench journal，可验证日志标志和结果文件 |
| `create_workbench_analysis_system` | 批处理创建分析系统 |
| `create_steady_state_thermal_system` | 批处理创建稳态热系统 |
| `run_system_coupling_script` | System Coupling Python batch |
| `start_ansys_job` | 后台提交批处理，支持请求去重 |
| `get_ansys_job` | 查询持久任务、结果及日志 |
| `stop_ansys_job` | 停止指定后台进程树 |
| `diagnose_ansys_log` | 定位日志错误和行号 |
| `verify_simulation` | 按单位和阈值检查 CSV 指标 |
| `run_mapdl_input` | 运行 MAPDL 输入文件 |
| `run_fluent_journal` | 运行 Fluent journal |
| `run_cfx_solver` | 运行 CFX `.def` |
| `create_and_run_thermal_bar_demo` | 批处理运行热分析示例 |
| `update_knowledge_base` | 重建本地知识索引 |
| `search_knowledge` | 检索知识与出处 |
| `search_commands` | 检索脚本和命令 |
| `search_examples` | 检索仿真案例 |
| `search_errors` | 检索诊断记录 |
| `get_document` | 按 ID 分页读取原文 |
| `inspect_model` | 读取原生模型副本 |
| `edit_model` | 修改选定模型字段 |
| `inspect_geometry` | 读取体和面 ID |
| `inspect_mesh` | 读取网格统计 |
| `get_boundary_conditions` | 读取边界与作用域 |
| `audit_model` | 审计实际模型设置 |
| `compare_model` | 比较模型报告 |
| `snapshot_model` | 保存模型和校验清单 |
| `restore_model` | 校验并恢复至新目录 |
| `start_workflow` | 启动分步工作流 |
| `get_workflow` | 读取状态及验收结果 |
| `resume_workflow` | 恢复中断的编排器 |
| `stop_workflow` | 停止当前作业和后续阶段 |
| `verify_physics` | 核对守恒和基准值 |
| `verify_refinement` | 比较网格或时间步细化 |
| `verify_coupling` | 验收双向耦合时间历程 |

</details>

## MCP 资源

| URI | 内容 |
| --- | --- |
| `ansys-workbench://status` | Workbench bridge 状态 |
| `ansys-workbench://installation` | Ansys 安装路径检查结果 |
| `ansys-workbench://icem/status` | ICEM CFD bridge 状态 |

## 故障排查

| 问题 | 处理 |
| --- | --- |
| Codex 看不到工具 | 检查 `config.toml` 路径并重启 Codex |
| Ansys 路径不存在 | 修改相应的 `ANSYS_*` 环境变量 |
| Workbench bridge 超时 | 先 `stop_workbench_bridge`，再重新启动；查看 `mcp.log` |
| ICEM bridge 超时 | 先用 `start_icem_bridge(batch=true)`；查看 `icem/icem_bridge.log` |
| Fluent 模板不可用 | 使用 `run_fluent_journal`，或用 `template_name` 指定本机模板 |

MCP 客户端不可用时，可在仓库根目录运行 `.\.venv\Scripts\python.exe stop_mcp.py`，向当前桥接工作目录写入停止信号。

## 开发与测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

测试会核对 README、79 个注册工具、3 个资源、bridge 版本、脚本安全写入、CFX 前后处理命令以及 ICEM IPC 行为。

## License

[MIT + NO CLAUDE License (MITNC-1.0)](LICENSE)

第 2 条的限制也适用于代表 Anthropic 行事的人员，以及为其利益运行的 Claude、Claude Code 和爬虫等系统。独立用户为自身目的可以自行选择工具，包括 Claude。此类使用不授予 Anthropic 留存或利用项目内容的权利。

再分发时须保留版权声明、许可声明和第 2 条限制。此前按 MIT 发布的版本仍适用原条款。第三方文件按各自声明授权，例如[空化算例](examples/fluids/cavitation.py)。

## 本版更新

### 2026-12-04 开发快照

- **网格**支持按命名选择或几何 ID 局部加密、定位低质量单元和按备用尺寸重划。ICEM CFD 的 Tcl 桥接和 Replay 批处理均有独立入口。[网格示例](examples/meshing/README.md)
- **后台任务**显示运行时间和最近一条日志，MAPDL 还可读取日志中已写出的载荷步、子步和迭代数。相关网格、诊断、工作流和后处理 Skills 已同步。[后台运行与 Skills](docs/skills-and-validation.md)
- **本地知识库**扩充了 2025 R1 的官方资料。通过 MCP 实测了局部尺寸、Mechanical 云图导出、Fluent 收敛监控、System Coupling 教程和 ICEM 手册检索及原文回读。

### 0.6.0

新增本地混合检索、原生模型检查与编辑、快照恢复、可重试工作流和物理验收，更新了 12 个专业技能。 [使用与验收说明](docs/workflows-and-knowledge.md)

### 0.5.0

#### 新增

- 新增 12 个 ANSYS Skill，覆盖几何、网格、仿真、验证与后处理等环节。
- 新增 `generate_ansys_mesh`，从几何创建独立 Mesh 工程，设置网格控制，导出 `.meshdat` 并重开核对统计。
- 新增后台任务提交、查询与停止，增加日志诊断、CSV 数值验收和独立 System Coupling 批处理。MCP 工具从 50 个增至 57 个。
- 新增结构、动力学、热、网格、Fluent、CFX 和耦合的可复跑算例及验收记录。

#### 修改与修复

- 加强批处理产物检查，零字节输出会被判为失败。停止后台任务时同步终止所属 Windows 作业进程。
- 修正 Fluent 批处理云图导出、Mechanical 节点 CSV 导出及重开后图片刷新。
- 重排五语 README，集中展示仿真能力、实测云图和版本更新。
