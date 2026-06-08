# matmul_bf16 测试设计文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人 |
|-----|---------|---------|-------|
| v1.0 | 初始版本，基于 spec.yaml L0 契约完成测试设计 | 2026-06-05 | CANNBot |
| v1.1 | 根据 TEST_REVIEW.md 评审意见(HIGH TEST-SPEC-3 + MED TEST-COV-1)补充 L1 extreme 输入用例(NaN/全零/大K/Inf/混合极值)和 shape 多样性用例(非对齐/大shape/多M/N/K组合)；L1 用例总数 500→511 | 2026-06-05 | CANNBot |

---

## 1. 概述

### 1.1 算子信息

| 项目 | 说明 |
|------|------|
| 算子名称 | matmul_bf16 |
| 数学公式 | C = A × B（BF16 矩阵乘法，无 bias） |
| 算子类别 | Contraction（矩阵乘法） |
| 实现路径 | Blaze/tensor_api Cube 路径（纯 AIC） |
| 目标芯片 | Ascend950PR/Ascend950DT（DAV_3510） |
| ACLNN 接口 | aclnnMatmulBf16 |

### 1.2 核心约束

| 约束项 | 值 | 来源 |
|--------|------|------|
| 输入输出 dtype | bfloat16（唯一） | spec.yaml `dtype_policy.supported_combinations` |
| 累加类型 | float32（L0C） | spec.yaml `dtype_policy.accumulator_dtype` |
| M, N, K 最低维度 | ≥ 16 | spec.yaml `shape_constraints.global_constraints` |
| 广播规则 | 不支持广播 | spec.yaml `broadcast.rules` |
| 确定性 | 默认确定性 | spec.yaml `determinism` |

---

## 2. spec.yaml 测试映射

> **规则**：测试设计中的 dtype 矩阵、shape 约束、边界场景、极端输入、精度标准、oracle 来源均以 `spec.yaml` 为唯一真值源。

| spec 字段 | 测试设计用途 | TEST.md 承接位置 |
|-----------|-------------|-----------------|
| `dtype_policy.supported_combinations` | dtype 矩阵与组合用例 | §3.1 dtype 覆盖 |
| `outputs[].shape_rule` / `broadcast` | 正常 shape、动态 shape、广播用例 | §3.2 shape 覆盖 |
| `boundary_conditions[]` | 边界用例（K 不匹配、K=0、rank=2/3、batch 不匹配、M/N<16） | §4.1 边界场景覆盖 |
| `extreme_inputs[]` | 极端输入（NaN、全零、大K+bf16） | §4.2 极端输入覆盖 |
| `math_semantics.reference_oracle` | golden / oracle 对拍来源 | §5 oracle 选择 |
| `numerical_tolerance.per_dtype` | 精度断言（rtol/atol 阈值） | §6 精度验收标准 |
| `determinism` | 确定性 / 重复执行用例 | §7 确定性测试 |

---

## 3. 测试因子覆盖

### 3.1 dtype 覆盖

spec.yaml `dtype_policy.supported_combinations` 仅支持一种组合：

| 组合 | x1 dtype | x2 dtype | y dtype | 覆盖级别 |
|------|---------|---------|---------|---------|
| ① | bfloat16 | bfloat16 | bfloat16 | L0 + L1 |

**说明**：BF16-only 算子，L0 核心用例必须覆盖此组合。L2 异常用例覆盖不支持的 dtype（float16/float32/int32 等）。

### 3.2 shape 覆盖

基于 spec.yaml `outputs[].shape_rule` 和 `broadcast` 规则：

| shape 类别 | 示例 | 覆盖级别 |
|------------|------|---------|
| 2D GEMM: (M, K) × (K, N) → (M, N) | [16,16]×[16,16], [64,128]×[128,64] | L0 |
| 3D BMM: (B,M,K)×(B,K,N)→(B,M,N) | [8,32,64]×[8,64,32] | L0 |
| 大 K 维（验证 fp32 accumulator） | [1,4096]×[4096,1] | L1 |
| 非对齐维度（≥16 但非 16 倍数） | [17,33]×[33,65] | L1 |
| 大 shape | [1024,1024]×[1024,64] | L1 |

**广播规则说明**：spec.yaml `broadcast.rules` 明确 policy=no_broadcast，不支持跨 batch 广播。3D 输入必须 batch 维相等。

---

## 4. 边界与极端输入覆盖

### 4.1 边界场景覆盖（boundary_conditions）

逐项覆盖 spec.yaml `boundary_conditions[]`：

