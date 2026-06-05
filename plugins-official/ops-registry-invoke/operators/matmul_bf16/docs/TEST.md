# matmul_bf16 系统测试设计文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人 |
|-----|---------|---------|-------|
| v1.0 | 初始版本：基于 spec.yaml 测试设计 | 2026-06-05 | Tester |

## 1. 算子概述

| 属性 | 值 |
|------|------|
| 算子名称 | matmul_bf16 |
| 数学公式 | C[m,n] = Σ_k A[m,k] · B[n,k]，即 C = A @ B^T |
| 算子类别 | Cube/MatMul (Contraction) |
| 范式 | AIC（纯 Cube 计算） |
| 实现路径 | Blaze（tensor_api），纯 AIC 模板 |
| 架构限定 | DAV_3510 (Ascend950PR / Ascend950DT) |

**关键约束**：
- 仅支持 transA=false, transB=true（其他组合报错）
- 仅支持 bfloat16 输入输出
- L0C 累加精度为 fp32，Fixpipe cast 到 bf16 输出
- A shape=[M,K], B shape=[N,K], C shape=[M,N]
- A.shape[1] == B.shape[1]（K维必须相等）

## 2. spec.yaml 测试映射

> **真值源**：所有测试参数取值必须以 `spec.yaml` 为准，`REQUIREMENTS.md` 仅用于理解需求背景。

| spec 字段 | TEST.md 承接位置 | 测试设计用途 |
|-----------|-----------------|-------------|
| `dtype_policy.supported_combinations` | §3 dtype 矩阵 | dtype 组合用例：仅 bf16×bf16→bf16 |
| `outputs[].shape_rule` / `broadcast` | §4 shape 用例 | 正常 shape、动态 shape 用例：C.shape = [M,N] |
| `boundary_conditions[]` | §6 L2 异常用例 | 边界报错用例：K不匹配、transA=true、transB=false、非bf16 dtype |
| `extreme_inputs[]` | §5 L1 极端输入用例 | NaN、全零、大K累加精度验证 |
| `math_semantics.reference_oracle` | §7 golden 参考 | golden = torch.matmul(A.float(), B.T.float())，bf16 cast |
| `numerical_tolerance.per_dtype` | §8 精度验收标准 | rtol=7.81e-03, atol=7.81e-03, metric=max_relative |
| `determinism` | §5.4 确定性测试 | 相同输入产生相同输出（Cube MAC 天然确定性） |

## 3. dtype 矩阵

### 3.1 支持的 dtype 组合（源自 spec.yaml `dtype_policy.supported_combinations`）

| # | A dtype | B dtype | C dtype | 组合来源 |
|---|---------|---------|---------|---------|
| 1 | bfloat16 | bfloat16 | bfloat16 | spec.yaml `dtype_policy.supported_combinations[0]` |

**说明**：本算子仅支持一种 dtype 组合（bf16×bf16→bf16），所有 L0/L1 用例均使用此组合。L2 用例测试非 bf16 dtype 的报错场景。

### 3.2 不支持的 dtype 组合（L2 异常用例）

| # | A dtype | B dtype | 预期错误 | spec 来源 |
|---|---------|---------|---------|----------|
| 1 | float16 | float16 | dtype_not_supported | spec.yaml `boundary_conditions[非bf16dtype]` |
| 2 | float32 | float32 | dtype_not_supported | spec.yaml `boundary_conditions[非bf16dtype]` |

## 4. shape 用例设计

### 4.1 正常 shape（L0 + L1）

**shape 推导规则**（源自 spec.yaml `outputs[].shape_rule`）：
- C.shape = (A.shape[0], B.shape[0]) = (M, N)
- K 维约束：A.shape[1] == B.shape[1]

