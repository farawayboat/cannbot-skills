---
title: 融合算子实战
ID: wiki_static_ascendc_guide_practice_fusion_operator_practice
tags: [practice, fusion, matmul, leakyrelu, simt, gather, quantized, grouped-matmul]
sources: ["raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/03_matrix_vector_fusion/README.md lines 1-10", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/03_matrix_vector_fusion/matmul_leakyrelu/README.md lines 1-80", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/03_matrix_vector_fusion/simt_gather_and_simd_adds/README.md lines 1-90", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/03_fusion_compute_practices/README.md lines 1-8", "raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/03_fusion_compute_practices/grouped_matmul/README.md lines 1-70"]
created: 2026-06-03
updated: 2026-06-03
---

# 融合算子实战

本页面介绍 AscendC 融合算子实战，涵盖三种融合模式：Matmul+LeakyReLU（Cube+Vector协同）、SIMT Gather+SIMD Adds（离散+连续混合）、QuantGroupMatmul（分组量化+Gelu激活）。

## 融合算子1：MatmulLeakyReLU

MatmulLeakyReLU 是 Cube 计算与 Vector 激活的融合算子，公式：

```
C = A * B + Bias
C = C > 0 ? C : C * 0.001
```

A shape `[1024, 256]`，B shape `[256, 640]`，Bias shape `[640]`，C shape `[1024, 640]`。输入 float16，输出 float。

**Kernel 实现**：
1. 初始化 Tiling 数据（从设备全局内存读取 TCubeTiling 结构体）
2. 调用 MatmulCompute 计算 matmul 结果，写入 reluOutLocal
3. 调用 LeakyReLU 对 reluOutLocal 执行激活运算

**Tiling 实现**：创建 Tiling 对象 → 设置 A/B/C/Bias 参数类型和 M/N/K 形状 → 配置多核策略 → 调用 GetTiling 获取参数。

关键优势：矩阵乘与激活在硬件层面协同执行，减少中间结果的 GM 往返，降低内存访问开销。

## 融合算子2：SIMT Gather + SIMD Adds

SIMT 与 SIMD 混合编程的融合算子。从 100000 长度一维向量中 gather 8192 个指定索引数据，再加 1。

**SIMT Gather**：离散内存访问，使用 threadIdx/blockIdx 计算索引，直接从 Global Memory 获取数据存入 UB。
```
int idx = blockIdx.x * blockDim.x + threadIdx.x;
gather_output[threadIdx.x] = input[index[idx]];
```

**SIMD Adds**：连续内存访问，使用 Reg::LoadAlign/Adds/StoreAlign 寄存器级 API。
```
Reg::LoadAlign(src_reg0, input + i * one_repeat_size);
Reg::Adds(dst_reg0, src_reg0, ADDS_ADDEND, mask_reg);
Reg::StoreAlign(output + i * one_repeat_size, dst_reg0, mask_reg);
```

SIMT 单元和 SIMD 单元共享 UB，通过 UB 完成数据交换。数据切分：8核 × 1024线程 × 1元素 = 8192。

**CPU 调试**：`cmake -DRUN_MODE=cpu ..` 编译后可用 GDB 调试。性能调优：`msprof op ./demo` 上板调优，或 `msprof op simulator ./demo` 仿真调优。

## 融合算子3：QuantGroupMatmul

分组量化矩阵乘 + Gelu 激活的高性能实现，对应 MoE 模型中的核心算子。

```
for i in range(g):
    mmOut = x[offset:offset+group[i]] * weight[i] + bias[i]    # Cube计算
    y[offset:offset+group[i]] = Gelu(mmOut * scale[i] * pertokenScale[...])  # Vector计算
```

**算子规格**：x `[1024, 1024]` int8 ND，weight `[8, 1024, 8192]` int8 **NZ**，bias `[8, 8192]` int32，scale `[8, 8192]` float，pertokenScale `[1024]` float，输出 `[1024, 8192]` float16。

**关键设计**：
- 分组轴为 m 轴，每组独立量化参数
- per-token 量化：pertokenScale 按行范围反量化
- weight NZ 格式：适配 Cube 计算单元的存储布局
- Cube 负责矩阵乘 + bias，Vector 负责反量化 + Gelu

这是 Transformer MoE 推理中的关键算子。详见 [[wiki/static/ascendc/operators/transformer/attention_and_grouped_matmul.md]]。

## 融合模式对比

| 模式 | 计算单元 | 数据流 | 适用场景 |
|---|---|---|---|
| MatmulLeakyReLU | Cube→Vector | L0C→UB→GM | 矩阵乘+激活融合 |
| SIMT Gather+SIMD Adds | SIMT→SIMD | GM→UB→GM | 离散+连续混合 |
| QuantGroupMatmul | Cube→Vector | GM→L0C→UB→GM | MoE分组量化推理 |

## 交叉引用

- Matmul算子实战：[[wiki/static/ascendc/guide/practice/matmul_programming.md]]
- Tiling与数据流：[[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]
- SIMT编程实战：[[wiki/static/ascendc/guide/practice/simt_programming_practice.md]]
- 计算模式总览：[[wiki/static/ascendc/patterns/computing_patterns.md]]
- Transformer核心算子：[[wiki/static/ascendc/operators/transformer/attention_and_grouped_matmul.md]]
- 性能优化模式：[[wiki/static/ascendc/patterns/optimization_patterns.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/03_matrix_vector_fusion/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/03_matrix_vector_fusion/matmul_leakyrelu/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/00_introduction/03_matrix_vector_fusion/simt_gather_and_simd_adds/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/03_fusion_compute_practices/README.md]]
- [[raw/static/ascendc/asc-devkit/examples/01_simd_cpp_api/04_best_practices/03_fusion_compute_practices/grouped_matmul/README.md]]