# AddCustom 方案评审报告

**状态**: ⚠️ 条件通过（3 项 MEDIUM 需在开发阶段确认）

**设计文档**: operators/add_custom/docs/DESIGN.md
**需求文档**: operators/add_custom/docs/REQUIREMENTS.md
**L0 数学契约**: operators/add_custom/docs/spec.yaml

**评审日期**: 2026-05-28
**评审方法**: 条款级评审（按 ascendc-ops-architect 场景四维度）

---

## 评审摘要

| 维度 | 条款 | 状态 | 说明 |
|------|------|------|------|
| spec 一致性 | DESIGN-SPEC-1 | ✅ | §8 一致性映射章节完整覆盖 20+ spec-owned 字段 |
| 算法 | DESIGN-ALGO-1 | ✅ | 数学公式与 spec 一致 |
| 算法 | DESIGN-ALGO-2 | ✅ | 边界条件显式承接 |
| Tiling | DESIGN-TIL-1 | ✅ | 多核切分均衡 |
| Tiling | DESIGN-TIL-2 | ✅ | UB 预算 ≤ 184KB，显式列表 |
| Tiling | DESIGN-TIL-3 | ✅ | TilingKey 与分支一一对应 |
| API | DESIGN-API-1/2/3 | ⚠️ | API 验证为待定状态，详见 API 演练记录 |
| 分支 | DESIGN-BRANCH-1 | ✅ | 分支场景覆盖表完备 |
| 需求承接 | DESIGN-REQ-1 | ✅ | §4 所有规格均承接 |
| 性能 | DESIGN-PERF-1 | ⚠️ | 基础流水线，DoubleBuffer 计划在后续迭代 |
| **流水线同步** | **DESIGN-API-4** | **⚠️** | **EnQue/DeQue 使用模式需确认正确性（见下）** |

**条款总数**: 11 | 通过: 8 | 发现问题(⚠️ MEDIUM): 3 | 失败(HIGH): 0

---

## 1. DESIGN-SPEC-1: spec.yaml 一致性映射 ✅

§8「spec.yaml 一致性映射」章节（第758-843行）完整覆盖以下字段的承接位置：

| 类别 | spec 字段数 | 映射状态 |
|------|-----------|---------|
| dtype_policy | 字段: supported_combinations, promotion, dtype_set | ✅ 全部映射到 §3.7 |
| shape 约束 | 字段: shape_rule, rank_range, shape_constraints | ✅ 全部映射到 §2.4/§3.3 |
| broadcast | 字段: kind: numpy | ✅ 映射到 §1.3/§3.5 |
| math_semantics | 字段: formula, reference_oracle, invariants | ✅ 映射到 §1.3/§1.2 |
| boundary_conditions | 6个 case | ✅ 全部有承接 |
| extreme_inputs | 3个 case | ✅ 全部有承接 |
| numerical_tolerance | 3个 dtype 的 rtol/atol | ✅ 映射到 §5.2 |
| determinism | required, accumulation_order, bitwise_reproducible | ✅ 映射到 §4.1 |
| 其他字段 | category, paradigms, supported_chips, error_codes | ✅ 全部有承接 |

**未承接字段说明**：`numerical_stability: required: false` 和 `aliasing: none` 有合理理由说明不需在设计中体现。

> ✅ **结论**: §8 一致性格映射覆盖完整，FIELD 值取自 spec.yaml 而非 REQUIREMENTS.md 重新解释，无冲突。

---

## 2. DESIGN-ALGO-1/2: 算法数学语义和边界条件 ✅

**数学公式**：
- `output = input1 + input2`，与 spec.yaml §math_semantics.formula 完全一致
- 广播规则描述为 numpy 标准，与 spec.yaml §broadcast.kind 一致

**边界条件承接**：