| spec boundary 条目 | 测试用例 | 覆盖级别 | 期望结果 |
|--------------------|---------|---------|---------|
| "K 维不匹配 → 报错" | x1=[32,64], x2=[128,32] → K mismatch (64≠128) | L2 | ACLNN_ERR_PARAM_INVALID (161002) |
| "K == 0 空内积 → 报错" | x1=[32,0], x2=[0,32] → K=0 | L2 | ACLNN_ERR_PARAM_INVALID (161002) |
| "rank=2 标准 GEMM" | x1=[32,64], x2=[64,32] → 正常 2D | L0 | matches_oracle |
| "rank=3 batch matmul" | x1=[8,32,64], x2=[8,64,32] → 正常 3D | L0 | matches_oracle |
| "batch 维不匹配 → 报错" | x1=[4,32,64], x2=[8,64,32] → B mismatch | L2 | ACLNN_ERR_PARAM_INVALID (161002) |
| "M 或 N < 16 → 报错" | x1=[8,64], x2=[64,8] → M=8, N=8 | L2 | ACLNN_ERR_PARAM_INVALID (161002) |

### 4.2 极端输入覆盖（extreme_inputs）

逐项覆盖 spec.yaml `extreme_inputs[]`：

| spec extreme 条目 | 测试用例 | CSV 用例 ID | 覆盖级别 | 期望结果 |
|--------------------|---------|------------|---------|---------|
| "含 NaN" | x1=[32,32] 含 1 个 NaN 元素，x2=[32,32] 正常范围 | L1_EXT_001 | L1 | produces_nan（整张量） |
| "全零（验证 zero_propagation invariant）" | x1=[32,32] 全零, x2=[32,32] 全零 | L1_EXT_002 | L1 | matches_invariant: zero_propagation → 输出全零 |
| "大 K 维 + bf16（验证 fp32 accumulator 是否生效）" | x1=[1,4096], x2=[4096,1], 均为 all_same(0.001) | L1_EXT_003 | L1 | matches_oracle（精度达标） |

**补充极端场景**（spec 未显式列出但逻辑推导必要）：

| 场景 | 测试用例 | CSV 用例 ID | 覆盖级别 | 期望结果 |
|------|---------|------------|---------|---------|
| Inf 输入 | x1=[32,32] 含 1 个 Inf 元素，x2=[32,32] 正常范围 | L1_EXT_004 | L1 | 输出含 inf 或 overflow |
| 负值输入 | x1/x2 含负值 | L1_001~500 (含 (-2,-1) 范围) | L1 | matches_oracle |
| 混合极小/极大值 | x1=[32,32] 填充 bf16 min_normal, x2=[32,32] 填充 bf16 max_normal | L1_EXT_005 | L1 | matches_oracle（fp32 accumulator 保证精度） |

**极端用例注入机制说明**：
- NaN 注入（L1_EXT_001）：通过 CSV `attributes` 字段标注 `{"inject_pattern":"nan_one_element","inject_target":"x1"}`，在正常范围 `(-1,1)` 生成后随机替换 1 个元素为 NaN
- Inf 注入（L1_EXT_004）：通过 CSV `attributes` 字段标注 `{"inject_pattern":"inf_one_element","inject_target":"x1"}`，在正常范围 `(-1,1)` 生成后随机替换 1 个元素为 Inf
- 全零（L1_EXT_002）：`input_data_ranges` 使用 `(0,0)` 定点值（low==high 表示常数）
- all_same(0.001)（L1_EXT_003）：`input_data_ranges` 使用 `(0.001,0.001)` 定点值
- 混合极值（L1_EXT_005）：通过 CSV `attributes` 字段标注 `{"fill_pattern":"x1:bf16_min_normal,x2:bf16_max_normal"}`，覆盖 `input_data_ranges`

---

## 5. Oracle 选择

基于 spec.yaml `math_semantics.reference_oracle`：

| 项目 | 值 |
|------|------|
| framework | torch |
| api | torch.matmul |
| kwargs | {} |
| available_for_dtype | [bfloat16] |
| absent | false |

**Golden 实现策略**：
- 使用 PyTorch `torch.matmul(input_bf16, other_bf16)` 作为 CPU golden
- 输入在 CPU 侧以 bfloat16 dtype 生成，调用 `torch.matmul` 计算
- 结果与 NPU 输出逐元素比对

**精度验证方法**：max_relative metric（与 spec.yaml 一致）

---

## 6. 精度验收标准

> **真值来源**：spec.yaml `numerical_tolerance.per_dtype`

| dtype | rtol | atol | metric | 来源 |
|-------|------|------|--------|------|
| bfloat16 | 2.0e-2 (0.02) | 2.0e-2 (0.02) | max_relative | spec.yaml `numerical_tolerance.per_dtype` |

**补充说明**：
- 社区标准 BF16 threshold = 2^-7 ≈ 0.00781（MERE < 0.00781, MARE < 0.0781）
- spec.yaml 容差 rtol=0.02 > 社区 threshold 0.00781，为 fp32 accumulator 累加误差预留余量
- 实际验证时先使用 spec.yaml 容差（rtol=0.02, atol=0.02, max_relative），若通过则同时检查社区标准 MERE/MARE

