---
name: ascendc-regbase-perf-hunter
description: Use when AscendC operators on ascend950 regbase need performance optimization from code-only input. Trigger 场景包括 性能优化, 瓶颈分析, 调优验证, profiling 选型, and iterative patch-and-retest performance work.
---

# Ascend950 Regbase 性能猎手

当目标是 `ascend950 regbase` 算子性能优化、输入只有代码、并且期望拿到可复测的性能提升而不是只做解释性分析时，使用这个 skill。

## 工作流约定

这是一个强流程 skill，不是知识库，也不是可选技巧清单。

默认执行流程为：

- 阅读代码并完成静态审查
- 先运行 `remote-msprof` 作为轻量侦察
- 判断当前信号质量是否足够
- 当 regbase 深度归因所需信号不足时，升级到 `cannsim`
- 基于证据汇总瓶颈
- 构造 `3-5` 条相互独立的优化假设
- 以隔离的 patch-and-retest 轮次验证各条假设
- 合并当前最优幸存路径
- 只有在复测证明确实带来性能变化后才能收口

默认输入只有代码。该 skill 负责自行决定需要运行哪些 profiling。

成功标准不是“给出一个看起来合理的瓶颈解释”，而是以下二者之一：

- 拿到经过复测确认的性能提升
- 明确说明已进入收益平台期，并给出剩余瓶颈

如果执行停在静态审查、profiling 选择、瓶颈叙述或想法罗列阶段，则说明这个 skill 只被部分使用。

## Profiling Gate

默认 profiling 策略为：

- `remote-msprof-first`
- `insufficient-signal -> cannsim-escalation`
- `deep-regbase-tuning => cannsim-required`

真实机侦察优先复用 `ascendc-remote-exec`。深度仿真优先复用 `cannsim`。

`remote-msprof` 是轻量侦察工具，适合用于：

- host API 时间分析
- `Node@launch`
- kernel 身份确认
- stream / task 映射
- 粗粒度时间线观察
- patch 间快速回归比较

不要把 `remote-msprof` 当成完整的 regbase 流水图。它不足以支持：

- `RVECEX / RVECSU / RVECLD / RVECST` 级别归因
- pipe overlap 分析
- tile / buffer / sync 交互诊断
- 解释当前实现与可达上限之间的剩余差距

具体升级规则见 `references/profiling-gate.md`。

## 静态审查

在构造假设前，先检查：

- 算子类型与阶段结构
- `blockDim` 和 core 使用策略
- `tilingData` 体积、字段和布局
- UB 预算
- `TPipe / TQue / TBuf` 使用方式
- load/store 粒度和对齐
- cast 链冗余
- 归约实现方式
- barrier / sync 放置位置
- 热循环中的地址计算成本

静态审查必须产出一张风险表，至少包含：

- 代码位置
- 怀疑的瓶颈类型
- 风险原因
- 可用于证伪或证实的 profiling 信号

详细清单见 `references/static-checklist.md`。

## 瓶颈汇总约定

每次瓶颈汇总都必须采用以下结构：

- `现象`
- `证据`
- `当前判断`
- `缺失信号`
- `下一步 profiling 决策`

不要输出没有证据绑定的泛化调优建议。

## 假设构造器

构造 `3-5` 条相互独立的优化假设。

每条假设只能改动一个主维度，例如：

- host/setup 开销
- load/store 组织
- cast 路径
- 归约路径
- buffer 策略
- tile 尺寸或布局
- sync / barrier 策略
- core 分配
- 地址计算

每条假设必须包含：

- `观察到的现象`
- `证据`
- `怀疑的根因`
- `计划改动的代码点`
- `预期收益`
- `验证方式`

不要构造同时修改 `tiling + cast + sync + core` 的大杂烩假设。

假设目录与常见模式见 `references/hypothesis-catalog.md` 和 `references/optimization-patterns.md`。

## 多 Agent 验证

默认验证模式采用 hunter 风格轮次：

- 一条假设对应一个 worker
- 一条假设对应一个隔离 workspace
- 一条假设对应一轮 patch-and-retest

`Wave 1` 只允许做单维度、小 patch、快验证。

每个 worker 必须完成：

- 修改代码
- 编译
- 运行选定 profiling 路径
- 与 baseline 对比
- 报告提升、无收益或回退
- 说明结果是否支持原假设

`Wave 2` 只允许用于：

- 组合两条幸存方向
- 沿最强方向继续深挖

不要合并未经独立复测确认的方向。

## 收口规则

只有在以下信息都可见时，才能结束本轮：

- baseline 测量结果
- 实际使用的 profiling 来源
- 带证据的瓶颈汇总
- `3-5` 条假设
- 至少一条完成 patch-and-retest 的验证结果
- 当前最佳路径
- 剩余瓶颈或平台期解释

有效收口必须保留：

- 胜出路径
- 被证伪路径
- 未解决风险
- 下一步建议动作

输出模板见 `references/closeout-template.md`。

## 执行自检

在声称 skill 已完整运行前，确认以下事项：

- 已按“只有代码输入”处理问题
- 已完成静态审查
- 除非一开始就满足直接升级条件，否则已先尝试 `remote-msprof`
- 已明确写出 profiling gate 决策
- 已基于证据汇总瓶颈
- 已生成 `3-5` 条独立假设
- 每条活跃假设都完成了 patch-and-retest，或明确写出阻塞原因
- 最佳路径来自测量结果，而不是直觉判断
- 最终收口包含剩余瓶颈或平台期说明

## 参考资料

- `references/profiling-gate.md`
- `references/static-checklist.md`
- `references/hypothesis-catalog.md`
- `references/optimization-patterns.md`
- `references/closeout-template.md`
