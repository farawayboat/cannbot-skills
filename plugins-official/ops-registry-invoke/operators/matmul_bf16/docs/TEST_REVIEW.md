# matmul_bf16 测试设计评审报告（重审 v1.1）

**评审日期**: 2026-06-05
**评审依据**: spec.yaml L0 数学契约 + REQUIREMENTS.md + TEST.md v1.1 + 测试用例文件
**评审场景**: scene: test-design-review (CP2 前置，修复后重审)
**前次评审**: TEST_REVIEW.md v1.0 — 状态=❌失败 (1 HIGH + 1 MED)

---

**状态**: ✅通过

**条款总数**: 7 | 通过: 7 | 发现问题(HIGH): 0 | 需关注(MED): 0

---

**spec.yaml 测试映射核对**:

| spec 字段 | TEST.md 承接位置 | 状态 |
|-----------|-----------------|------|
| `dtype_policy.supported_combinations` | §3.1 dtype 覆盖 | ✓ |
| `outputs[].shape_rule` / `broadcast` | §3.2 shape 覆盖 | ✓ |
| `boundary_conditions[]` | §4.1 边界场景覆盖 | ✓ |
| `extreme_inputs[]` | §4.2 极端输入覆盖 | ✓ (v1.1 已补充 L1_EXT_001~005) |
| `numerical_tolerance.per_dtype` | §6 精度验收标准 | ✓ |
| `math_semantics.reference_oracle` | §5 oracle 选择 | ✓ |
| `determinism` | §7 确定性测试 | ✓ |

---

**用例覆盖核对**:

| spec 项 | 期望覆盖 | 实际用例数 | 覆盖状态 |
|---------|---------|-----------|---------|
| dtype 组合: bf16_bf16→bf16 | L0 + L1 | L0: 16, L1: 511 (含 extreme/shape), L2: 3(dtype异常) | ✓ |
| boundary: K维不匹配→报错 | L2 | L2-004: 1 | ✓ |
| boundary: K==0空内积→报错 | L2 | L2-008: 1 | ✓ |
| boundary: rank=2标准GEMM | L0 | L0_001~016 (2D用例): ≥14 | ✓ |
| boundary: rank=3 batch matmul | L0 | L0_002: 1, L1: 多个3D用例 | ✓ |
| boundary: batch维不匹配→报错 | L2 | L2-009: 1 | ✓ |
| boundary: M或N<16→报错 | L2 | L2-005/M, L2-006/N, L2-007/K: 3 | ✓ |
| extreme: 含NaN | L1 | L1_EXT_001: 1 (attributes: inject_pattern=nan_one_element→x1) | ✓ |
| extreme: 全零(zero_propagation) | L1 | L1_EXT_002: 1 (input_data_ranges=(0,0)/(0,0)) | ✓ |
| extreme: 大K维+bf16(fp32 accumulator验证) | L1 | L1_EXT_003: 1 (shape=(1,4096)×(4096,1), data=(0.001,0.001)/(0.001,0.001)) | ✓ |
| 补充极端: Inf输入 | L1 | L1_EXT_004: 1 (attributes: inject_pattern=inf_one_element→x1) | ✓ |
| 补充极端: 负值输入 | L1 | L0/L1 中含 (-2,-1) 范围 | ✓ |
| 补充极端: 混合极小/极大值 | L1 | L1_EXT_005: 1 (attributes: fill_pattern=x1:bf16_min_normal,x2:bf16_max_normal) | ✓ |
| shape: 非对齐维度(≥16但非16倍数) | L1 | L1_SHAPE_001: (17,33)×(33,65) | ✓ |
| shape: 大shape | L1 | L1_SHAPE_002: (1024,1024)×(1024,64) | ✓ |
| shape: 小M大N | L1 | L1_SHAPE_003: (16,128)×(128,512) | ✓ |
| shape: 大M小N | L1 | L1_SHAPE_004: (512,128)×(128,16) | ✓ |
| shape: 中等均衡 | L1 | L1_SHAPE_005: (64,128)×(128,256) | ✓ |
| shape: 大K中等M/N | L1 | L1_SHAPE_006: (128,2048)×(2048,64) | ✓ |

