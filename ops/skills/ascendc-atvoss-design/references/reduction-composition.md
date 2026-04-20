# Reduction 组合模式设计

## 问题背景

许多实际算子不是单纯的 Reduce，而是 **预处理 → Reduce → 后处理** 的组合：

| 算子 | 预处理 | 归约 | 后处理 |
|------|--------|------|--------|
| ReduceLogSumExp | Exp(x) | ReduceSum | Log(result) |
| ReduceMean | — | ReduceSum | Muls(1/n) |
| BinaryCrossEntropy(sum) | y*log(x)+(1-y)*log(1-x) | ReduceSum | — |
| L2Loss | Square(x) | ReduceSum | Muls(0.5) |

atvoss 的 Reduction 模式**支持**这种组合 — 预处理和后处理可以直接放在 DAG 中。

---

## DAG 设计模式

### 仅归约（最简场景）

```
CopyIn → ReduceSumOp → CopyOut
```

### 预处理 + 归约

```
CopyIn → [Cast] → CustomVF/Vec计算 → ReduceSumOp → [Cast] → CopyOut
```

示例（ReduceLogSumExp）：
```
CopyIn → Exp → ReduceSumOp → Log → CopyOut
```

### 归约 + 后处理

```
CopyIn → ReduceSumOp → Muls(scale) → CopyOut
```

示例（ReduceMean）：
```
CopyIn → Cast<float> → ReduceSumOp<float> → Muls(1/n) → Cast<T> → CopyOut
```

### 预处理 + 归约 + 后处理

```
CopyIn → CustomVF → ReduceSumOp → Muls(weight) → CopyOut
```

示例（BinaryCrossEntropy with mean reduction）：
```
CopyIn(x,y) → BCE_CustomVF → ReduceSumOp → Muls(1/n) → CopyOut
```

---

## 与 Elewise + Reduction 拆分的区别

| 方案 | 做法 | 优劣 |
|------|------|------|
| **DAG 内组合** | 预处理和归约在同一个 DAG 中 | 框架自动优化流水线，减少 GM 读写 |
| **拆分两个算子** | 先 Elewise 算子，再 Reduction 算子 | 简单但多一次 GM 读写 |

**推荐**：如果预处理是简单的逐元素操作（几步 Vec 或短 CustomVF），优先在 DAG 内组合。

---

## 不适用 DAG 内组合的场景

以下场景必须拆分为独立算子，不能放在同一个 Reduction DAG 中：

| 场景 | 原因 |
|------|------|
| 多级归约（Var = Mean → Sub → Square → Mean） | atvoss Reduction 只支持单级 |
| 预处理依赖归约结果（Softmax = Exp(x-max(x))） | 需要先归约再逐元素 |
| 预处理与归约轴不同 | 框架按统一轴处理 |

---

## 后处理中的标量参数

后处理中的标量（如 ReduceMean 的 `1/n`）通过 `Placeholder::Var` + `SetVar` 注入：

```
ReduceSumOp → Muls(Var<float, 0>) → CopyOut
```

Host Tiling 中计算并填充：
```cpp
tilingData->scale = 1.0f / totalElements;
```

详见 [setvar-scalar.md](setvar-scalar.md)

---

## 设计 checklist

- [ ] 分析算子公式，拆分为 预处理 / 归约 / 后处理
- [ ] 预处理是否可用内置 Vec 或简单 CustomVF 实现
- [ ] 确认是否为单级归约（多级则不能用 atvoss Reduction）
- [ ] 后处理是否需要标量参数（→ SetVar）
- [ ] 确认是否需要类型提升（归约推荐 Cast 到 float）