**精度比对公式**：
```
max_relative_diff = max(|npu_output - golden| / (|golden| + 1e-7))
pass_condition: max_relative_diff < rtol  OR  |npu_output - golden| < atol
```

---

## 7. 确定性测试

基于 spec.yaml `determinism`：

| 项目 | 值 |
|------|------|
| required | true |
| accumulation_order | sequential |
| partition_constraint | 单核内 K 维顺序累加，多核 Serpentine 调度 |
| bitwise_reproducible | false |

**测试策略**：
- 同一组输入连续执行 2 次，验证输出数值一致（非 bitwise 一致）
- 使用 `torch.matmul` golden 比对精度，不要求 bitwise reproducible

---

## 8. 用例分级与覆盖

### 8.1 分级定义

| 级别 | 定义 | 覆盖目标 | 用例数 |
|------|------|---------|-------|
| L0 | 门槛用例 | 核心功能直通（2D/3D 正常 shape + 核心 dtype） | ≤200 |
| L1 | 功能/精度用例 | 参数组合覆盖 + extreme 输入 + shape 多样性 | 500~700 |
| L2 | 异常用例 | dtype 不匹配、shape 违规、null pointer 等 | ≤20 |

### 8.2 用例统计

| 级别 | 文件 | 用例数 | 覆盖率 |
|------|------|-------|-------|
| L0 | `aclnnMatmulBf16_l0_test_cases.csv` | 16 | 100%（47/47 因子值） |
| L1 | `aclnnMatmulBf16_l1_test_cases.csv` | 511 | 两两组合覆盖 + extreme + shape 多样性 |
| L2 | `matmul_bf16_L2_test_cases.csv` | 12 | 每个异常场景 1 条 |

### 8.3 L0 用例核心覆盖

| 用例 ID | shape | dtype | value_range | 说明 |
|---------|-------|-------|-------------|------|
| L0_001 | (16,16)×(16,16)→(16,16) | bf16 | (-1,1)/(0.01,1) | 2D 最小 shape |
| L0_002 | (2,16,16)×(2,16,16)→(2,16,16) | bf16 | (0.01,1)/(0,0.001) | 3D 最小 shape |
| ... | 多种 shape × value_range 组合 | bf16 | 各 value_range | 因子覆盖 |

### 8.4 L1 特殊用例（spec extreme + shape 多样性）

#### 8.4.1 extreme 输入用例（spec.yaml `extreme_inputs[]` 逐项覆盖）

| 用例 ID | 极端类型 | shape | 注入机制 | spec 对应项 |
|---------|---------|-------|---------|------------|
| L1_EXT_001 | NaN 注入 | (32,32)×(32,32)→(32,32) | attributes: inject_nan_one_element→x1 | spec extreme "含 NaN" |
| L1_EXT_002 | 全零 | (32,32)×(32,32)→(32,32) | input_data_ranges: (0,0)/(0,0) 定点 | spec extreme "全零 → zero_propagation" |
| L1_EXT_003 | 大 K accumulator | (1,4096)×(4096,1)→(1,1) | input_data_ranges: (0.001,0.001)/(0.001,0.001) 定点 | spec extreme "大 K + bf16" |
| L1_EXT_004 | Inf 注入 | (32,32)×(32,32)→(32,32) | attributes: inject_inf_one_element→x1 | 补充极端 |
| L1_EXT_005 | 混合极小/极大值 | (32,32)×(32,32)→(32,32) | attributes: fill_pattern→x1:bf16_min_normal, x2:bf16_max_normal | 补充极端 |

#### 8.4.2 shape 多样性用例

| 用例 ID | shape 类别 | shape | value_range | 说明 |
|---------|-----------|-------|-------------|------|
| L1_SHAPE_001 | 非对齐维度 | (17,33)×(33,65)→(17,65) | (-1,1)/(−1,1) | ≥16 但非 16 倍数，验证尾块处理 |
| L1_SHAPE_002 | 大 shape | (1024,1024)×(1024,64)→(1024,64) | (-0.01,0.01)/(−0.01,0.01) | 大 M/N，验证多核调度 |
| L1_SHAPE_003 | 小 M 大 N | (16,128)×(128,512)→(16,512) | (0.01,1)/(−1,1) | M=16 门槛，N=512 大维度 |
| L1_SHAPE_004 | 大 M 小 N | (512,128)×(128,16)→(512,16) | (-1,1)/(−1,1) | N=16 门槛，M=512 大维度 |
| L1_SHAPE_005 | 中等均衡 | (64,128)×(128,256)→(64,256) | (-0.5,0.5)/(−1,1) | M/N/K 均非极端 |
| L1_SHAPE_006 | 大 K 中等 M/N | (128,2048)×(2048,64)→(128,64) | (-0.01,0.01)/(−0.01,0.01) | K=2048 验证 fp32 累加 |