| # | A shape | B shape | C shape | 用例级别 | 用例编号 | 测试目标 |
|---|---------|---------|---------|---------|---------|---------|
| 1 | [16,16] | [16,16] | [16,16] | L0 | L0_001 | 小尺寸16对齐，核心功能直通 |
| 2 | [64,64] | [64,64] | [64,64] | L0 | L0_002 | 中等尺寸16对齐 |
| 3 | [32,128] | [64,128] | [32,64] | L0 | L0_003 | M≠N，非对称矩阵 |
| 4 | [3,4] | [5,4] | [3,5] | L0+L1 | L0_004/L1_009 | 非对齐小矩阵（spec boundary标准矩阵乘法） |
| 5 | [128,256] | [256,256] | [128,256] | L0 | L0_005 | 较大尺寸16对齐 |
| 6 | [1,1] | [1,1] | [1,1] | L1 | L1_001 | 最小矩阵 |
| 7 | [1,16] | [16,16] | [1,16] | L1 | L1_002 | 向量×矩阵 |
| 8 | [16,1] | [1,1] | [16,1] | L1 | L1_003 | 矩阵×向量 |
| 9 | [1,4096] | [1,4096] | [1,1] | L1 | L1_004 | 大K向量乘（精度验证） |
| 10 | [256,512] | [512,512] | [256,512] | L1 | L1_005 | 中等尺寸 |
| 11 | [512,1024] | [1024,1024] | [512,1024] | L1 | L1_006 | 大尺寸 |
| 12 | [8,13] | [5,13] | [8,5] | L1 | L1_007 | 非对齐尺寸 |
| 13 | [7,9] | [11,9] | [7,11] | L1 | L1_008 | 非对齐尺寸 |
| 14 | [16,4096] | [16,4096] | [16,16] | L1 | L1_013 | 大K累加精度 |
| 15 | [48,80] | [96,80] | [48,96] | L1 | L1_019 | 非对齐中等尺寸 |
| 16 | [16,256] | [32,256] | [16,32] | L1 | L1_020 | 长K中等尺寸 |
| 17 | [1024,1024] | [1024,1024] | [1024,1024] | L1 | L1_021 | 大尺寸性能基准 |
| 18 | [2048,2048] | [2048,2048] | [2048,2048] | L1 | L1_022 | 大尺寸性能基准 |

### 4.2 异常 shape（L2）

| # | A shape | B shape | 预期错误 | spec 来源 |
|---|---------|---------|---------|----------|
| 1 | [3,4] | [5,6] | shape_mismatch (K维不匹配) | spec.yaml `boundary_conditions[K维不匹配]` |
| 2 | [3,0] | [5,0] | shape_mismatch (K维=0) | spec.yaml `boundary_conditions[K维=0]` |

## 5. L1 极端输入与特殊值用例

### 5.1 NaN 传播（源自 spec.yaml `extreme_inputs[含NaN]`）

| # | 用例编号 | A pattern | B pattern | 预期行为 | spec 来源 |
|---|---------|-----------|-----------|---------|----------|
| 1 | L1_011 | inject_nan_one_element | 正常值 [-1,1] | C 含 NaN | spec.yaml `extreme_inputs[含NaN]` pattern: inject_nan_one_element |
| 2 | L1_012 | 正常值 [-1,1] | inject_nan_one_element | C 含 NaN | spec.yaml `extreme_inputs[含NaN]` pattern: inject_nan_one_element (target: B) |

### 5.2 全零传播（源自 spec.yaml `extreme_inputs[全零]` + invariant `zero_propagation`）

| # | 用例编号 | A pattern | B pattern | 预期行为 | spec 来源 |
|---|---------|-----------|-----------|---------|----------|
| 1 | L1_010 | all_zero | all_zero | C 全零（matches_invariant: zero_propagation） | spec.yaml `extreme_inputs[全零]` |
| 2 | L1_024 | all_zero [128×128] | all_zero [128×128] | C 全零 | 扩展验证 |

### 5.3 fp32 累加精度验证（源自 spec.yaml `extreme_inputs[K维很大]`）

| # | 用例编号 | A shape | B shape | A pattern | 测试目标 | spec 来源 |
|---|---------|---------|---------|-----------|---------|----------|
| 1 | L1_013 | [16,4096] | [16,4096] | all_same(0.001) | 验证 fp32 L0C 累加是否生效 | spec.yaml `extreme_inputs[K维很大]` |
| 2 | L1_014 | [1,4096] | [1,4096] | all_same(0.001) | 大K向量乘累加精度 | spec.yaml `extreme_inputs[K维很大]` |