| 边界条件 | 承接策略 | 状态 |
|---------|---------|------|
| shape 完全相同（无广播） | TK_ELEWISE (§3.4) | ✅ |
| 广播-标量+tensor | TK_BROADCAST + OneDim (§3.5.4) + Adds 优化 | ✅ |
| 广播-[1,N]+[M,N] | TK_BROADCAST + MultiDim (§3.5.5) + Broadcast API | ✅ |
| 空 Tensor | dim0=0 时 Kernel 跳过计算 | ✅ |
| rank=0 标量 | OneDim 分支处理 | ✅ |
| 广播不合法 | infershape 阶段检测报错 | ✅ |
| NaN 传播 | Add API 的 IEEE 754 语义 | ✅ |
| +inf + -inf → NaN | IEEE 754 加法语义 | ✅ |
| fp16 上溢边界 | dtype 精度保证 | ✅ |

> ✅ **结论**: 所有边界条件的承接策略明确且合理。

---

## 3. DESIGN-TIL-1/2/3: Tiling 策略 ✅

### 3.1 TilingKey 设计

| TilingKey | 名称 | 触发条件 | 策略 |
|-----------|------|---------|------|
| 0x00 | TK_ELEWISE | input1.shape == input2.shape | 1D 线性处理 |
| 0x01 | TK_BROADCAST | input1.shape != input2.shape | 运行时子分支：OneDim / MultiDim |

**分支覆盖表(§2.4)** 覆盖 3 种场景（元素加/广播合轴后1D/广播合轴后>1D），无遗漏。

### 3.2 UB 预算

| 平台 | 总 UB | 向量可用 | 系统保留 |
|------|-------|---------|---------|
| DAV_2201 (Ascend910B) | 192 KB | 184 KB | 8 KB |

**UB 占用核算（独立验证）**：

| 场景 | Buffer | 计算 | 占用 | 阈值 | 状态 |
|------|--------|------|------|------|------|
| FP32 最坏 | `3 × ubFormer × 4B` | 3 × 15680 × 4 | **183.75 KB** | ≤ 184 KB | ✅ |
| FP16/BF16 | `3 × ubFormer × 2B` | 3 × 31360 × 2 | **183.75 KB** | ≤ 184 KB | ✅ |

> 📝 **注**: 文档中 fp16/bf16 ubFormer=31232（略保守），独立核算建议 31360。两者均在预算内，不影响设计正确性。

### 3.3 Broadcast Tiling 算法

采用四步法：补维 → 合轴 → UB 切分（最内轴累乘判定 ubSplitAxis）→ 多核切分。算法描述清晰，步骤可验证。

> ✅ **结论**: Tiling 策略合理，UB 预算在限制内。

---

## 4. DESIGN-API-1/2/3: API 验证记录 ⚠️

### API 演练记录

| API | 文档来源 | 已读配图 | 关键参数推导 | 结论 |
|-----|----------|---------|-------------|------|
| **DataCopyPad** | api-best-practices/references/api-datacopy.md | N/A（无配图） | 参数：`(dst, src, {blockCount, blockLen, srcStride, dstStride})`；blockLen 单位 byte；stride 单位：GM 侧 byte, UB 侧 DataBlock(32B) | ✅ 选择正确，符合 "优先 DataCopyPad" 原则 |
| **Add** | api-best-practices/references/api-arithmetic.md | N/A | 签名：`Add<T>(dst, src0, src1, count)`；dst/src 可别名；count 无限制(非 Vector API repeatTimes) | ✅ 标准用法 |
| **Adds** | api-best-practices/references/api-arithmetic.md | N/A | 签名：`Adds<T>(dst, src, scalarValue, count)`；单行标量操作最优方案 | ✅ 适用于 OneDim 广播优化 |
| **Broadcast** | (参考知识，无本地文档) | N/A | 签名：`Broadcast<T, NDim, Axis>(dst, src, dstShape, srcShape, tmpBuffer)`；仅支持 dim=1/2 | ⚠️ 已识别限制并备有 fallback |
| **DataCopy** | api-best-practices/references/api-datacopy.md | N/A | 要求 32B 对齐；设计未使用（以 DataCopyPad 替代） | ✅ 正确遵守黑名单规则 |