### 8.5 L2 异常用例

| 用例 ID | 异常类型 | 期望错误 |
|---------|---------|---------|
| L2-001 | x1 dtype=float16 | ACLNN_ERR_PARAM_INVALID (161002) |
| L2-002 | x2 dtype=float32 | ACLNN_ERR_PARAM_INVALID (161002) |
| L2-003 | y dtype=float16 | ACLNN_ERR_PARAM_INVALID (161002) |
| L2-004 | K 维不匹配 (64≠128) | ACLNN_ERR_PARAM_INVALID (161002) |
| L2-005 | M=8 (< 16) | ACLNN_ERR_PARAM_INVALID (161002) |
| L2-006 | N=8 (< 16) | ACLNN_ERR_PARAM_INVALID (161002) |
| L2-007 | K=8 (< 16) | ACLNN_ERR_PARAM_INVALID (161002) |
| L2-008 | K=0 (空内积) | ACLNN_ERR_PARAM_INVALID (161002) |
| L2-009 | 3D batch 不匹配 | ACLNN_ERR_PARAM_INVALID (161002) |
| L2-010 | x1 null pointer | ACLNN_ERR_PARAM_NULLPTR (161001) |
| L2-011 | x2 null pointer | ACLNN_ERR_PARAM_NULLPTR (161001) |
| L2-012 | 2D vs 3D 维度不匹配 | ACLNN_ERR_PARAM_INVALID (161002) |

---

## 9. 测试执行计划

### 9.1 执行环境

| 项目 | 值 |
|------|------|
| NPU 设备 | Ascend950PR/Ascend950DT (DAV_3510) |
| CANN 版本 | 9.0.0 |
| 测试方式 | C++ 原生测试（Mock/Real 双模式） |

### 9.2 执行顺序

1. **Mock 模式编译验证** → CPU golden 自测通过
2. **Real 模式 L0 用例执行** → 核心功能直通
3. **Real 模式 L1 用例执行** → 功能/精度/性能
4. **L2 异常用例执行** → 错误码验证

### 9.3 验收标准

| 类别 | 标准 | 依据 |
|------|------|------|
| L0 功能 | 所有 L0 用例精度通过 | spec.yaml `numerical_tolerance` |
| L1 精度 | bfloat16: rtol=0.02, atol=0.02, metric=max_relative | spec.yaml `numerical_tolerance.per_dtype` |
| L1 extreme | NaN/全零/Inf 用例按 spec `extreme_inputs.machine_check` 验证（L1_EXT_001~005）；大K用例验证 fp32 accumulator（L1_EXT_003）；混合极值验证 oracle 对拍（L1_EXT_005） | spec.yaml `extreme_inputs[]` |
| L2 异常 | 每个异常场景返回期望错误码 | spec.yaml `boundary_conditions[].machine_check` |
| 确定性 | 同输入 2 次执行输出数值一致 | spec.yaml `determinism` |

---

## 10. blackbox_case_targets

blackbox_case_targets：
- L0: 16
- L1: 511
- L2: 12

---

## 11. 测试设计产物清单

| 文件 | 路径 | 说明 |
|------|------|------|
| TEST.md | `operators/matmul_bf16/docs/TEST.md` | 测试设计文档 |
| 参数定义 | `operators/matmul_bf16/tests/st/design/03_参数定义.yaml` | ACLNN 参数规范 |
| 测试因子 | `operators/matmul_bf16/tests/st/design/04_测试因子.yaml` | 因子提取结果 |
| 约束定义 | `operators/matmul_bf16/tests/st/design/05_约束定义.yaml` | 参数约束关系 |
| 求解配置 | `operators/matmul_bf16/tests/st/design/06_求解配置.yaml` | 因子推导配置 |
| 因子值 | `operators/matmul_bf16/tests/st/design/07_因子值.csv` | 满足约束的因子组合 |
| L0 用例 | `operators/matmul_bf16/tests/st/testcases/aclnnMatmulBf16_l0_test_cases.csv` | 门槛用例 (16条) |
| L0 覆盖报告 | `operators/matmul_bf16/tests/st/testcases/aclnnMatmulBf16_l0_coverage_report.yaml` | 100% 因子覆盖 |
| L1 用例 | `operators/matmul_bf16/tests/st/testcases/aclnnMatmulBf16_l1_test_cases.csv` | 功能/精度用例 (511条: 500常规+5 extreme+6 shape多样性) |
| L2 用例 | `operators/matmul_bf16/tests/st/testcases/matmul_bf16_L2_test_cases.csv` | 异常用例 (12条) |