---

**问题清单**:

| 条款 ID | 严重度 | 证据(TEST.md 位置) | spec.yaml 依据 | 修复建议 |
|---------|--------|--------------------|---------------|----------|
| (无) | — | — | — | — |

---

## 逐条款详细评审

### TEST-SPEC-1: spec.yaml 测试映射章节 ✓通过

TEST.md §2 包含完整的「spec.yaml 测试映射」章节，7 项 spec-owned 字段均明确标注了 TEST.md 中的承接位置（§3.1/§3.2/§4.1/§4.2/§5/§6/§7）。映射表格式规范，字段与 TEST.md 实际内容对应一致。

与 v1.0 评审对比：无变化，维持通过。

### TEST-SPEC-2: dtype 覆盖 ✓通过

spec.yaml `dtype_policy.supported_combinations` 仅支持 1 种组合 `{x1: bfloat16, x2: bfloat16, y: bfloat16}`。

- L0 用例: 全部 16 条使用 bf16 组合 ✓
- L1 用例: 全部 511 条（含新增 extreme 和 shape）使用 bf16 组合 ✓
- L2 异常用例: L2-001(float16 x1)、L2-002(float32 x2)、L2-003(float16 y) 覆盖不支持 dtype ✓

唯一支持的 dtype 组合在 L0+L1 中已覆盖，不支持的 dtype 在 L2 中覆盖。与 v1.0 评审对比：无变化，维持通过。

### TEST-SPEC-3: 边界/极端覆盖 ✓通过（原 HIGH 问题已修复）

**boundary_conditions (§4.1)**：6 项逐一列出并在 L2 CSV 中有对应用例：
1. K维不匹配→报错: L2-004 ✓
2. K==0空内积→报错: L2-008 ✓
3. rank=2标准GEMM: L0 用例 ✓
4. rank=3 batch matmul: L0_002 + L1 3D 用例 ✓
5. batch维不匹配→报错: L2-009 ✓
6. M或N<16→报错: L2-005/006/007 ✓

**extreme_inputs (§4.2)**：原 v1.0 评审中此条款为 ❌失败（HIGH），因 CSV 缺少 extreme 用例。v1.1 修复后逐一核实：

| extreme 项 | L1 CSV 用例 | 机制验证 | 状态 |
|------------|------------|---------|------|
| 含 NaN (spec `inject_nan_one_element`) | L1_EXT_001: x1=[32,32] 含1个NaN | `attributes={"inject_pattern":"nan_one_element","inject_target":"x1"}` 明确标注 ✓ | ✓ |
| 全零 (spec `all_zero` → zero_propagation) | L1_EXT_002: x1/x2=[32,32] 全零 | `input_data_ranges=((0,0),(0,0))` — TEST.md §4.2 说明 low==high 为定点值 ✓ | ✓ |
| 大K维+bf16 (spec `(1,4096)×(4096,1) all_same(0.001)`) | L1_EXT_003: x1=(1,4096), x2=(4096,1) | shape 与 spec 一致 ✓, `input_data_ranges=((0.001,0.001),(0.001,0.001))` ✓ | ✓ |
| Inf 输入 (补充极端) | L1_EXT_004: x1=[32,32] 含1个Inf | `attributes={"inject_pattern":"inf_one_element","inject_target":"x1"}` ✓ | ✓ |
| 混合极小/极大值 (补充极端) | L1_EXT_005: x1=bf16_min, x2=bf16_max | `attributes={"fill_pattern":"x1:bf16_min_normal,x2:bf16_max_normal"}` ✓ | ✓ |

