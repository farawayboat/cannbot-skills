# matmul_bf16 测试设计评审报告

## 评审信息

| 属性 | 值 |
|------|------|
| 算子名称 | matmul_bf16 |
| 评审日期 | 2026-06-05 |
| 评审依据 | spec.yaml (L0数学契约) + REQUIREMENTS.md + TEST.md + testcases/ |
| 评审场景 | test-design-review (CP2前置) |

---

**状态**: ✅通过

**条款总数**: 7 | 通过: 5 | 发现问题(HIGH): 0 | 需关注(MED): 3 | 建议(LOW): 1

---

## spec.yaml 测试映射核对

| spec 字段 | TEST.md 承接位置 | 状态 |
|-----------|-----------------|------|
| `dtype_policy.supported_combinations` | §3 dtype 矩阵 | ✓ |
| `outputs[].shape_rule` / `broadcast` | §4 shape 用例 | ✓ |
| `boundary_conditions[]` | §6 L2 异常用例 | ✓ |
| `extreme_inputs[]` | §5 L1 极端输入用例 | ✓ |
| `math_semantics.reference_oracle` | §7 golden 参考 | ✓ |
| `numerical_tolerance.per_dtype` | §8 精度验收标准 | ✓ |
| `determinism` | §5.4 确定性测试 | ✓ |

**TEST-SPEC-1 结论**: ✓ 通过 — spec.yaml 测试映射章节完整，7项 spec-owned 字段全部有承接位置和用途说明。

---

## dtype 覆盖核对 (TEST-SPEC-2)

spec.yaml `dtype_policy.supported_combinations` 唯一组合：

| spec dtype 组合 | TEST.md 承接 | 用例覆盖 | 状态 |
|-----------------|-------------|---------|------|
| bf16×bf16→bf16 | §3.1 dtype 矩阵 | L0: 5个, L1: 25个 | ✓ |

不支持的 dtype 组合（L2异常）：

| spec 不支持组合 | TEST.md 承接 | L2 用例 | 状态 |
|----------------|-------------|---------|------|
| float16→float16 | §3.2 | L2_005 | ✓ |
| float32→float32 | §3.2 | L2_006 | ✓ |

**TEST-SPEC-2 结论**: ✓ 通过 — dtype 组合全覆盖，唯一支持组合在 L0/L1 均有用例，不支持组合在 L2 有报错用例。

---

## 边界/极端覆盖核对 (TEST-SPEC-3)

### boundary_conditions 覆盖

| spec boundary_conditions 项 | 期望覆盖 | 实际用例 | 状态 |
|----------------------------|---------|---------|------|
| [0] K维不匹配 → 报错 | L2 | L2_001 | ✓ |
| [1] K维=0 → 报错 | L2 | L2_002 | ✓ |
| [2] transA=true → 报错 | L2 | L2_003 | ✓ |
| [3] transB=false → 报错 | L2 | L2_004 | ✓ |
| [4] rank=2标准矩阵乘法 → matches_oracle | L0+L1 | L0_004 / L1_009 | ✓ |
| [5] 非bf16 dtype → 报错 | L2 | L2_005 + L2_006 | ✓ |

### extreme_inputs 覆盖

| spec extreme_inputs 项 | 期望覆盖 | 实际用例 | 状态 |
|------------------------|---------|---------|------|
| 含NaN (inject_nan_one_element) | L1 | L1_011 + L1_012 | ✓ (见MED-1) |
| 全零 (zero_propagation invariant) | L1 | L1_010 + L1_024 | ✓ |
| K维很大 + bf16 (fp32 accumulator) | L1 | L1_013 + L1_014 | ✓ (见MED-2) |

**TEST-SPEC-3 结论**: ✓ 通过（有2处MED需关注） — 所有 boundary_conditions 和 extreme_inputs 项均有对应用例覆盖。

---

## 精度判据核对 (TEST-SPEC-4)

spec.yaml `numerical_tolerance.per_dtype.bfloat16`:
- rtol: 7.81e-03
- atol: 7.81e-03
- metric: max_relative

