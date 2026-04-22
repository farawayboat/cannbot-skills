# Profiling Gate

## 目标

先用成本低的方法拿到“足够做决策”的信号，只有在真机信号不够时才升级到 `cannsim`。

## 默认策略

- `remote-msprof-first`
- `insufficient-signal -> cannsim-escalation`
- `deep-regbase-tuning => cannsim-required`

## 先跑 remote-msprof 的场景

适用于：

- 首轮快筛
- host/setup 开销判断
- `malloc / memcpy / launch / sync` 时间分布判断
- kernel 身份确认
- stream / task 映射确认
- patch 间快速回归比较

## remote-msprof 当前可用信号

通常可以拿到：

- `api_statistic_*.csv`
- `msprof_*.json`
- `ge_summary`
- `AscendTask`
- `ge_task_merge`

这些信号适合做：

- host API 时间分析
- 粗粒度 timeline 观察
- kernel 是否真的执行
- 是否存在明显串行化
- 是否存在过长 `aclrtSynchronizeStream`

## remote-msprof 不足以支持的分析

不要用它直接做以下判断：

- `RVECEX / RVECSU / RVECLD / RVECST` 主瓶颈归因
- pipe overlap / 气泡 / 阻塞分析
- tile / buffer / sync 的核内交互分析
- 剩余性能差距的最终解释

## 升级到 cannsim 的条件

满足任一条件即升级：

- `metric_summary.db` 为空
- `op_report` 为空
- `task_time.csv` 没有可用 kernel duration
- 当前真机信号无法区分多个优化方向
- 算子属于归约类、归一化类、多阶段融合类
- 目标优化点位于 kernel 内部结构
- 当前轮次需要指令级或 pipe 级证据

## 不建议做

- 不要把 `remote-msprof` 当作完整流水图
- 不要依赖外层 shell 循环做稳定聚合
- 不要在真机信号明显不足时继续硬猜

## 输出要求

profiling gate 决策必须写清：

- 当前用了哪种 profiling
- 当前拿到了哪些信号
- 缺失哪些关键数据
- 为什么继续真机或升级到 `cannsim`