**修复验证结论**：原 HIGH TEST-SPEC-3 的 5 项 extreme 用例缺失问题已全部修复。CSV 中 5 条 extreme 用例（L1_EXT_001~005）均存在，shape/注入机制与 TEST.md §4.2 描述一致，与 spec.yaml `extreme_inputs[]` 对应。

### TEST-SPEC-4: 精度判据 ✓通过

TEST.md §6 精度验收标准：
- bfloat16: rtol=2.0e-2, atol=2.0e-2, metric=max_relative
- 明确标注来源为 spec.yaml `numerical_tolerance.per_dtype`
- 补充说明社区标准 MERE < 0.00781，spec 容差 rtol=0.02 为 fp32 accumulator 预留余量
- 精度比对公式与 spec metric=max_relative 一致

值与 spec.yaml 完全一致：`bfloat16: {rtol: 2.0e-2, atol: 2.0e-2, metric: max_relative}` ✓

与 v1.0 评审对比：无变化，维持通过。

### TEST-SPEC-5: oracle 一致性 ✓通过

spec.yaml `math_semantics.reference_oracle`:
- framework: torch
- api: torch.matmul
- kwargs: {}
- available_for_dtype: [bfloat16]
- absent: false

TEST.md §5 oracle 选择完全一致，golden 实现策略为 `torch.matmul(input_bf16, other_bf16)` CPU 计算 ✓

与 v1.0 评审对比：无变化，维持通过。

### TEST-COV-1: 用例分级 ✓通过（原 MED 问题已修复）

**分级合理性**：
- L0: 2D/3D 正常 shape + 核心 dtype（bf16）→ 门槛用例 16 条 ✓
- L1: 参数组合覆盖 + extreme 输入 + shape 多样性 → 511 条（500常规 + 5 extreme + 6 shape） ✓
- L2: 异常场景 → 12 条，每个异常 1 条 ✓

**shape 多样性修复验证**（原 MED TEST-COV-1）：
v1.0 评审指出 L1 CSV shape 仅 2 种模板（(128,64)×(64,256) 和 (16,32,32)×(16,32,32))，多样性不足。v1.1 修复后新增 6 条 shape 专用用例（L1_SHAPE_001~006）：

| 用例 ID | shape | 覆盖场景 | 状态 |
|---------|-------|---------|------|
| L1_SHAPE_001 | (17,33)×(33,65)→(17,65) | 非对齐维度（≥16但非16倍数），验证尾块处理 | ✓ |
| L1_SHAPE_002 | (1024,1024)×(1024,64) | 大 shape，验证多核调度 | ✓ |
| L1_SHAPE_003 | (16,128)×(128,512) | M=16门槛 + N=512 | ✓ |
| L1_SHAPE_004 | (512,128)×(128,16) | N=16门槛 + M=512 | ✓ |
| L1_SHAPE_005 | (64,128)×(128,256) | M/N/K 均非极端均衡 | ✓ |
| L1_SHAPE_006 | (128,2048)×(2048,64) | K=2048 验证 fp32 累加 | ✓ |

所有 TEST.md §3.2 和 §8.4.2 描述的 shape 场景在 CSV 中均有对应用例，shape 多样性问题已修复。

**极端输入分级**：L1_EXT_001~005 均为 L1 级别，与 spec `machine_check` 要求一致 ✓

### TEST-REQ-1: 需求承接 ✓通过

REQUIREMENTS.md 关键需求项在 TEST.md 中均有对应：

| REQUIREMENTS 项 | TEST.md 对应 | 状态 |
|----------------|-------------|------|
| §4.4 BF16 精度要求 (MERE < 0.00781) | §6 精度验收标准 (rtol=0.02, atol=0.02, max_relative) | ✓ |
| §5.3 M/N/K ≥ 16 约束 | §4.1 L2 用例 L2-005/006/007/008 | ✓ |
| §5.3 不支持广播 | §3.2 广播说明 + L2-009 | ✓ |
| §5.3 不支持非连续/null | L2-010/011 null pointer | ✓ |
| §7 性能要求 (Cube MAC > 80%) | §9.3 验收标准（性能验收待 Step 6） | ✓ |
| §8.3 确定性计算 | §7 确定性测试 | ✓ |
| §4.4 L0C fp32 累加精度保证 | §4.2 L1_EXT_003 大K用例验证 fp32 accumulator | ✓ |

