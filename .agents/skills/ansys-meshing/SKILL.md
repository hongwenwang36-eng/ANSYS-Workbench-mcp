---
name: ansys-meshing
description: 用 Ansys Meshing 或 ICEM CFD 划分和检查结构、流体、薄层或耦合网格。
---

读取几何尺度、薄层/间隙、接触、壁面分辨率和用户指定网格工具。结构应力集中处控制单元阶次和尺寸，薄体可用扫掠或有物理依据的壳。CFD 按壁面处理估算首层高度并在计算后核对 y+。耦合面核对面积、朝向及映射覆盖率。

用户指定 Ansys Meshing 时，用 `generate_ansys_mesh` 从几何建立 Workbench Mesh 系统，已有项目的 Mesh 单元用 Workbench journal 编辑。用 `element_size_mm` 设置全局尺寸，省略则由 Meshing 自动选取。局部尺寸优先用 `local_controls`，每项传 `size_mm`，并用导入后的 `named_selection` 或 `geometry_ids` 指定范围。扫掠、边界层和创建命名选择等操作可用相应版本的 `controls_script`，脚本在应用局部尺寸前运行。使用 `.wbpj` 与同名 `_files` 目录恢复项目，`.meshdat` 为网格导出。

按算例要求设置 `min_element_quality`，读取 `statistics.low_quality` 的未达标数量和位置，检查是否成功重开工程。若有备用尺寸方案，可用 `repair_controls` 提供第二次划分的完整局部尺寸配置，首次质量未达标时重划一次。比较 `attempts`，结合局部物理分辨率判断能否使用 `selected_attempt`。耗时划分可用 `start_ansys_job` 提交 `generate_ansys_mesh`，从 `get_ansys_job` 的 `progress` 看日志阶段。

ICEM 可用 `run_icem_replay` 或 `start_icem_bridge` 加 `execute_icem_script` 执行 Tcl。阻塞边的节点数等于该边单元数加一。记录实际 Part、单元总数、厚度方向层数，导出 .uns/.fbc 或目标求解器网格并重新读入。

按单元类型报告质量指标定义、极值和坏单元位置。对负体积先修复几何/阻塞。网格无关性研究保持物理条件和后处理位置一致，比较至少两个细化级别的目标量，需要观察收敛阶或估计离散误差时再增加级别。


配套可复跑基准与适用范围见 [examples/meshing](../../../examples/meshing/README.md)。工作目录以仓库根目录为准，运行产物默认保存到 runs。

普通 Meshing 输出的 `mesh-stats.json` 可直接传给 `inspect_mesh`。在 Mechanical 工程上，`edit_model` 的 `face_sizing` 使用最新几何报告中的面号和带单位尺寸。以同一监测量比较至少三档网格的 `spacing,metric,unit,value` 表。
