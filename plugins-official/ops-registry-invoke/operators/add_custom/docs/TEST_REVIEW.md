# AddCustom 算子测试设计评审报告

**状态**: ✅通过

**条款总数**: 7 | 通过: 6 | 发现问题(HIGH): 0 | 需关注(MED): 1

---

## 1. spec.yaml 测试映射核对

| spec 字段 | TEST.md 承接位置 | 状态 |
|-----------|-----------------|------|
| `dtype_policy.supported_combinations` | §4.1 L0 dtype 覆盖 + §4.2 L1 广播用例 | ✓ |
| `outputs[].shape_rule` / `broadcast` | §2.3 Shape 选取策略 + §4.2 L1 广播用例 | ✓ |
| `boundary_conditions` (6条) | §4.3 L1: spec boundary_conditions 用例映射 | ✓ |
| `extreme_inputs` (3条) | §4.4 L1: spec extreme_inputs 用例映射 | ✓ |
| `numerical_tolerance.per_dtype` | §5.1 精度验收标准 → 容差定义表 | ✓ |
| `math_semantics.reference_oracle` | §1.4 测试方式(CPU Golden) + §5.2 Golden 参考 | ✓ |
| `determinism` | §4.5 确定性测试 | ✓ |
| `math_semantics.invariants` | §4.6 不变量测试(交换律 + 零元恒等) | ✓ |

**结论**: 所有 spec-owned 字段均已在 TEST.md 中明确承接，映射完整。✅

---

## 2. 逐条款评审

### 2.1 TEST-SPEC-1: spec 一致性 — ✅ 通过

TEST.md §3 包含完整的「spec.yaml 测试映射」章节，dtype/shape/boundary/extreme/tolerance/oracle/determinism/invariants 映射均完整。

**发现**: §3 表格中 boundary_conditions 标注为"(7条)"，但 spec.yaml 实际仅有 **6 条**边界条件（见下方 §3 详情）。用例表 TEST_CASES.md §4.3 正确列出了 6 条映射，证明实际用例覆盖完整，仅计数有误。详见 **问题清单 #1**。

### 2.2 TEST-SPEC-2: dtype 覆盖 — ✅ 通过

spec.yaml `dtype_policy.supported_combinations` 定义的 3 种组合均已在 L0 + L1 覆盖：

| spec 组合 | L0 用例 | L1 广播 | L1 边界/极端 | 覆盖状态 |
|-----------|---------|---------|-------------|---------|
| fp16→fp16 | 5 个 (L0_001~005) | 4 个 (L1_001~004) | 6 个 (L1_013~014, 017~018, 021~028) | ✓ |
| bf16→bf16 | 5 个 (L0_006~010) | 4 个 (L1_005~008) | 2 个 (L1_015, 019) + L1_030 | ✓ |
| fp32→fp32 | 5 个 (L0_011~015) | 4 个 (L1_009~012) | 2 个 (L1_016, 020) + L1_031 | ✓ |

总计: L0 15 条 + L1 34 条 = 全 dtype 组合覆盖。✓

### 2.3 TEST-SPEC-3: 边界/极端覆盖 — ✅ 通过

**boundary_conditions**（6条，逐条核查）：

| # | spec boundary case | 测试用例 | 覆盖状态 |
|---|-------------------|---------|---------|
| 1 | shape 完全相同 [2,3]+[2,3] | L1_021 | ✓ |
| 2 | 标量+tensor []+[2,3] | L1_022 | ✓ |
| 3 | [1,N]+[M,N] [1,4]+[3,4] | L1_023 | ✓ |
| 4 | 空Tensor [0,3]+[0,3] | L1_024 | ✓ |
| 5 | rank=0 []+[] | L1_025 | ✓ |
| 6 | 广播不合法→报错 [2,3]+[2,4] | L1_026 | ✓ |

**extreme_inputs**（3条，逐条核查）：

| # | spec extreme case | 测试用例 | 覆盖状态 |
|---|-------------------|---------|---------|
| 1 | NaN 传播 | L1_027(fp16) + L1_030(bf16) + L1_031(fp32) — 超额覆盖至3种dtype | ✓超额 |
| 2 | +inf + -inf → NaN | L1_028 (fp16) | ✓ |
| 3 | fp16 上溢边界 | L1_029 (fp16) | ✓ |

### 2.4 TEST-SPEC-4: 精度判据 — ✅ 通过

TEST.md §5.1 精度验收标准表格与 spec.yaml `numerical_tolerance.per_dtype` 完全一致：

| dtype | spec.yaml | TEST.md §5.1 | 匹配 |
|-------|-----------|-------------|------|
| float16 | rtol=1e-3, atol=1e-3 | rtol=1e-3, atol=1e-3 | ✓ |
| bfloat16 | rtol=1e-2, atol=1e-2 | rtol=1e-2, atol=1e-2 | ✓ |
| float32 | rtol=1e-4, atol=1e-4 | rtol=1e-4, atol=1e-4 | ✓ |

TEST_CASES.md 精度验收汇总表同样一致。未自行设定默认值。✓

### 2.5 TEST-SPEC-5: oracle 一致性 — ✅ 通过

