# 条件 DAG 分发设计

## 问题背景

同一个算子可能需要多个 DAG 变体，在 Kernel 入口根据条件选择。常见场景：

| 场景 | 条件 | DAG 变体示例 |
|------|------|------------|
| 多 dtype | 输入数据类型 | WithCast / WithoutCast / MixDtype |
| 算法变体 | 算子属性 | Adam / AdamAmsgrad |
| Reduction 策略 | reduction 参数 | Sum / Mean / None（逐元素） |
| 特殊 dtype | bool 等 | BoolCompute（int8 映射） |

---

## 设计模式

### 1. 按 dtype 分发（最常见）

详见 [multi-dtype.md](multi-dtype.md)，此处不重复。

### 2. 按算子属性分发

当同一算子有不同算法变体时（如 Adam 有 amsgrad 开关），定义多个 DAG 并在 Kernel 入口用 `if constexpr` 选择。

**设计步骤**：

1. **定义属性枚举**（_struct.h 中）
   ```
   TilingKey 参数中增加属性值（如 amsgrad: 0 或 1）
   ```

2. **定义多个 DAG**（_dag.h 中）
   ```
   StandardDAG — 标准算法
   VariantDAG  — 变体算法（如多一步 Max 操作）
   ```

3. **Kernel 入口 if constexpr 分发**（_apt.cpp 中）
   ```cpp
   if constexpr (attrValue == 0) {
       using OpDag = StandardDAG<DTYPE_X1>::OpDag;
       // ...
   } else {
       using OpDag = VariantDAG<DTYPE_X1>::OpDag;
       // ...
   }
   ```

4. **Host Tiling 中设置 TilingKey**
   ```cpp
   tilingKey = GET_TPL_TILING_KEY(schMode, attrValue, dType);
   ```

### 3. 按 Reduction 策略分发

Loss 类算子通常支持 sum/mean/none 三种 reduction 模式：
- `none` → Elewise 模式（逐元素输出）
- `sum` → Reduction 模式（求和）
- `mean` → Reduction 模式（求和 + 乘 1/n）

**设计策略**：
- 定义 3 套 DAG（ElewiseDAG / SumDAG / MeanDAG）
- Host Tiling 根据 reduction 属性选择不同的 BaseTiling API
- Kernel 入口按 TilingKey 分发

---

## 与 multi-dtype 的组合

条件分发通常与多 dtype 组合使用，导致 DAG 变体数量 = dtype 变体 × 属性变体：

```
dtype (3种) × amsgrad (2种) = 6 个 DAG 变体
```

**管理策略**：
- DAG 模板参数化：`template <typename T>` 处理 dtype
- `if constexpr` 只处理属性分发
- 避免为每个组合写独立 DAG

---

## TilingKey 参数设计

### 参数组合规律

TilingKey 参数在三个文件中**顺序和数量必须完全一致**（_struct.h 声明、_tiling.cpp 生成、_apt.cpp 接收）。

**固定约定**：
- **第 1 个参数始终是 `schMode`** — 控制调度策略（由框架 DoTiling 自动计算）
- **第 2+ 个参数用于 DAG 变体选择** — dtype、算法属性、reduction 模式等

### 三种模式的典型组合

**Elewise 模式**：

| 复杂度 | TilingKey 参数 | 示例算子 | Kernel 实例化数 |
|-------|--------------|---------|---------------|
| 简单 | `schMode` | Abs | 2 |
| 标准 | `schMode, dType` | Sin, Reciprocal | 2 × N(dtype) |
| 算法变体 | `schMode, attrWork` | Exp | 2 × N(变体) |
| 复合 | `schMode, attr, dType` | ApplyAdamW | 2 × N(attr) × N(dtype) |

> Elewise 的 schMode 来源：`tilingData->baseTiling.scheMode`（直接读结构体，GetScheMode() 是 private）

**Broadcast 模式**：

| 复杂度 | TilingKey 参数 | 示例算子 | Kernel 实例化数 |
|-------|--------------|---------|---------------|
| 简单 | `schMode` | Add, Mul, Sub | 16 |
| 带属性 | `schMode, attr1, attr2...` | BCEGrad(schMode, Reduction, HasWeight) | 16 × N(attr) |

> Broadcast 的 schMode 来源：`brcBaseTiling.GetSchMode()`（public 方法）
> Broadcast 的 schMode 值域较大（1,2,101-109,201-202,301-305,999），实例化数量较多

**Reduction 模式**：

| 复杂度 | TilingKey 参数 | 示例算子 |
|-------|--------------|---------|
| 标准 | `REDUCE_TPL_KEY_DECL()` (3 个隐藏参数) | ReduceSum, ReduceMax |
| 非连续 | `REDUCE_TPL_KEY_DECL_NON_CONTIGUOUS()` (4 个隐藏参数) | ReduceSum |
| 带额外参数 | `GEN_REDUCE_TILING_KEY(key, extra1, extra2)` | BCELoss, LpNormV2 |

> Reduction 使用框架宏管理参数，开发者通常不需要手动拆分

### 设计决策

```
你的算子需要几个 TilingKey 参数？

只需 schMode（单 dtype、单算法）
  → 1 个参数，最简

需要区分 dtype（多 dtype 不同 DAG）
  → 2 个参数：schMode + dType

需要区分算法变体（amsgrad 开关、reduction 策略等）
  → 2-3 个参数：schMode + attr [+ dType]

每多一个参数，实例化数量翻倍，需权衡二进制大小
```

**每增加一个参数，kernel 实例化数量翻倍**。设计时需权衡：
- 参数值域越小越好（如 bool 只有 0/1）
- 不必要的参数不要加入 TilingKey

---

## 设计 checklist

- [ ] 识别算子是否有多个算法变体
- [ ] 确定分发条件（dtype / 属性 / reduction 模式）
- [ ] 设计 DAG 变体，尽量用模板参数化复用
- [ ] 确定 TilingKey 参数组合（第 1 个始终是 schMode）
- [ ] 评估 kernel 实例化数量（参数值域的乘积）
- [ ] 确认 _struct.h、_tiling.cpp、_apt.cpp 三处参数顺序一致
- [ ] Kernel 入口 `if constexpr` 覆盖所有分支
- [ ] Host Tiling 的 TilingKey 设置与 Kernel 分支一致
