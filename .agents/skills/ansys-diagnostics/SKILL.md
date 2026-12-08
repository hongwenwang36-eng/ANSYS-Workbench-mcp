---
name: ansys-diagnostics
description: 定位 ANSYS 启动、许可、脚本、网格、求解及导出错误，恢复批处理任务。
---

确定出错的阶段和本轮目录。后台任务用 `get_ansys_job` 查看 `state`、`progress.last_message` 和 `progress.log_file`。MAPDL 日志写出对应信息后，`progress` 还会给出 `load_step`、`substep` 和 `iteration`。字段缺失时看 `console_tail`、`console_log` 或最终 `result` 指向的求解器日志。用 `diagnose_ansys_log` 提取错误及行号；无匹配时从首个异常向前读取上下文。

路径/语法错误修复实际报错行，许可失败先检查模块和许可服务。奇异矩阵检查选择集、材料、接触和约束；负体积检查网格及大变形区域；数值发散检查边界、初值、时间步和监测量。记录每次改动及相应证据。修改用户规定的物理工况前先解决输入依据。

客户端断开后用相同 job_id 查询。只有明确需要停止本次后台任务才用 `stop_ansys_job`，记录中止时刻和最近完整结果。恢复计算时使用求解器支持的匹配重启文件，在新目录保留原日志。对重复原因仅在有新的修复依据且处于重试预算内时重跑。


后台任务、数值检查的参数与用法见 [运行说明](../../../docs/skills-and-validation.md)。

用 `search_errors` 按原始错误文本和实际 ANSYS 版本查记录，通过 `get_document` 核对命中段落。[知识库用法](../../../docs/workflows-and-knowledge.md)

`start_workflow` 的 `repairs` 按诊断类别依次匹配，每条记录是一次预先给定的重试参数。失败尝试目录保留，只有通过输出与数值检查的文件才传给下游。需要恢复模型时，从 `snapshot_model` 的快照调用 `restore_model` 到新目录。