TEST.md §8.1 精度阈值表:

| 输出 dtype | rtol | atol | metric | 与spec一致性 |
|-----------|------|------|--------|-------------|
| bfloat16 | 7.81e-03 | 7.81e-03 | max_relative | ✓ 完全一致 |

TEST.md §7.3 精度比对方法:
- MERE = max(|C_npu - C_golden| / (|C_golden| + threshold)), threshold = 2^-7 ≈ 0.00781
- MARE < 0.0781 (10×threshold)

**补充说明**: MERE/MARE 阈值来自 REQUIREMENTS.md §4.4 的浮点计算社区标准解释，spec.yaml 只定义了 rtol/atol/metric，MERE/MARE 是对 rtol/atol 的展开解释，逻辑一致，不构成冲突。

**TEST-SPEC-4 结论**: ✓ 通过 — 精度判据完全从 spec.yaml 取值，无自行设定或使用默认值。

---

## oracle 一致性核对 (TEST-SPEC-5)

spec.yaml `math_semantics.reference_oracle`:
- framework: torch
- api: torch.matmul
- kwargs: {}
- available_for_dtype: [bfloat16]
- absent: false

TEST.md §7.2 golden 实现:
```python
A_fp32 = A_bf16.float()
B_fp32 = B_bf16.float()
B_T_fp32 = B_fp32.transpose(-2, -1)
C_fp32 = torch.matmul(A_fp32, B_T_fp32)
C_bf16 = C_fp32.bfloat16()
```

**一致性分析**:
- oracle API: torch.matmul ✓ — 与 spec `reference_oracle.api` 一致
- transB=true 处理: B.transpose(-2,-1) ✓ — 匹配 spec formula `np.matmul(a, b_transposed)`
- fp32 中间计算: A.float() @ B.T.float() ✓ — 匹配 L0C fp32 累加语义（spec `accumulator_dtype: float32`）
- 最终 bf16 cast: .bfloat16() ✓ — 匹配 Fixpipe cast 输出
- spec `absent: false` ✓ — oracle 可用，TEST.md 有完整 golden 实现

**TEST-SPEC-5 结论**: ✓ 通过 — golden 计算方式与 spec reference_oracle 完全一致。

---

## 用例分级核对 (TEST-COV-1)

| 分级维度 | L0 用例特征 | L1 用例特征 | 评估 |
|---------|-----------|-----------|------|
| 正常 shape | 5个核心shape (小/中/大对齐 + 非对齐 + 非对称) | 18个扩展shape (最小/向量×矩阵/大尺寸/非对齐/大K等) | ✓ |
| dtype | bf16唯一组合 | bf16唯一组合 + 极端值域 | ✓ |
| 边界/extreme | 不包含 | NaN/全零/大K/Inf/大值域/负值域/确定性 | ✓ |
| 报错场景 | 不包含 | 不包含 (L2负责) | ✓ |

**关键路径覆盖**: L0 包含 [16,16] 小对齐、[3,4] 非对齐（spec boundary rank=2标准矩阵乘法）、[32,128] 非对称 — 核心功能路径在 L0。 ✓

**边界/extreme 分配**: NaN/全零/大K/Inf 在 L1，报错场景在 L2 — 分级合理。 ✓

**TEST-COV-1 结论**: ✓ 通过 — L0/L1/L2 分级合理，关键路径在 L0，边界/extreme 在 L1，异常报错在 L2。

---

## 需求承接核对 (TEST-REQ-1)

