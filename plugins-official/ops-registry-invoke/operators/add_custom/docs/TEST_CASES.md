# AddCustom 算子测试用例表

## 用例列表

### L0 核心门槛用例（P0 — 每次提交必过）

| 用例ID | 描述 | input1 shape | input1 dtype | input2 shape | input2 dtype | 预期 output shape | 预期 output dtype | 备注 |
|--------|------|-------------|-------------|-------------|-------------|------------------|------------------|------|
| add_custom_L0_001 | fp16 标量加法 | [] | float16 | [] | float16 | [] | float16 | rank=0, 无广播 |
| add_custom_L0_002 | fp16 1D 基础加法 | [8] | float16 | [8] | float16 | [8] | float16 | 1D, 无广播 |
| add_custom_L0_003 | fp16 1D 中等加法 | [256] | float16 | [256] | float16 | [256] | float16 | 1D, 无广播 |
| add_custom_L0_004 | fp16 1D 较大加法 | [1024] | float16 | [1024] | float16 | [1024] | float16 | 1D, 无广播 |
| add_custom_L0_005 | fp16 2D 基础加法 | [64, 64] | float16 | [64, 64] | float16 | [64, 64] | float16 | 2D, 无广播 |
| add_custom_L0_006 | bf16 标量加法 | [] | bfloat16 | [] | bfloat16 | [] | bfloat16 | rank=0, 无广播 |
| add_custom_L0_007 | bf16 1D 基础加法 | [8] | bfloat16 | [8] | bfloat16 | [8] | bfloat16 | 1D, 无广播 |
| add_custom_L0_008 | bf16 1D 中等加法 | [256] | bfloat16 | [256] | bfloat16 | [256] | bfloat16 | 1D, 无广播 |
| add_custom_L0_009 | bf16 1D 较大加法 | [1024] | bfloat16 | [1024] | bfloat16 | [1024] | bfloat16 | 1D, 无广播 |
| add_custom_L0_010 | bf16 2D 基础加法 | [64, 64] | bfloat16 | [64, 64] | bfloat16 | [64, 64] | bfloat16 | 2D, 无广播 |
| add_custom_L0_011 | fp32 标量加法 | [] | float32 | [] | float32 | [] | float32 | rank=0, 无广播 |
| add_custom_L0_012 | fp32 1D 基础加法 | [8] | float32 | [8] | float32 | [8] | float32 | 1D, 无广播 |
| add_custom_L0_013 | fp32 1D 中等加法 | [256] | float32 | [256] | float32 | [256] | float32 | 1D, 无广播 |
| add_custom_L0_014 | fp32 1D 较大加法 | [1024] | float32 | [1024] | float32 | [1024] | float32 | 1D, 无广播 |
| add_custom_L0_015 | fp32 2D 基础加法 | [64, 64] | float32 | [64, 64] | float32 | [64, 64] | float32 | 2D, 无广播 |

### L1 功能/边界用例（P1 — 每日构建）

#### 广播场景

| 用例ID | 描述 | input1 shape | input1 dtype | input2 shape | input2 dtype | 预期 output shape | 预期 output dtype | 备注 |
|--------|------|-------------|-------------|-------------|-------------|------------------|------------------|------|
| add_custom_L1_001 | fp16 标量广播 | [] | float16 | [2, 3] | float16 | [2, 3] | float16 | scalar → tensor |
| add_custom_L1_002 | fp16 1维广播 | [1, 256] | float16 | [256, 256] | float16 | [256, 256] | float16 | [1,N] + [M,N] |
| add_custom_L1_003 | fp16 多维广播 | [3, 1, 4] | float16 | [1, 5, 4] | float16 | [3, 5, 4] | float16 | 多维广播 |
| add_custom_L1_004 | fp16 高维广播 | [1, 1, 1, 4] | float16 | [2, 3, 1, 1] | float16 | [2, 3, 1, 4] | float16 | 不同axis广播 |
| add_custom_L1_005 | bf16 标量广播 | [] | bfloat16 | [2, 3] | bfloat16 | [2, 3] | bfloat16 | scalar → tensor |
| add_custom_L1_006 | bf16 1维广播 | [1, 256] | bfloat16 | [256, 256] | bfloat16 | [256, 256] | bfloat16 | [1,N] + [M,N] |
| add_custom_L1_007 | bf16 多维广播 | [3, 1, 4] | bfloat16 | [1, 5, 4] | bfloat16 | [3, 5, 4] | bfloat16 | 多维广播 |
| add_custom_L1_008 | bf16 高维广播 | [1, 1, 1, 4] | bfloat16 | [2, 3, 1, 1] | bfloat16 | [2, 3, 1, 4] | bfloat16 | 不同axis广播 |
| add_custom_L1_009 | fp32 标量广播 | [] | float32 | [2, 3] | float32 | [2, 3] | float32 | scalar → tensor |
| add_custom_L1_010 | fp32 1维广播 | [1, 256] | float32 | [256, 256] | float32 | [256, 256] | float32 | [1,N] + [M,N] |
| add_custom_L1_011 | fp32 多维广播 | [3, 1, 4] | float32 | [1, 5, 4] | float32 | [3, 5, 4] | float32 | 多维广播 |
| add_custom_L1_012 | fp32 高维广播 | [1, 1, 1, 4] | float32 | [2, 3, 1, 1] | float32 | [2, 3, 1, 4] | float32 | 不同axis广播 |

