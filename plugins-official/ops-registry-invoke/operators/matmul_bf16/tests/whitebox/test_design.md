# matmul_bf16 白盒测试设计

## 1. 输入概览
| 输入类别 | 是否提供 | 说明 |
|----------|----------|------|
| torch 接口 | 否 | registry-invoke 算子，使用 aclnn 接口 |
| tiling 代码 | 是 | op_host/arch35/matmul_bf16_tiling.cpp |
| kernel 代码 | 是 | op_kernel/arch35/ 全套 Blaze/tensor_api 模板 |
| 资料描述 | 是 | docs/spec.yaml + 源码注释 |

## 2. 事实摘要
| 项目 | 结论 | 来源类别 | 类型 |
|------|------|----------|------|
| dtype | BF16-only (x1/x2/y 全 bfloat16) | spec.yaml + _def.cpp | 约束 |
| transpose_a | 必须 false（registry-invoke 不支持） | tiling.cpp:151, op_api:104 | 约束 |
| transpose_b | 必须 true（registry-invoke DNExt 单路径） | tiling.cpp:188, aclnn:120 | 约束 |
| M/N/K 最低值 | >= 16（BLOCK_CUBE 对齐） | spec.yaml, tiling.cpp:124 | 约束 |
| batch | 2D=1, 3D+≥2，不支持广播 | infershape.cpp:66-82, spec.yaml | 约束 |
| rank 范围 | [2, 8] | _def.cpp, spec.yaml | 约束 |
| 累加精度 | fp32 累加（bf16 输入） | kernel L0CType=float, spec.yaml:accumulator_dtype | 特性 |
| tiling 引擎 | MatmulTilingSwat (NO_FULL_LOAD_MODE) | tiling.cpp:195, kernel entry:62 | 路径 |
| aicNum | 28 (PCIE) / 32 (Server)，运行时获取 | npu-arch skill, tiling.cpp:73 | 平台 |

## 3. 代码路径全景

```
matmul_bf16 (ascend950 DAV_3510)
├── [P3] AIC guard: ASCEND_IS_AIV → return
│   └── (AIV core 退出，不执行)
├── !ASCEND_IS_AIV (AIC core 执行)
│   ├── batch loop (problemShape.b)
│   │   ├── [P1] batch==1 → 单次迭代 (2D GEMM)
│   │   │   ├── BlockScheduler serpentine
│   │   │   │   ├── [P4] aligned tiles (M%baseM==0, N%baseN==0)
│   │   │   │   └── [P5] tail tiles (M%baseM!=0 or N%baseN!=0)
│   │   │   │       ├── mBaseTailSplitCnt > 1 (merge tail)
│   │   │   │       └── nBaseTailSplitCnt > 1 (merge tail)
│   │   │   └── BlockMmad (NO_FULL_LOAD_MODE)
│   │   │       ├── K-slicing loop
│   │   │       │   ├── [P6] kL1Iter=1, kL0Iter=1 (single pass)
│   │   │       │   └── [P7] kL1Iter>1 (multi L1 pass)
│   │   │       │       └── kL0Iter>1 (multi L0 pass within each L1 slice)
│   │   │       ├── L0C buffering
│   │   │       │   ├── [P8] dbL0c=2 (double buffer)
│   │   │       │   └── [P9] dbL0c=1 (single buffer)
│   │   │       └── Fixpipe: L0C(fp32)→GM(bf16)
│   │   └── [P2] batch≥2 → 多次迭代 (3D BMM)
│   │       ├── ResetGmAddr stride offset
│   │       └── (per-batch: BlockScheduler reinit + BlockMmad)
```

共 9 条路径，分为 2 个 group (gemm_2d, bmm_3d)。

## 4. 关键派生变量
| 变量 | 公式 | 依赖项 | 是否参与分支 | 来源 |
|------|------|--------|--------------|------|
| baseM | tiling 动态计算，起始=256，最小=Align(M,16) | M, aicNum | 是 (tile 大小) | tiling.h:85,102 |
| baseN | tiling 动态计算，起始=256，最小=Align(N,16) | N, aicNum | 是 (tile 大小) | tiling.h:85,103 |
| baseK | min(Align(K,16), L0A预算) | K, l0aSize, baseM/baseN | 是 (L0 切块) | tiling.h:117 |
| usedCoreNum | min(CeilDiv(M,baseM)*CeilDiv(N,baseN), aicNum) | M, N, baseM, baseN, aicNum | 是 (分核) | tiling.h:164 |
| kL1 | baseK * stepKa | baseK, stepKa, L1容量 | 是 (L1 切片) | tiling.h:659 |
| kL1Iter | CeilDiv(K, kL1) | K, kL1 | 是 (L1 循环次数) | block_mmad.h:177 |
| kL0Iter | CeilDiv(curKL1, baseK) | curKL1, baseK | 是 (L0 循环次数) | block_mmad.h:220 |
| dbL0c | baseM*baseN*4*2 <= l0cSize ? 2 : 1 | baseM, baseN, l0cSize | 是 (L0C ping-pong) | tiling.h:159-160 |
| strideA | M * K * sizeof(bfloat16_t) | M, K | 否 (地址偏移) | kernel entry:105 |
| strideB | K * N * sizeof(bfloat16_t) | K, N | 否 (地址偏移) | kernel entry:106 |

## 5. 测试关注点（groups）

### 5.1 gemm_2d
**路由条件**：batch=1, transB=true, M≥16, N≥16, K≥16
**约束**：M≥16, N≥16, K≥16