| REQUIREMENTS.md 验收项 | TEST.md 承接位置 | 状态 |
|----------------------|-----------------|------|
| §4.4 bf16精度标准 (MERE<0.00781, MARE<0.0781) | §8 精度验收标准 + §7.3 精度比对方法 | ✓ |
| §5.3 transA/transB约束 (仅false/true) | §6 L2_003 (transA=true报错) + L2_004 (transB=false报错) | ✓ |
| §5.3 shape约束 (A.shape[1]==B.shape[1]) | §4 shape用例 + §6 L2_001 (K不匹配报错) | ✓ |
| §5.3 边界情况 (空tensor不支持) | §6 L2_002 (K=0报错) | ✓ |
| §7 性能要求 (利用率>80%, 带宽>70%) | §9 性能验收标准 | ✓ |
| §8.3 确定性计算 | §5.4 确定性测试 (L1_010 + L1_025) | ✓ |
| §8.1 L0C fp32累加 | §7.2 golden匹配fp32语义 + §5.3 大K累加验证 | ✓ |
| §8.4 transA/transB限定 + Blaze路径限定 | §6 L2_003/L2_004报错用例 | ✓ |

**TEST-REQ-1 结论**: ✓ 通过 — REQUIREMENTS.md 中所有验收口径和特殊约束均有对应测试项。

---

## 问题清单

| 条款 ID | 严重度 | 证据(TEST.md 位置) | spec.yaml 依据 | 修复建议 |
|---------|--------|--------------------|---------------|----------|
| TEST-SPEC-3 | MED | §5.1 L1_011/L1_012: 预期行为描述为"C含NaN" | spec `extreme_inputs[含NaN]` machine_check.scope="整张tensor" | **TEST.md表述更准确**：MatMul中单元素NaN只传播到包含该NaN的行/列，不会导致整张tensor NaN。建议：回spec修订scope为"affected_rows_or_columns"；TEST.md "C含NaN"表述保留但补充说明"NaN传播到对应行/列，非整张tensor" |
| TEST-SPEC-3 | MED | §5.3 L1_013/L1_014: A range=[0.001,0.001], B range=[-1,1] | spec `extreme_inputs[K维很大]` patterns要求A和B均为 `{pattern: "all_same(0.001)", target: a}` 和 `{pattern: "all_same(0.001)", target: b}` | L1_013/L1_014的B输入应改为all_same(0.001)以匹配spec pattern；或保留当前设计但在TEST.md中明确标注"偏离spec pattern，B使用随机值以增加累加验证多样性"，并记录偏离原因 |
| TEST-SPEC-1 | MED | §5.4 确定性测试: "验证输出完全一致（逐元素比对）" | spec `determinism.bitwise_reproducible=false` | "完全一致"暗示bitwise一致，与spec矛盾。建议改为"验证输出数值一致（在精度阈值rtol/atol内逐元素比对）" |
| TEST-SPEC-3 | LOW | §5.5 L1_015/L1_016: Inf传播测试 | spec `extreme_inputs` 不包含Inf case | Inf测试是合理扩展但不在spec中。建议：在TEST.md §5.5标注"扩展用例（非spec extreme_inputs，来源：REQUIREMENTS §8.1边界情况推理）" |

---

## 评审总结

### 通过项 (5/7)

1. **TEST-SPEC-1**: spec.yaml 测试映射章节完整 ✓
2. **TEST-SPEC-2**: dtype 组合全覆盖 ✓
3. **TEST-SPEC-4**: 精度判据与spec完全一致 ✓
4. **TEST-SPEC-5**: oracle 与 spec reference_oracle 一致 ✓
5. **TEST-COV-1**: L0/L1/L2 分级合理 ✓
6. **TEST-REQ-1**: 需求承接完整 ✓

### 需关注项 (3 MED)

1. **MED-1**: NaN传播 scope — spec"整张tensor"与MatMul实际传播行为不符，需spec侧修订或TEST.md补充说明
2. **MED-2**: 大K累加 pattern — L1_013/L1_014 B输入偏离spec pattern，需标注偏离或修正
3. **MED-3**: 确定性测试表述 — "完全一致"与spec bitwise_reproducible=false 矛盾

### 建议项 (1 LOW)

1. **LOW-1**: Inf传播测试无spec依据，需标注来源

### 阻断判定

无HIGH级问题，3个MED级问题均不阻断CP2（TEST.md的核心覆盖和精度判据正确），但建议在进入测试工程开发前修复MED项以确保spec与TEST完全对齐。