### 5.4 确定性测试（源自 spec.yaml `determinism`）

- **测试方法**：对同一组输入执行两次算子调用，验证输出完全一致（逐元素比对）
- **适用用例**：L1_010（全零）、L1_025（常规值）
- **spec依据**：`determinism.required=true`, `determinism.bitwise_reproducible=false`（bf16累加后cast不保证bitwise一致，但数值应一致）

### 5.5 Inf 传播

| # | 用例编号 | A pattern | B pattern | 预期行为 |
|---|---------|-----------|-----------|---------|
| 1 | L1_015 | inject_inf_one_element | 正常值 [-1,1] | C 含 Inf 或溢出 |
| 2 | L1_016 | 正常值 [-1,1] | inject_inf_one_element | C 含 Inf 或溢出 |

## 6. L2 异常用例（源自 spec.yaml `boundary_conditions`）

| # | 用例编号 | 场景 | 参数设置 | 预期错误码 | spec 来源 |
|---|---------|------|---------|-----------|----------|
| 1 | L2_001 | K维不匹配 | A=[3,4], B=[5,6] | shape_mismatch | spec.yaml `boundary_conditions[0]` |
| 2 | L2_002 | K维=0（空内积） | A=[3,0], B=[5,0] | shape_mismatch | spec.yaml `boundary_conditions[1]` |
| 3 | L2_003 | transA=true（不支持） | transA=true | attribute_value_out_of_range (ACLNN_ERR_PARAM_INVALID 161002) | spec.yaml `boundary_conditions[2]` |
| 4 | L2_004 | transB=false（不支持） | transB=false | attribute_value_out_of_range (ACLNN_ERR_PARAM_INVALID 161002) | spec.yaml `boundary_conditions[3]` |
| 5 | L2_005 | 非bf16 dtype（float16） | A/B dtype=float16 | dtype_not_supported | spec.yaml `boundary_conditions[5]` |
| 6 | L2_006 | 非bf16 dtype（float32） | A/B dtype=float32 | dtype_not_supported | spec.yaml `boundary_conditions[5]` |

**错误码映射**（源自 spec.yaml `error_codes`）：
- `shape_mismatch`：K维不匹配或K维=0
- `dtype_not_supported`：非bfloat16输入
- `attribute_value_out_of_range`：transA=true 或 transB=false

## 7. Golden 参考实现

### 7.1 Oracle 定义（源自 spec.yaml `math_semantics.reference_oracle`）

| 属性 | 值 |
|------|------|
| framework | torch |
| api | torch.matmul |
| kwargs | {} |
| available_for_dtype | bfloat16 |
| absent | false |

### 7.2 Golden 计算方法

```python
import torch

def matmul_bf16_golden(A_bf16, B_bf16):
    """
    Golden 参考：C = A @ B^T
    匹配 fp32 L0C 累加语义：先 cast 到 fp32，计算 matmul，再 cast 回 bf16
    
    spec.yaml math_semantics.formula:
      b_transposed = np.swapaxes(b, -1, -2)
      c = np.matmul(a, b_transposed)
    """
    # 匹配 NPU L0C fp32 累加语义
    A_fp32 = A_bf16.float()          # bf16 → fp32
    B_fp32 = B_bf16.float()          # bf16 → fp32
    B_T_fp32 = B_fp32.transpose(-2, -1)  # B^T: [N,K] → [K,N]
    C_fp32 = torch.matmul(A_fp32, B_T_fp32)  # fp32 累加
    C_bf16 = C_fp32.bfloat16()       # fp32 → bf16 (匹配 Fixpipe cast)
    return C_bf16
```

### 7.3 精度比对方法