与 v1.0 评审对比：新增需求承接项 — L1_EXT_003 大K用例覆盖 REQUIREMENTS §4.4/§8.1 的 fp32 accumulator 精度保证需求 ✓

---

## 修复项验证总结

| 原评审问题 | 条款 ID | 严重度 | 修复内容 | 修复验证 |
|------------|---------|--------|---------|---------|
| L1 CSV 缺少 extreme 用例 (NaN/全零/大K/Inf/混合极值) | TEST-SPEC-3 | HIGH → ✅已修复 | 新增 L1_EXT_001~005，5条 extreme 用例在 CSV 中存在且机制标注正确 | ✓ 全部5项覆盖 |
| L1 CSV shape 多样性不足 (仅有2种模板) | TEST-COV-1 | MED → ✅已修复 | 新增 L1_SHAPE_001~006，6条 shape 专用用例覆盖非对齐/大shape/多M/N/K组合 | ✓ 6种shape全覆盖 |
| TEST.md 用例数与 CSV 不一致 (500 vs 实际) | — | — → ✅已修复 | TEST.md v1.1 §8.2 更新为 511 (500常规+5extreme+6shape)，CSV 实际 511 行数据 | ✓ 数量一致 |

---

## 评审结论

**整体状态**: ✅通过

**前次评审阻断项**：TEST-SPEC-3 (HIGH) — 已修复，spec.yaml `extreme_inputs[]` 的 3 项极端输入（NaN、全零、大K+bf16）及 2 项补充极端（Inf、混合极值）在 L1 CSV 中均有可执行用例。

**前次评审需关注项**：TEST-COV-1 (MED) — 已修复，L1 CSV 新增 6 条 shape 多样性用例，覆盖非对齐维度、大 shape 和多种 M/N/K 组合。

**CP2 前置门禁判定**：✅通过 — 所有 7 条评审条款均通过，无阻断项，无需关注项。测试设计文档与 spec.yaml L0 数学契约完全对齐，测试用例覆盖完整。

---

## 日志摘要

```
[TEST-DESIGN-REVIEW] matmul_bf16 v1.1 重审
  场景: scene: test-design-review (CP2 前置)
  前次状态: ❌失败 (HIGH TEST-SPEC-3 + MED TEST-COV-1)
  重审状态: ✅通过
  
  修复验证:
    TEST-SPEC-3 (HIGH→✅): L1_EXT_001~005 5条 extreme 用例在 CSV 中存在
      - NaN: L1_EXT_001 attributes={inject_pattern:nan_one_element}
      - 全零: L1_EXT_002 input_data_ranges=((0,0),(0,0))
      - 大K: L1_EXT_003 shape=(1,4096)×(4096,1)
      - Inf: L1_EXT_004 attributes={inject_pattern:inf_one_element}
      - 混合极值: L1_EXT_005 attributes={fill_pattern:x1:bf16_min_normal,x2:bf16_max_normal}
    
    TEST-COV-1 (MED→✅): L1_SHAPE_001~006 6条 shape 用例在 CSV 中存在
      - 非对齐: (17,33)×(33,65)
      - 大shape: (1024,1024)×(1024,64)
      - 小M大N: (16,128)×(128,512)
      - 大M小N: (512,128)×(128,16)
      - 均衡: (64,128)×(128,256)
      - 大K: (128,2048)×(2048,64)
    
    TEST.md v1.1 用例数 511 = CSV 实际数据行 511 ✓
  
  条款结果: 7/7 通过, 0 HIGH, 0 MED
  CP2 门禁: ✅通过 — 可继续流程
```