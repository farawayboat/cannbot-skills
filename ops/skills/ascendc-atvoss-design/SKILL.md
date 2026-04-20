---
name: ascendc-atvoss-design
description: atvoss 框架算子设计指南（仅限 DAV_3510 / A5 / Ascend950 芯片）。用于设计阶段判断 atvoss 是否适用、选择 Elewise/Broadcast/Reduction 模式、确定调度器和 TilingData 策略、规划工程结构。当用户提到 atvoss 并涉及算子设计、模式选择、适用性判断、架构决策时使用。
---

# atvoss 算子设计指南

> 本 skill 用于 atvoss 框架的**算子设计决策**，仅适用于 DAV_3510 (A5) 芯片。API 详情请查阅 `ascendc-atvoss-devkit`。

---

## 一、适用性判断

```
芯片 = DAV_3510 (A5 / Ascend950)? ──NO→ 不适用 atvoss
     │
    YES
     │
算子类型? ──Elewise / Broadcast / Reduction → 继续
            ──其他 → 不适用
     │
Reduction? ──YES→ 需通过 6 项约束检查（见 reduction.md）
            ──NO→ 适用 atvoss
```

**不适用 atvoss 的场景**：

| 场景 | 原因 | 替代方案 |
|------|------|---------|
| 非 DAV_3510 芯片 | atvoss 仅支持 DAV_3510 | 标准 Ascend C 开发 |
| 组合模式算子（Softmax, LayerNorm） | 需要 Reduce + Broadcast + Elewise 组合 | 手写 Kernel |
| 多级归约（Var, Std） | 需要多步 Reduce | 手写 Kernel |
| 带索引归约（ArgMax, TopK） | Reduction 不支持多输出和索引输出 | 手写 Kernel |
| 直调模式（<<<>>>） | atvoss 是 registry-invoke 方式 | `ascendc-direct-invoke-template` |

---

## 二、模式选择

| 判断条件 | 模式 | 详细设计 |
|---------|------|---------|
| 所有输入输出 shape **完全相同**，逐元素计算 | **Elewise** | [elewise.md](references/elewise.md) |
| 输入 shape **不同**，需要广播对齐 | **Broadcast** | [broadcast.md](references/broadcast.md) |
| 沿轴归约，输出 shape < 输入 shape | **Reduction** | [reduction.md](references/reduction.md) |

**多 dtype 支持**：如果算子需要支持多种数据类型（half/bf16 精度提升、混合 dtype 输入等），见 [multi-dtype.md](references/multi-dtype.md)

**进阶设计指引**：

| 场景 | 参考文档 |
|------|---------|
| 算子有运行时标量参数（Fills 的 value、Adam 的 maximize 等） | [setvar-scalar.md](references/setvar-scalar.md) |
| 内置 Vec 操作不够用（多项式近似、高精度除法、复杂公式） | [custom-vf-design.md](references/custom-vf-design.md) |
| 算子有多个输出 / Inplace 更新（优化器类） | [multi-output.md](references/multi-output.md) |
| Reduction 前后有计算（ReduceLogSumExp、BCELoss 等） | [reduction-composition.md](references/reduction-composition.md) |
| 按属性/reduction 模式选择不同 DAG 变体 | [conditional-dag.md](references/conditional-dag.md) |

**典型算子**：
- Elewise：Exp, Sin, Abs, Sqrt, Neg, Relu
- Broadcast：Add, Mul, Sub, Div, Max, Min
- Reduction：ReduceSum, ReduceMax, ReduceMin, ReduceProd

---

## 三、调度器与 Tiling 选择

| 模式 | 调度器 | Tiling API | 自定义 TilingData |
|------|--------|-----------|------------------|
| Elewise | `ElementwiseSch` | `ElewiseBaseTiling` | 必须定义包装 struct（即使无额外参数） |
| Broadcast | `BroadcastSch` | `BroadcastBaseTiling` | 不需要 |
| Reduction | `ReduceSch` | `Tiling4ReduceOp` | 不需要（使用预定义 ReduceOpTilingData） |

> 调度器和 Tiling API 的具体签名请查阅 `ascendc-atvoss-devkit`

---

## 四、TilingData 决策

| 场景 | 决策 | 说明 |
|------|------|------|
| Broadcast 算子 | 不需要自定义 | 调度器内部处理 |
| Elewise 无额外参数 | 必须定义 struct 包装 EleBaseTilingData | 不能用 using 别名 |
| Elewise 有额外参数 | struct 包装 + 自定义字段 | 通过 SetVar 注入 Kernel |
| Reduction 算子 | 不需要自定义 | 使用预定义 ReduceOpTilingData |

---

## 五、工程结构规划

### atvoss 三件套

| 文件 | 位置 | 作用 |
|------|------|------|
| `{op_name}_dag.h` | `op_kernel/` | DAG 计算图定义 |
| `{op_name}_apt.cpp` | `op_kernel/` | Kernel 入口（调度器调用） |
| `{op_name}_tiling.cpp` | `op_host/arch35/` | Host Tiling（BaseTiling 调用） |

### 额外必需文件

| 文件 | 位置 | 作用 |
|------|------|------|
| `{op_name}_struct.h` | `op_kernel/arch35/` | TilingKey 定义（Elewise/Broadcast） |
| `{op_name}_tiling_key.h` | `op_kernel/arch35/` | TilingKey 定义（Reduction） |
| `custom_compile_options.ini` | `op_host/` | Kernel 编译 include 路径 |

### CMake 关键配置

- `CMAKE_CXX_STANDARD 17` — atvoss 要求
- `configure_file` — 复制 `custom_compile_options.ini` 到 autogen
- `COMPILE_OPTIONS -I.../pkg_inc/op_common` — Host 侧编译
- `-lops_base` — 链接（Elewise Tiling 必需）

---

## 六、设计 checklist

- [ ] 确认芯片为 DAV_3510
- [ ] 确认算子类型属于 Elewise / Broadcast / Reduction
- [ ] 如果是 Reduction，通过 6 项约束检查
- [ ] 确定计算公式，判断内置 Vec 操作是否满足（不满足则需自定义 VF）
- [ ] 确定是否需要 Cast 提升精度
- [ ] 确定多 dtype 支持策略（DAG 变体数量），见 [multi-dtype.md](references/multi-dtype.md)
- [ ] 确定 TilingData 策略
- [ ] 规划文件命名和目录结构