- **metric**: max_relative (源自 spec.yaml `numerical_tolerance.per_dtype.bfloat16.metric`)
- **MERE (Max Element-wise Relative Error)**: `< 7.81e-03 (2^-7)`
- **MARE (Max Average Relative Error)**: `< 0.0781 (10 × 2^-7)`
- **公式**:
  - MERE = max(|C_npu - C_golden| / (|C_golden| + threshold))
  - threshold = 2^-7 ≈ 0.00781

## 8. 精度验收标准

### 8.1 精度阈值（源自 spec.yaml `numerical_tolerance.per_dtype`）

| 输出 dtype | rtol | atol | metric | 来源 |
|-----------|------|------|--------|------|
| bfloat16 | 7.81e-03 | 7.81e-03 | max_relative | spec.yaml `numerical_tolerance.per_dtype.bfloat16` |

### 8.2 精度说明

- **rtol = atol = 2^-7 ≈ 0.00781**：bf16 仅 7 bit mantissa，社区标准 Threshold = 2^-7
- **L0C fp32 累加**：累加精度足够，误差主要来自最终 bf16 cast
- **大 K 累加误差**：K 越大累加误差可能累积，fp32 L0C 累加可有效缓解（spec.yaml `numerical_stability.techniques[fp32_accumulator]`）

### 8.3 精度断言规则

```
对于 bf16 输出:
  assert MERE < 0.00781  (rtol = 2^-7)
  assert MARE < 0.0781   (10×threshold)
  
特殊值处理:
  - C_golden == 0 时: atol 断言 |C_npu| < 0.00781
  - C_golden 含 NaN/Inf 时: 逐元素比对 NaN/Inf 传播
```

## 9. 性能验收标准（参考）

| 指标 | 目标 | 来源 |
|------|------|------|
| CubeCore 利用率 | > 80% | REQUIREMENTS §7 |
| 内存带宽利用率 | > 70% | REQUIREMENTS §7 |
| 性能基线 | 对标 Cube MAC 峰值算力 | REQUIREMENTS §7 |

## 10. 用例汇总

| 级别 | 用例数 | 测试目标 | 文件 |
|------|-------|---------|------|
| L0 | 5 | 门槛用例：核心功能直通 | `testcases/aclnnMatmulBf16_l0_test_cases.csv` |
| L1 | 25 | 功能/精度/性能：各种shape、值域、极端输入 | `testcases/aclnnMatmulBf16_l1_test_cases.csv` |
| L2 | 6 | 异常用例：spec.yaml boundary_conditions 全覆盖 | `testcases/aclnnMatmulBf16_l2_test_cases.csv` |

### L0 用例列表

| # | 用例编号 | A shape | B shape | C shape | transA | transB | A range | B range |
|---|---------|---------|---------|---------|--------|--------|---------|---------|
| 1 | L0_001 | [16,16] | [16,16] | [16,16] | false | true | [-1,1] | [-1,1] |
| 2 | L0_002 | [64,64] | [64,64] | [64,64] | false | true | [-1,1] | [-1,1] |
| 3 | L0_003 | [32,128] | [64,128] | [32,64] | false | true | [-1,1] | [-1,1] |
| 4 | L0_004 | [3,4] | [5,4] | [3,5] | false | true | [-1,1] | [-1,1] |
| 5 | L0_005 | [128,256] | [256,256] | [128,256] | false | true | [-0.01,0.01] | [-0.01,0.01] |

### L1 用例列表

