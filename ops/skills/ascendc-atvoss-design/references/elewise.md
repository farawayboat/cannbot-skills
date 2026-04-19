# Elewise 模式设计要点

## 模式特征

**Elewise（Elementwise）**：所有输入输出 shape 完全相同，逐元素独立计算，无跨元素依赖。

## 典型算子

| 算子 | 计算公式 |
|------|----------|
| Abs | `out[i] = |x[i]|` |
| Exp | `out[i] = exp(x[i])` |
| Sin | `out[i] = sin(x[i])` |
| Sqrt | `out[i] = sqrt(x[i])` |
| Neg | `out[i] = -x[i]` |
| Relu | `out[i] = max(0, x[i])` |

## 设计决策

### 1. 为什么选 Elewise 而不是 Broadcast？

- 所有输入 shape **完全相同** → Elewise
- 输入 shape 相同但使用两输入的简单算子（如两个相同 shape 的 tensor 相加）→ Elewise 也可以，但 Broadcast 同样支持
- **关键区别**：Elewise 用 `CopyIn`（普通搬入），Broadcast 用 `CopyInBrc`（广播搬入）。如果 shape 相同，CopyIn 更直接

### 2. 调度器选择理由

使用 `ElementwiseSch`，因为：
- 需要手动控制 Init / Process 流程
- 支持通过 `SetVar` 注入运行时参数
- 两输入 shape 相同时也可使用

### 3. TilingData 决策

| 情况 | 决策 |
|------|------|
| 无额外参数（如 Abs） | 必须定义 struct 包装 EleBaseTilingData |
| 有额外参数（如 Fills 的 value） | struct 包装 + 添加自定义字段 |

**设计误区**：不能用 `using MyTilingData = EleBaseTilingData`，必须定义 struct。

### 4. DAG 设计思路

- 一元操作：CopyIn → 计算 → CopyOut
- 带 Cast：CopyIn → Cast(提升) → 计算 → Cast(还原) → CopyOut
- 二元操作（相同 shape）：两个 CopyIn → 计算 → CopyOut

**Cast 对称性**：入口 Cast 提升精度，出口必须 Cast 还原。

### 5. MemLevel 选择

- 默认使用 `LEVEL_2`（最大优化）
- DAG 节点多导致 "Buffer count exceeded 32" 时降级到 `LEVEL_1` 或 `LEVEL_0`

### 6. 内置 Vec 操作不够用？

许多看似简单的算子（Log, Exp, Round, Tanh）实际需要自定义向量函数（Custom VF）。设计阶段需判断计算公式是否能用内置 Vec 操作实现：
- 多项式近似（Log, Exp, Rsqrt）→ 需要自定义 VF
- 特殊舍入（Round, Ceil, Trunc）→ 需要自定义 VF
- 复杂控制流（Tanh, Sign, Softplus）→ 需要自定义 VF
- 包含除法且精度敏感 → 需要自定义 VF（高精度 Div）