### 4.1 关键发现: EnQue/DeQue 流水线同步模式 ⚠️

**问题描述**：DESIGN §3.4.3 (第429-453行) 中的 Kernel 循环代码使用以下模式：

```cpp
for (...) {
    LocalTensor<T> input1Local = inQueue.AllocTensor<T>();
    DataCopyPad(input1Local, ...);   // MTE2: CopyIn
    // ← 无 EnQue/DeQue 屏障
    LocalTensor<T> input2Local = inQueue.AllocTensor<T>();
    DataCopyPad(input2Local, ...);   // MTE2: CopyIn
    // ← 无 EnQue/DeQue 屏障
    LocalTensor<T> outputLocal = outQueue.AllocTensor<T>();
    Add(outputLocal, input1Local, input2Local, curLen);  // Vector: Compute
    // ← 无 EnQue/DeQue 屏障
    DataCopyPad(outputGm + offset, outputLocal, ...);    // MTE3: CopyOut
    // ← EnQue/DeQue 在 CopyOut 之后
    outQueue.EnQue(outputLocal);
    inQueue.DeQue(input1Local);
    inQueue.DeQue(input2Local);
}
```

**问题**: Ascend C 标准流水线模型中，`EnQue`/`DeQue` 用于 MTE2/Vector/MTE3 之间的同步。标准模式为：

```
AllocTensor → DataCopy(MTE2) → EnQue → [同步点] → DeQue → Compute(Vector) → EnQue → [同步点] → DeQue → DataCopy(MTE3)
```

当前代码中 EnQue/DeQue 仅在循环末尾使用，缺少 MTE2→Vector 和 Vector→MTE3 之间的同步屏障，可能导致 Vector 读取未就绪的 UB 数据。

**影响**: 可能引起数据竞争或计算结果错误。

**建议**:
- 方案 A：使用标准 `EnQue`/`DeQue` 流水线模式建立同步点
- 方案 B：如确认单 buffer 模式下 MTE2/Vector 自动同步，需在文档中明确注明依据

**严重度**: MEDIUM（需在迭代一穿刺前验证/修正）

### 4.2 API 验证状态说明

§3.6 中所有 API 为 ⏳待验证 状态。这对于设计阶段是预期的，但需注意：

1. **`Broadcast` 静态接口**: RISK 中已识别仅支持 dim=1/2，需在开发阶段确认是否满足 add_custom 的多维广播场景
2. **`Adds<T>` 对 bfloat16**: RISK 中已注明 bf16 无 TensorScalar 变体，fallback 到 Duplicate+Add；需在开发阶段确认
3. **FP16/BF16 精度策略**: 设计直接使用 `Add<half>` 而非升精度 FP32，与 api-best-practices §场景3 的"默认升精度"建议略有出入。对于 elementwise Add，单次操作精度损失在 ULP 级别，满足 spec 的 rtol/atol 要求，可在迭代一验证后确认

> ⚠️ **结论**: API 选型架构上正确，但需在开发阶段完成正式文档验证和流水线同步确认。

---

## 5. DESIGN-BRANCH-1: 分支场景覆盖表 ✅

| 场景 | 触发条件 | TilingKey | 策略 | 状态 |
|------|---------|-----------|------|------|
| 元素加（无广播） | input1.shape == input2.shape | 0x00 TK_ELEWISE | EleWise 1D 线性处理 | ✅ |
| 广播（合轴后 1D） | 合轴后单维、含标量 | 0x01 TK_BROADCAST → OneDim | Adds 或 DataCopy+Add | ✅ |
| 广播（合轴后 >1D） | 合轴后多维、含广播轴 | 0x01 TK_BROADCAST → MultiDim | Broadcast 静态接口 | ✅ |

