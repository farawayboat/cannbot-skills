---
id: wiki_static_model_kernels_pypto_v4_operators
title: PyPTO融合算子(V4)
created: 2026-06-03
updated: 2026-06-03
tags: [pypto, pto-isa, swa, cfa, scfa, mla-prolog, indexer-prolog, deepseek-v4]
class: model/kernels
---

# PyPTO融合算子(V4)

面向 DeepSeek-V4 架构，PyPTO 实现多个融合算子：**hc_pre**、**Compressor**、三类 FA 算子（**SWA**、**CFA**、**SCFA**），以及适配新架构的 **MlaProlog** 和 **IndexerProlog**。同时引入 PTO-ISA 跨代际兼容能力。

单 die 64 batch, MTP1, 序列 8k 下的实测性能（代码量0.2-0.9 KLOC，开发效率3-7天）：

| 算子 | Duration(us) |
|---|---|
| SWA | 65 |
| CFA (cmp_ratio=128) | 90 |
| SCFA (cmp_ratio=4) | 160 |
| Compressor C4LI | 55 |
| Compressor C4A | 80 |
| Compressor C128A | 55 |
| MlaProlog | 130 |
| hc_pre | 70 |
| IndexerProlog | 101 |

## hc_pre

mHC 的前置处理，每层调用两次（attention/ffn 前）。

### 计算过程

1. RMSNorm 分母：$rsqrt = \sqrt{\frac{1}{\frac{1}{n}\sum x_i^2 + \epsilon}}$
2. mixes：$mixes = (x @ hc\_fn) \odot rsqrt$
3. Sinkhorn-Knopp：逐行归一化→逐列归一化，迭代次数由 `hc_sinkhorn_iters` 控制
4. y 计算：$y = rowsum(pre \odot x)$

### 优化策略

- **流水并行**：RMSNorm（Vector）与 $x@hc\_fn$（Cube）无依赖，MPMD 同时执行
- **指令优化**：Sinkhorn-Knopp 中通过 pass 优化和 PTO 指令避免显式广播
- **MatMul 优化**：Decode 场景 K 轴长 M/N 小，采用切 K 分核充分利用计算资源
- **计算优化**：Prefill 时计算转置 $hc\_fn^T @ x^T$，使归约轴更高效

## MlaProlog

MLA 将 hidden states 处理为 query 和 kv 的计算操作。

### 计算过程

1. Query：$c^Q = \text{RmsNorm}(x @ wq\_a)$ → $q = \text{RmsNorm}(c^Q @ wq\_b)$ → RoPE(inplace interleaved)
2. Kv：$k = \text{RmsNorm}(x @ wkv)$ → RoPE(inplace interleaved)

### 优化策略

- **流水并行**：$x@wq\_a$ 和 $x@wkv$ 并行执行；后续 RmsNorm 亦并行
- **Unrollist**：对动态 t 多分档 + Tile 切分采用静态 tTile，不同场景均达较优性能
- **合图优化**：`cube_nbuffer_mode=1, vec_nbuffer_mode=2` 合并同结构子图
- **MatMul 优化**：设置 tile_shape 均衡分配，使能切 K 和大包搬运

## Compressor

### 计算过程

$kv = X@W^{KV}$, $score = X@W^{Gate}+ape$ → 刷新 kv_state/score_state → 当 start_pos+1 为 compress_ratio 倍数时压缩 → RMSNorm + RoPE 后处理。

### 优化策略

- **MatMul 优化**：动态 batch 用 b=64 切分；K 轴使能大包搬运提升带宽
- **向量操作优化**：`pg_skip_partition=True` 让一个 batch 的 vector 处理在同一子图内，避免断图搬入搬出；使用 scatter_update_3d 避免 concat 性能劣化

## IndexerProlog

仅出现在 compress_ratio=4 的层，为 LightningIndexer 提供输入 q、weight、q_scale。

1. q 计算：$q\_tmp = \text{qr}@idx\_wq\_b \cdot \text{scale}$ → Hadamard + RoPE → Quant
2. weights 计算：$weights = x@weights\_proj \cdot \frac{1}{\sqrt{\text{idx\_nq} \cdot \text{head\_dim}}}$

## FA 类算子：SWA、CFA 和 SCFA

### SWA (Sliding Window Attention)

compress_ratio=1 场景，通过掩码实现 Prefill/不同 MTP 配置高效实现。

### CFA (Compressed Flash Attention)

compress_ratio=128 场景。KV 来源：ori_kv（滑窗选取）+ cmp_kv（因果注意力）。

### SCFA (Sparse Compressed Flash Attention)

compress_ratio=4 场景。对 cmp_kv 通过 cmp_sparse_indices 离散选取，UB 聚合后高效 Attention 计算。

## PTO-ISA 跨代际兼容

PyPTO 后端基于 PTO 虚拟指令集打造，兼容 A2/A3/950D 新旧核架构，"兼容不降速"。封装 DSA 定制优化，结合毕昇 PTO 编译器 VF 融合能力，实现 micro kernel 级融合。PTO ISA 提供 TPRINT、融合信息统计等 DFX 能力。

### hc_post

hc_post 仅用 Vector 核。PTO-ISA 结合毕昇编译器 VF 融合，自动融合性能提升 **22.7%**。

## 参考文档

- [Cann-PyPTO 仓库](https://gitcode.com/cann/pypto)
- [PyPTO V4 算子文档](https://gitcode.com/cann/cann-recipes-infer/blob/master/docs/models/deepseek-v4/deepseek_v4_pypto_operator_guide.md)
- [[PyPTO融合算子(V3.2-Exp)]] — V3.2 版本 IndexerProlog/LI/DIA
- [[AscendC融合算子(V4)]] — SAS/Compressor/LI AscendC 实现
- [[mHC融合算子(V4)]] — HcPre/HcPost 融合算子详细设计