| 维度 | 值或边界 | 轴角色 | 来源 |
|------|---------|--------|------|
| M | thresholds: 16, 256(multiples 2/4), 448; min=16, max=8192 | core_split | tiling.h:85,102 |
| N | thresholds: 16, 256(multiples 2/4), 448; min=16, max=8192 | core_split | tiling.h:85,103 |
| K | thresholds: 16, 64, 128, 256, 512; min=16, max=8192 | ub_tile + instruction_align | tiling.h:86,117 |
| data_range | 9 values: normal,zero,extreme,negative,tiny_pos,all_ones,near_zero,with_inf,with_nan | attr | spec.yaml |

**预估组合数**：high 档位全笛卡尔积，M约 (15阈值展开+5随机) × N约 (15+5) × K约 (25+5) × data_range 9 ≈ 25×25×30×9 ≈ ~16,875

### 5.2 bmm_3d
**路由条件**：batch≥2, transB=true, M≥16, N≥16, K≥16
**约束**：M≥16, N≥16, K≥16, batch≥2

| 维度 | 值或边界 | 轴角色 | 来源 |
|------|---------|--------|------|
| M | thresholds: 16, 256; min=16, max=2048 | core_split | tiling.h:85 |
| N | thresholds: 16, 256; min=16, max=2048 | core_split | tiling.h:85 |
| K | thresholds: 16, 64, 256; min=16, max=2048 | ub_tile + instruction_align | tiling.h:86 |
| batch | thresholds: 2; min=2, max=32 | attr | tiling.cpp:118 |
| data_range | 7 values: normal,zero,extreme,negative,tiny_pos,all_ones,with_nan | attr | spec.yaml |

**预估组合数**：M约 (7+3) × N约 (7+3) × K约 (11+3) × batch约 (3+3) × data_range 7 ≈ 10×10×14×6×7 ≈ ~5,880

## 6. 执行模式分析

### 轴映射
| 执行层级 | 映射轴 | 控制变量 | 来源 |
|---------|--------|---------|------|
| 分核 | M, N 联合 | CeilDiv(M,baseM) × CeilDiv(N,baseN) tiles → aicNum cores | tiling.h:102-164 |
| L1 切分 | K | kL1Iter = CeilDiv(K, kL1) | block_mmad.h:177 |
| L0 切分 | K | kL0Iter = CeilDiv(curKL1, baseK) | block_mmad.h:220 |
| Cube 对齐 | M, N, K | BLOCK_CUBE=16 (MMAD 阵列) | block_mmad.h:92 |

### 三层覆盖策略
| 层级 | 模式 | 触发条件 | 对应维度取值 |
|------|------|---------|-------------|
| 分核 | 未开满核 | totalTiles < aicNum | M=16,N=16 → 1 tile |
| 分核 | 开满核无尾核 | totalTiles == aicNum | M,N 取值使 tiles=28 |
| 分核 | 开满核有尾核 | totalTiles > aicNum 且不整除 | M=17,N=256 |
| L1 | 单 K pass | K <= kL1 | K=16,64 |
| L1 | 多 K pass + 尾块 | K > kL1 | K=256,1024,4096 |
| Cube | 对齐 | M,N,K % 16 == 0 | M=16,256,512 |
| Cube | 非对齐 | M,N,K % 16 != 0 | M=17,33 (threshold展开 k*16-1) |

## 7. 未确认项

| # | 问题 | 原因 | 建议处理 |
|---|------|------|---------|
| 1 | aicNum 实际值取决于 SKU（28 PCIE vs 32 Server） | 运行时获取，无法静态确定 | 使用 28 作为参考值，32 由 multiples 覆盖 |
| 2 | A_FULL_LOAD_MODE tiling 引擎存在但未被 registry-invoke 使用 | kernel entry 固定 NO_FULL_LOAD_MODE | 不纳入测试范围，标注为代码存在但未激活 |
| 3 | IdentityEpilogue 存在但未被当前 kernel 使用 | kernel 使用 BlockMmad fixpipe 直接写回 | 不纳入路径覆盖 |

## 8. 设计估算
| 项目 | 值 | 说明 |
|------|----|------|
| 总 group 数 | 2 | gemm_2d + bmm_3d |
| gemm_2d 预估组合 | ~16,875 | high 档位全笛卡尔积 |
| bmm_3d 预估组合 | ~5,880 | high 档位全笛卡尔积 |
| low_configs | 14 (gemm) + 6 (bmm) | 常见网络 shape |
| 总预估 | ~22,755 | high 档位 |

## 9. 验证结论

交叉验证结果：**PASS**（11 项检查全部通过）

| 检查项 | 状态 | 说明 |
|--------|------|------|
| thresholds_traceable | ✅ pass | 所有阈值可追溯到源码常量和行号 |
| groups_coverage | ✅ pass | 2 个 group 覆盖主要执行路径 |
| dimension_values_complete | ✅ pass | 枚举值完整，覆盖 spec boundary_conditions |
| constraints_correct | ✅ pass | 约束与源码一致，无非法组合 |
| numeric_ranges_match | ✅ pass | min/max 与源码约束匹配 |
| platform_consistency | ✅ pass | 平台参数来自 DAV_3510 源码 |
| execution_mode_coverage | ✅ pass | 轴映射表和覆盖策略完整 |
| path_dimension_coverage | ✅ pass | 所有路径 input_variables 都有对应维度 |
| constraint_source_match | ✅ pass | 约束语义与源码 source_expr 一致 |
| completeness_check | ✅ pass | 所有 completeness 项已覆盖或标注 na |
| attribute_coverage | ✅ pass | 所有属性已 mapped 或有理由 excluded |

无 fail/warn 项，无需修正。