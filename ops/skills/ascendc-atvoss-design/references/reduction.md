# Reduction 模式设计要点

## 模式特征

**Reduction（归约）**：沿某个轴对张量进行归约操作，输出 shape 小于输入 shape。

## 典型算子

| 算子 | 计算公式 | 归约类型 |
|------|----------|----------|
| ReduceSum | `out = sum(x, axis)` | 求和 |
| ReduceMax | `out = max(x, axis)` | 最大值 |
| ReduceMin | `out = min(x, axis)` | 最小值 |
| ReduceMean | `out = mean(x, axis)` | 平均值 |
| ReduceProd | `out = prod(x, axis)` | 乘积 |
| ReduceAll | `out = all(x, axis)` | 逻辑与 |
| ReduceAny | `out = any(x, axis)` | 逻辑或 |

## 6 项约束检查

使用 atvoss Reduction 前**必须**逐项检查：

| # | 约束 | 不满足时 |
|---|------|---------|
| 1 | **单级归约** — 一次归约操作，非多步组合 | 手写 Kernel |
| 2 | **无索引输出** — 只输出归约值，不输出位置索引 | 手写 Kernel |
| 3 | **单输出** — 仅输出一个 tensor | 手写 Kernel |
| 4 | **标准归约操作** — Sum/Max/Min/Prod/And/Or | 手写 Kernel |
| 5 | **无中间状态** — 归约过程不依赖外部状态 | 手写 Kernel |
| 6 | **轴参数明确** — axis 在编译期或运行时可确定 | 手写 Kernel |

## 不适用 atvoss 的 Reduction

| 算子 | 原因 |
|------|------|
| **ArgMax / ArgMin** | 需要返回索引位置 |
| **TopK** | 需要返回 Top-K 个值和索引 |
| **Softmax** | 多级归约（sum + exp + div） |
| **LayerNorm** | 组合算子（Reduce + Broadcast + Elewise） |
| **Var / Std** | 多级归约 + 幂运算 |
| **LpNorm** | 多级归约 + 幂运算 |

## 设计决策

### 1. 调度器选择理由

使用 `ReduceSch`，因为：
- 专门处理归约的数据流模式（A/R 轴标记）
- 自动处理不同 PatternID 的调度策略
- 需要 workspace 支持（通过 Init 传入）

### 2. TilingData 决策

**不需要自定义 TilingData**。使用框架预定义的 `ReduceOpTilingData`。

### 3. 类型提升决策

| 归约类型 | 是否需要类型提升 | 示例 |
|---------|----------------|------|
| ReduceSum | **推荐** — 累加易溢出 | fp16 → fp32，int8 → int32 |
| ReduceMax/Min | **不需要** — 比较操作不累积误差 | 保持原类型 |
| ReduceProd | **推荐** — 连乘易溢出 | fp16 → fp32 |

类型提升通过 DAG 中的 Cast 节点实现：CopyIn → Cast(提升) → Reduce → Cast(还原) → CopyOut

### 4. 合轴逻辑（概念理解）

框架将 N 维 shape + axes 简化为更少维度：
- 每个维度标记为 **A**（保留轴）或 **R**（归约轴）
- 相邻同类型轴合并（乘积）
- 最终形成 Pattern：AR、ARA、ARAR 等

**架构师需关注**：算子的归约模式会影响 PatternID 的分布，进而影响 Kernel 的模板实例化数量。轴越复杂，实例化越多，二进制越大。

### 5. 与手写代码的边界

| 简单归约（atvoss） | 复杂归约（手写） |
|-------------------|-----------------|
| 单轴、单级 | 多轴交叉、多级 |
| 无索引输出 | 需要索引 |
| 标准操作 | 自定义归约逻辑 |
| 单输出 | 多输出 |