- spec.yaml `math_semantics.reference_oracle`: framework=torch, api=torch.add, absent=false
- TEST.md §1.4: PyTorch 接入测试通过 `torch.add` 作为 golden 参考
- TEST.md §5.2: 明确标注框架 PyTorch (`torch.add`)，可用数据类型 fp16/bf16/fp32
- spec 中 absent=false，TEST.md 未错误声明 absent → 一致

### 2.6 TEST-COV-1: 用例分级 — ✅ 通过

| 级别 | 实际用例数 | 上限 | 分级合理性 |
|------|-----------|------|-----------|
| L0 | 15 | ≤30 | ✅ 核心路径：3种dtype × (标量+1D小/中/大+2D) — 关键路径命中 |
| L1 | 34 | ≤100 | ✅ 广播/边界/极端/确定性/不变量 — 功能全覆盖 |
| L2 | 10 | ≤20 | ✅ 异常shape/非法广播/极值鲁棒性 — 异常场景合理 |

分级评估：
- ✅ L0 覆盖 3 种 dtype 的核心 shape（标量/1D/2D），关键路径合理
- ✅ 边界场景、极端输入、广播场景正确分配至 L1
- ✅ 异常场景正确分配至 L2

### 2.7 TEST-REQ-1: 需求承接 — ✅ 通过

| REQUIREMENTS 需求 | 对应测试项 | 状态 |
|-------------------|-----------|------|
| dtype: fp16/bf16/fp32 | L0: 每dtype 5条 + L1: 广播/边界 | ✓ |
| shape: 0-8维 | L0 标量+1D/2D + L1 4D/8D | ✓ |
| broadcast: numpy规则 | L1_001~012 四种广播场景 | ✓ |
| 空tensor支持 | L1_013~016 (3种dtype) | ✓ |
| 精度 fp16(1e-3)/bf16(1e-2)/fp32(1e-4) | §5 精度验收标准 + 逐用例比对 | ✓ |
| 确定性计算 | L1_032 (bitwise_reproducible) | ✓ |
| 异常场景(shape不匹配报错) | L1_026 + L2_003 | ✓ |

---

## 3. 用例覆盖核对

| spec 项 | 期望覆盖 | 实际用例数 | 覆盖状态 |
|---------|---------|-----------|---------|
| dtype 组合: fp16_fp16→fp16 | L0 + L1 | L0:5, L1:14 | ✓ |
| dtype 组合: bf16_bf16→bf16 | L0 + L1 | L0:5, L1:7 | ✓ |
| dtype 组合: fp32_fp32→fp32 | L0 + L1 | L0:5, L1:7 | ✓ |
| boundary: shape 完全相同 [2,3] | L1 | L1_021 | ✓ |
| boundary: 标量+tensor []+[2,3] | L1 | L1_022 | ✓ |
| boundary: [1,N]+[M,N] [1,4]+[3,4] | L1 | L1_023 | ✓ |
| boundary: 空Tensor [0,3]+[0,3] | L1 | L1_024 | ✓ |
| boundary: rank=0 []+[] | L1 | L1_025 | ✓ |
| boundary: 广播不合法→报错 | L1 | L1_026 | ✓ |
| extreme: NaN 传播 | L1 | L1_027, L1_030, L1_031 (3dtype) | ✓超额 |
| extreme: +inf + -inf → NaN | L1 | L1_028 | ✓ |
| extreme: fp16 上溢 | L1 | L1_029 | ✓ |
| determinism: bitwise_reproducible | L1 | L1_032 | ✓ |
| invariant: commutativity | L1 | L1_033 | ✓ |
| invariant: identity_zero | L1 | L1_034 | ✓ |

---

## 4. 问题清单

| 条款 ID | 严重度 | 证据(TEST.md 位置) | spec.yaml 依据 | 修复建议 |
|---------|--------|--------------------|---------------|----------|
| TEST-SPEC-1 | MED | TEST.md §3 表格: "`boundary_conditions` (7条)" | spec.yaml L109-L127: 仅 6 条 boundary_conditions | 将 "(7条)" 修正为 "(6条)"，与 spec.yaml 实际条目数一致 |

---

## 5. 总结

- **spec 一致性**：所有 spec-owned 字段（dtype/shape/boundary/extreme/tolerance/oracle/determinism）均在 TEST.md 中有明确承接映射 ✅
- **dtype 覆盖**：3 种 dtype 组合（fp16/bf16/fp32）全部在 L0 + L1 覆盖 ✅
- **边界/极端覆盖**：spec.yaml 中 6 条 boundary_conditions + 3 条 extreme_inputs 逐条映射，每项至少一个用例 ✅
- **精度判据**：rtol/atol 阈值与 spec.yaml 逐项一致，未自行设定 ✅
- **oracle 一致性**：golden = torch.add，与 spec 一致 ✅
- **用例分级**：L0 核心路径完整，边界/极端正确分配至 L1 ✅
- **需求承接**：REQUIREMENTS 中所有规格、约束均有对应测试项 ✅

**发现 1 个文档小问题（MED）**：TEST.md §3 中将 boundary_conditions 条目数误标记为 "(7条)"，实际为 6 条（与 TEST_CASES.md §4.3 的 6 条映射一致）。不影响用例覆盖完整性，建议在下次修订时修复。