| # | 用例编号 | A shape | B shape | C shape | transA | transB | 测试目标 | A range | B range |
|---|---------|---------|---------|---------|--------|--------|---------|---------|---------|
| 1 | L1_001 | [1,1] | [1,1] | [1,1] | false | true | 最小矩阵 | [-1,1] | [-1,1] |
| 2 | L1_002 | [1,16] | [16,16] | [1,16] | false | true | 向量×矩阵 | [-1,1] | [-1,1] |
| 3 | L1_003 | [16,1] | [1,1] | [16,1] | false | true | 矩阵×向量 | [-1,1] | [-1,1] |
| 4 | L1_004 | [1,4096] | [1,4096] | [1,1] | false | true | 大K向量乘 | [-0.001,0.001] | [-0.001,0.001] |
| 5 | L1_005 | [256,512] | [512,512] | [256,512] | false | true | 中等尺寸 | [-1,1] | [-1,1] |
| 6 | L1_006 | [512,1024] | [1024,1024] | [512,1024] | false | true | 大尺寸 | [-1,1] | [-1,1] |
| 7 | L1_007 | [8,13] | [5,13] | [8,5] | false | true | 非对齐 | [-1,1] | [-1,1] |
| 8 | L1_008 | [7,9] | [11,9] | [7,11] | false | true | 非对齐 | [-1,1] | [-1,1] |
| 9 | L1_009 | [3,4] | [5,4] | [3,5] | false | true | spec标准矩阵乘法 | [-0.01,0.01] | [-0.01,0.01] |
| 10 | L1_010 | [16,16] | [16,16] | [16,16] | false | true | 全零(zero_propagation) | [0,0] | [0,0] |
| 11 | L1_011 | [4,4] | [4,4] | [4,4] | false | true | A含NaN | nan | [-1,1] |
| 12 | L1_012 | [4,4] | [4,4] | [4,4] | false | true | B含NaN | [-1,1] | nan |
| 13 | L1_013 | [16,4096] | [16,4096] | [16,16] | false | true | 大K累加精度(fp32) | [0.001] | [-1,1] |
| 14 | L1_014 | [1,4096] | [1,4096] | [1,1] | false | true | 大K累加精度(fp32) | [0.001] | [-1,1] |
| 15 | L1_015 | [4,4] | [4,4] | [4,4] | false | true | A含Inf | inf | [-1,1] |
| 16 | L1_016 | [4,4] | [4,4] | [4,4] | false | true | B含Inf | [-1,1] | inf |
| 17 | L1_017 | [32,32] | [32,32] | [32,32] | false | true | 大值域 | [-100,100] | [-100,100] |
| 18 | L1_018 | [64,64] | [64,64] | [64,64] | false | true | 负值域 | [-10,-2] | [-10,-2] |
| 19 | L1_019 | [48,80] | [96,80] | [48,96] | false | true | 非对齐中等 | [-1,1] | [-1,1] |
| 20 | L1_020 | [16,256] | [32,256] | [16,32] | false | true | 非对称K | [-1,1] | [-1,1] |
| 21 | L1_021 | [1024,1024] | [1024,1024] | [1024,1024] | false | true | 性能基准大尺寸 | [-0.01,0.01] | [-0.01,0.01] |
| 22 | L1_022 | [2048,2048] | [2048,2048] | [2048,2048] | false | true | 性能基准最大尺寸 | [-0.001,0.001] | [-0.001,0.001] |
| 23 | L1_023 | [3,4] | [5,4] | [3,5] | false | true | 极大值域 | [-3.38e+38,3.38e+38] | [-3.38e+38,3.38e+38] |
| 24 | L1_024 | [128,128] | [128,128] | [128,128] | false | true | 全零大尺寸 | [0,0] | [0,0] |
| 25 | L1_025 | [256,256] | [256,256] | [256,256] | false | true | 确定性验证 | [-1,1] | [-1,1] |

### L2 用例列表

| # | 用例编号 | 场景 | 参数 | 预期错误类型 | spec来源 |
|---|---------|------|------|------------|----------|
| 1 | L2_001 | K维不匹配 | A=[3,4], B=[5,6] | shape_mismatch | boundary_conditions[0] |
| 2 | L2_002 | K维=0 | A=[3,0], B=[5,0] | shape_mismatch | boundary_conditions[1] |
| 3 | L2_003 | transA=true | transA=true | attribute_value_out_of_range | boundary_conditions[2] |
| 4 | L2_004 | transB=false | transB=false | attribute_value_out_of_range | boundary_conditions[3] |
| 5 | L2_005 | float16输入 | A/B dtype=float16 | dtype_not_supported | boundary_conditions[5] |
| 6 | L2_006 | float32输入 | A/B dtype=float32 | dtype_not_supported | boundary_conditions[5] |