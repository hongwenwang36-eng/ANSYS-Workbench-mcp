# MAPDL 启动时出现 FlexNet -97,121

Ansys 2025 R1 的热传导安装检查在求解前退出。MAPDL 输出先出现 `The desired vendor daemon is down.`，接着出现 `FlexNet Licensing error:-97,121`。这个算例请求的许可功能名为 `ansys`。

同时看到这两行时，先查启动日志中的 Vendor:Host、许可端口和功能名，再请许可管理员核对该服务器上的 Ansys vendor daemon 及 lmgrd 日志。单看 Windows 服务状态无法判断 vendor daemon 是否能签出该功能。修复后用 `setup.cmd -CheckLicense` 再执行同一个热传导算例，中点温度应为 60 °C。

来源为本项目两次安装检查保留的 `licensecheck.out`。此记录覆盖故障定位，许可恢复后的复跑结果需要另行验证。
