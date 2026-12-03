# 柔性悬臂挡板的双向流固耦合

这个 Ansys 2025 R1 算例使用 Fluent、MAPDL 和 System Coupling。复跑入口是 `rerun.ps1`。脚本新建工作目录，准备流体和结构输入，执行耦合，再分别导出结构和流场结果。[复跑脚本](https://github.com/hongwenwang36-eng/Fluent-FSI-Flexible-Baffle/blob/19cd5508c4307b76247bd14dcf33210061e83baf/rerun.ps1)

## 耦合接口和传递方向

`couple.py` 把结构侧的 `FSIN_1` 与流体侧的 `wall_deforming` 配对。第一项 `AddDataTransfer` 将流体力传向结构，第二项将结构的增量位移传回流体。该案例的时间步长为 0.005 s，终止时间为 0.12 s。[耦合脚本](https://github.com/hongwenwang36-eng/Fluent-FSI-Flexible-Baffle/blob/19cd5508c4307b76247bd14dcf33210061e83baf/couple.py)

## 原案例验收

24 个时间步均收敛。45 ms 时挡板最大总位移为 0.259 mm，最大等效应力为 43.7 kPa。此记录使用单套网格和固定步长。仓库的 `SyC` 目录保存耦合日志，`Fluent` 和 `MAPDL` 目录保存各自的求解文件。[算例、原始数据和结果图](https://github.com/hongwenwang36-eng/Fluent-FSI-Flexible-Baffle/tree/19cd5508c4307b76247bd14dcf33210061e83baf)