**运行时子分支切换** 在 Kernel 内部通过 `tilingData.shapeLen` 条件判断，TilingData 结构体包含 `shapeLen` 字段。

> ✅ **结论**: 分支场景覆盖完备，无遗漏。

---

## 6. DESIGN-REQ-1: 需求承接核查 ✅

| REQUIREMENTS §4 要求 | DESIGN 承接位置 | 状态 |
|-------------------|----------------|------|
| 数学公式: output = input1 + input2 | §1.3 | ✅ |
| 输入 0-8 维 | §3.3.1 outputDims[8] 限制 | ✅ |
| 数据类型: fp16/bf16/fp32 | §3.7 模板参数化 | ✅ |
| 广播支持 | §2.4 TilingKey 0x01 + §3.5 | ✅ |
| 精度: fp16 atol=1e-3 | §5.2 精度风险 | ✅ |
| 精度: bf16 atol=1e-2 | §5.2 精度风险 | ✅ |
| 精度: fp32 atol=1e-4 | §5.2 精度风险 | ✅ |
| 确定性计算 | §4.1 天然确定性 | ✅ |
| ACLNN 接口 | §2.1 op_api 模块 | ✅ |
| GE 图模式 | §2.1 op_graph 模块 | ✅ |

> ✅ **结论**: 所有 REQUIRMENTS §4 规格均已承接。

---

## 7. DESIGN-PERF-1: 性能优化策略 ⚠️

| 优化项 | 当前设计 | 后续规划 | 状态 |
|--------|---------|---------|------|
| 多核切分 | ✅ blockFormer/blockNum 计算 | - | ✅ |
| 512 元素对齐 | ✅ ELEM_ALIGN_FACTOR | - | ✅ |
| 标量优化(Adds) | ✅ OneDim 分支 | - | ✅ |
| DoubleBuffer 流水线 | ❌ 基础流水线 | 迭代二/三 | ⚠️ 可接受 |
| 负载均衡 | ✅ 首尾 block 区分处理 | - | ✅ |

> ⚠️ **结论**: 基础流水线方案合理，DoubleBuffer 作为迭代二/三的目标。迭代一穿刺期间性能不是核心目标，可接受。

---

## 8. 整体评估

### 设计亮点

1. **§8 spec.yaml 一致性映射**: 作为 spec-owned 字段的完整索引，覆盖细致，体现了良好的设计规范
2. **Tiling 策略**: 二分支 TilingKey + 运行时子分支，覆盖所有 shape 场景
3. **风险预判**: §5 对 Broadcast 限制、bfloat16 Adds 支持、对齐约束等风险有明确缓解措施
4. **UB 预算量化**: 每个 TilingKey 有显性的 UB 预算表和容量验证

### 需关注项

| # | 严重度 | 条款 | 问题 | 建议 |
|---|--------|------|------|------|
| 1 | MEDIUM | DESIGN-API-4 | EnQue/DeQue 流水线同步模式需验证 | 需确认单 buffer 模式下 MTE2→Vector→MTE3 同步机制是否正确，或改用标准 EnQue/DeQue 模式 |
| 2 | MEDIUM | DESIGN-API-1 | 所有 API 为待验证状态 | 开发阶段需逐一查阅官方文档确认参数签名和平台支持 |
| 3 | MEDIUM | DESIGN-PERF-1 | 基础流水线，无双缓冲 | 合理但需在迭代计划中跟踪 DoubleBuffer 的集成时间点 |

### 总体结论

**状态**: ⚠️ **条件通过**

设计覆盖了所有 spec-owned 字段映射、Tiling 分支、UB 预算和需求承接。需在开发阶段确认以下 3 项 MEDIUM 关注点：
1. EnQue/DeQue 流水线同步模式正确性（最高优先级，影响迭代一穿刺）
2. 各 API 的正式文档验证
3. DoubleBuffer 迭代规划执行

无 HIGH 严重度问题，设计可进入下一阶段。
