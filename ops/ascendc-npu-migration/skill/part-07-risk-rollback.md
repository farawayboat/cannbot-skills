# 分册 7：风险点与回滚策略

> 对应主流程 §9。

要求 agent 给出回滚与迭代建议：

- 保留基线模型与输入数据版本
- 保留“可编译但未必最优”的中间产物（MindIR/ONNX/quant 配置/OM）
- 出现编译失败/精度显著下降时，优先调整的顺序（环境 -> 模型格式/shape -> precision/量化 -> 后处理）
- 若存在算子不支持：优先走“算子替换/回退实现”，再考虑更换精度或动态 shape 设置
- **训练仍迁移在 NPU 上时**：若加大 **iteration** 后 loss/约定指标仍无明显改善，且 **累计迭代（或等价总 step）> 500** 仍无效，按 [part-06-performance-accuracy.md](part-06-performance-accuracy.md) **§8.2** 与 `mig-readme.md` **§5.3** 优先排查**模型与训练代码**，避免无限加步数；修复后回滚到较小步数重验
- 版本回滚：保留“上一版可工作的 OM + 对应 atc 命令 + 环境快照”，新 OM 验证通过后再淘汰旧产物

发生故障或回滚时，必须补充以下记录动作（避免“修好了但不可复盘”）：

- 在 `log_docs/log-error.md` 新增或更新条目：问题标题、触发命令、关键报错、复现步骤
- 将每轮尝试写入“已尝试方案”表，注明结果与结论（避免重复试错）
- 修复后补齐“根因分析 + 最终修复方案 + 验证结果”
- 若修复影响指标或交付内容，同步更新 `mig_docs/mig-report.md`、`mig_docs/compare.md`
- 若该条 `log-error` 已闭环：按 [part-11-experience-repository.md](part-11-experience-repository.md) 同步 **经验仓**（`skill/experience/cases/`）

回滚最小交付（建议作为输出末尾固定块）：

1. 回滚目标版本（OM/配置/脚本）
2. 回滚执行命令与路径
3. 回滚后验证命令与通过标准
4. 关联 `log_docs/log-error.md` 条目标题或时间戳