#### 边界 Shape

| 用例ID | 描述 | input1 shape | input1 dtype | input2 shape | input2 dtype | 预期 output shape | 预期 output dtype | 备注 |
|--------|------|-------------|-------------|-------------|-------------|------------------|------------------|------|
| add_custom_L1_013 | fp16 空tensor 1D | [0] | float16 | [0] | float16 | [0] | float16 | shape含0 |
| add_custom_L1_014 | fp16 空tensor 2D | [0, 3] | float16 | [0, 3] | float16 | [0, 3] | float16 | shape含0维 |
| add_custom_L1_015 | bf16 空tensor | [0] | bfloat16 | [0] | bfloat16 | [0] | bfloat16 | shape含0 |
| add_custom_L1_016 | fp32 空tensor | [0, 3] | float32 | [0, 3] | float32 | [0, 3] | float32 | shape含0维 |
| add_custom_L1_017 | fp16 8维极限 | [1,1,1,1,1,1,1,8] | float16 | [1,1,1,1,1,1,1,8] | float16 | [1,1,1,1,1,1,1,8] | float16 | 8维无广播 |
| add_custom_L1_018 | fp16 4D常规 | [2, 4, 8, 16] | float16 | [2, 4, 8, 16] | float16 | [2, 4, 8, 16] | float16 | 4D无广播 |
| add_custom_L1_019 | bf16 4D常规 | [4, 8, 16, 32] | bfloat16 | [4, 8, 16, 32] | bfloat16 | [4, 8, 16, 32] | bfloat16 | 4D无广播 |
| add_custom_L1_020 | fp32 4D常规 | [2, 4, 8, 16] | float32 | [2, 4, 8, 16] | float32 | [2, 4, 8, 16] | float32 | 4D无广播 |

#### spec boundary_conditions 映射

| 用例ID | 描述 | input1 shape | input1 dtype | input2 shape | input2 dtype | 预期 output shape | 预期 output dtype | 备注 |
|--------|------|-------------|-------------|-------------|-------------|------------------|------------------|------|
| add_custom_L1_021 | BC: 无广播 [2,3] | [2, 3] | float16 | [2, 3] | float16 | [2, 3] | float16 | spec BC case 1 |
| add_custom_L1_022 | BC: 标量+tensor | [] | float16 | [2, 3] | float16 | [2, 3] | float16 | spec BC case 2 |
| add_custom_L1_023 | BC: [1,N]+[M,N] | [1, 4] | float16 | [3, 4] | float16 | [3, 4] | float16 | spec BC case 3 |
| add_custom_L1_024 | BC: 空Tensor | [0, 3] | float16 | [0, 3] | float16 | [0, 3] | float16 | spec BC case 4 |
| add_custom_L1_025 | BC: rank=0标量 | [] | float16 | [] | float16 | [] | float16 | spec BC case 5 |
| add_custom_L1_026 | BC: 广播不合法 | [2, 3] | float16 | [2, 4] | float16 | - | - | 预期报错 (shape_mismatch) |

#### 极端输入 (spec extreme_inputs)

