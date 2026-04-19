# Broadcast 模式设计要点

## 模式特征

**Broadcast（广播）**：输入 shape 不同，需要广播对齐后逐元素计算。

## 典型算子

| 算子 | 计算公式 |
|------|----------|
| Add | `out[i] = x1[i] + x2[i]` |
| Sub | `out[i] = x1[i] - x2[i]` |
| Mul | `out[i] = x1[i] * x2[i]` |
| Div | `out[i] = x1[i] / x2[i]` |
| Max | `out[i] = max(x1[i], x2[i])` |
| Min | `out[i] = min(x1[i], x2[i])` |
| Pow | `out[i] = x1[i] ^ x2[i]` |

## 设计决策

### 1. 与 Elewise 的选择边界

| 条件 | 选择 |
|------|------|
| 输入 shape **不同** | 必须用 Broadcast |
| 输入 shape **相同**，两输入 | Elewise 或 Broadcast 均可 |
| 单输入 | 必须用 Elewise |

**推荐**：两输入算子优先考虑 Broadcast，即使 shape 可能相同。BroadcastSch 能自动处理 shape 相同和不同两种情况，设计更通用。

### 2. CopyInBrc vs CopyIn

- Broadcast 模式**必须**使用 `CopyInBrc`（广播搬入）
- Elewise 模式使用 `CopyIn`（普通搬入）
- 这是两种模式在 DAG 定义上的**核心差异**

### 3. 调度器选择理由

使用 `BroadcastSch`，因为：
- 最简洁：裸传 `GM_ADDR tiling`，无需手动 GET_TILING_DATA
- `Process()` 一次性完成所有操作
- 不需要 TPipe、不需要 REGISTER_TILING_DEFAULT

### 4. TilingData 决策

**不需要自定义 TilingData**。BroadcastSch 内部自动处理。

### 5. 广播方式选择

框架自动在 NDDMA 和 UB BRC 之间选择最优方式，开发者无需干预：

| 方式 | 说明 |
|------|------|
| **NDDMA** | 硬件直接支持广播搬入，大多数场景 |
| **UB BRC** | UB 内部广播，特殊形状优化 |

schMode 由 `BroadcastBaseTiling.DoTiling()` 自动计算。

### 6. DAG 设计思路

- 基础：两个 CopyInBrc → 计算 → CopyOut
- 多操作组合：CopyInBrc → 各自计算 → 合并 → CopyOut（如 AbsAdd = Abs + Abs + Add）
- 带 Cast：CopyInBrc → Cast → 计算 → Cast → CopyOut