| 用例ID | 描述 | input1 shape | input1 dtype | input2 shape | input2 dtype | 预期 output shape | 预期 output dtype | 备注 |
|--------|------|-------------|-------------|-------------|-------------|------------------|------------------|------|
| add_custom_L1_027 | fp16 NaN传播 | [8] | float16 | [8] | float16 | [8] | float16 | input1注入NaN |
| add_custom_L1_028 | fp16 +inf+-inf→NaN | [1] | float16 | [1] | float16 | [1] | float16 | inf + -inf |
| add_custom_L1_029 | fp16 上溢边界 | [1] | float16 | [1] | float16 | [1] | float16 | 60000+60000 |
| add_custom_L1_030 | bf16 NaN传播 | [8] | bfloat16 | [8] | bfloat16 | [8] | bfloat16 | input1注入NaN |
| add_custom_L1_031 | fp32 NaN传播 | [8] | float32 | [8] | float32 | [8] | float32 | input1注入NaN |

#### 确定性 & 不变量

| 用例ID | 描述 | input1 shape | input1 dtype | input2 shape | input2 dtype | 预期 output shape | 预期 output dtype | 备注 |
|--------|------|-------------|-------------|-------------|-------------|------------------|------------------|------|
| add_custom_L1_032 | fp16 确定性验证 | [256] | float16 | [256] | float16 | [256] | float16 | 执行2次比对 |
| add_custom_L1_033 | fp16 交换律验证 | [2, 3] | float16 | [2, 3] | float16 | [2, 3] | float16 | swap(a,b)==swap(b,a) |
| add_custom_L1_034 | fp16 零元恒等 | [2, 3] | float16 | [2, 3] | float16 | [2, 3] | float16 | add(a,0)==a |

### L2 异常/鲁棒性用例（P2 — 版本发布）

| 用例ID | 描述 | input1 shape | input1 dtype | input2 shape | input2 dtype | 预期行为 | 备注 |
|--------|------|-------------|-------------|-------------|-------------|---------|------|
| add_custom_L2_001 | 空input1+正常input2(非法) | [0] | float16 | [3] | float16 | 报错或空输出 | 空tensor广播 |
| add_custom_L2_002 | 超大shape(超8维) | [2,2,2,2,2,2,2,2,2] | float16 | [2,2,2,2,2,2,2,2,2] | float16 | 报错 | rank > 8 |
| add_custom_L2_003 | 不兼容shape | [2, 3] | float16 | [2, 5] | float16 | 报错(shape_mismatch) | 广播不兼容 |
| add_custom_L2_004 | 全Inf输入 | [4] | float16 | [4] | float16 | [4] float16 | 极端值稳定性 |
| add_custom_L2_005 | 全-Inf输入 | [4] | float16 | [4] | float16 | [4] float16 | 极端值稳定性 |
| add_custom_L2_006 | fp32 极大值加法 | [2] | float32 | [2] | float32 | [2] float32 | 3.4e38 级别 |
| add_custom_L2_007 | fp32 极小值加法(denorm) | [2] | float32 | [2] | float32 | [2] float32 | 1.17e-38 级别 |
| add_custom_L2_008 | fp16 最小正值加法 | [1] | float16 | [1] | float16 | [1] float16 | 6.1e-5 级别 |
| add_custom_L2_009 | bf16 负零场景 | [1] | bfloat16 | [1] | bfloat16 | [1] bfloat16 | -0.0 + -0.0 |
| add_custom_L2_010 | 正负零相加 | [1] | float16 | [1] | float16 | [1] float16 | +0.0 + -0.0 |

---

## 用例汇总

| 级别 | 用例数 | 场景覆盖 |
|------|-------|---------|
| L0 | 15 | 3种dtype × 5种基础shape（标量/1D小/1D中/1D大/2D） |
| L1 | 34 | 广播(12) + 边界shape(8) + boundary_conditions(6) + extreme_inputs(5) + 确定性/不变量(3) |
| L2 | 10 | 异常shape(2) + 非法广播(1) + 极端值(7) |
| **总计** | **59** | 覆盖 spec.yaml 全部 boundary_conditions / extreme_inputs / supported_combinations |

## 精度验收汇总

| dtype | rtol | atol | 参考实现 |
|-------|------|------|---------|
| float16 | 1e-3 | 1e-3 | torch.add |
| bfloat16 | 1e-2 | 1e-2 | torch.add |
| float32 | 1e-4 | 1e-4 | torch.add |
