---
id: wiki_static_model_kernels_ascendc_v4_operators
title: AscendC融合算子(V4)
created: 2026-06-03
updated: 2026-06-03
tags: [ascendc, sas, compressor, lightning-indexer, aicpu, fp8, deepseek-v4]
class: model/kernels
---

# AscendC融合算子(V4)

面向 DeepSeek-V4 架构，在 Atlas-A3 和 950PR/DT 同步发布三个融合算子：**SparseAttnSharedKV (SAS)**、**Compressor** 和增强版 **LightningIndexer (LI)**。SAS 覆盖 SharedKV 下多种 FlashAttention 场景（SWA/CFA/SCFA 及组合）；LI 适配 compress ratio 阶梯 mask 并在 950PR/DT 上用 Histograms 加速 Top-$k$；Compressor 融合复杂压缩算法。三算子均支持 FP8 量化。

## DeepSeek-V4 Attention 整体结构

V4 将 $K,V$ 统一为同一份（SharedKV），引入 Attention Sink 与交错 Hybrid Attention，分三类层：
- **C1A**：前两层，仅 ori_KV 的 Sliding Window Attention (window=128)
- **C4A**：奇数层（除第一层），ori_KV SWA + cmp_KV 稀疏计算（每4 token+前4 token 压缩）
- **C128A**：偶数层（除第二层），ori_KV SWA + cmp_KV 稠密计算（每128 token 压缩）

## Compressor

### 计算公式

**C4A层**：给定 $X\in\R^{s\times h}$，计算 $C^a,C^b,Z^a,Z^b$（4组 KV/Gate 权重），每4个 KV 压缩为1个：

$$C_i^{\text{Comp}} = [1]_{1\times8} @ (\text{softmax}([Z^a;Z^b]+B) \odot [C^a;C^b])$$

**C128A层**：单一 $C,Z$，每128个 KV 压缩为1个：

$$C_i^{\text{Comp}} = [1]_{1\times128} @ (\text{softmax}(Z_{[\cdot]}+B) \odot C_{[\cdot]})$$

后处理：RMSNorm → Partial RoPE。

**融合价值**：大量非计算向量操作（split/slice）在搬运中随路实现，大幅降低耗时。

### Tiling 设计

**Atlas-A3**：
- C128A：$X$ 矩阵 $2\times256\times256\times2\text{B}=256\text{KB}$，$W^{KV}/W^{Gate}$ 各 $(256,64)$，L0 基本块 $(128,128)$
- C4A：$X$ $(128,256)=64\text{KB}$，$W^{aKV}/W^{bKV}/W^{aGate}/W^{bGate}$ 各 $(256,64)$，L0C 存2个分块累加

**Decode**：切分 $d$ 轴（64→32）提高核数与带宽利用率。

**基本块 Cost Model**：$\frac{(baseM+baseN)\times baseK\times2}{\text{Bandwidth}} \leq \frac{baseM\times baseN\times baseK}{4096}$

### 错位写入

C4A 中 $Z^b,C^b$ 计算下标与 $Z^a,C^a$ 计算下标有重叠，通过错位写入：红色部分写入时指定额外地址偏移，保证与黄色部分对齐，UB 即可进行后续向量计算。

## LightningIndexer

### 计算公式

FP8(E4M3) 量化输入，含反量化系数 $Scale_q, Scale_k$：

$$\text{Top-}k\left\{[1]_{1\times n}@_n\left[(W@_{1}[1]_{1\times S_{k}})\odot\text{ReLU}\left(Q_{index}@_{d}K_{index}^T\right)\right]\right\}$$

7步流程：MatMul → ReLU → $W'=Scale_q\odot W$ → 广播乘 → ReduceSum → 乘 $Scale_k$ → Top-$k$。

### Top-k 950PR/DT 方案

利用 950PR/DT Histograms 指令（每 cycle 64个数字分到0-127/128-255桶）：

1. **保序变换**：float → uint32/uint16，NaN→0，负数→$\sim x$，正数→$x\oplus 2^{31}$
2. **多级直方图分桶**：uint32 切为4个 uint8，逐级绘制直方图定位临界桶，丢弃小于临界桶元素
3. **向量化筛选**：大于 $value_k$ 的 mask 筛选，等于 $value_k$ 的补齐到 $k$ 个

理论开销 $(S_k/256\times111+192)$ cycle，$S_k=16384$时7296 cycle；Atlas-A3 sort32/mrgsort 方案约28375 cycle。

## SparseAttnSharedKV

### 计算公式

$$O = \text{softmax}(Q@\tilde{K}^T \cdot \text{softmax\_scale})@\tilde{V}$$

$\tilde{K}=\tilde{V}$ 为 SharedKV。Atlas-A3 半精度四阶段（$C_1/V_1/C_2/V_2$）；950PR/DT 伪量化五阶段（新增 $V_0$ KV 反量化）。

### Tiling 设计

Atlas-A3：基本块 $(256,512)$，实际可能为 $(64,512)$（C4A 稀疏无法合轴）。L1：$Q/P$ 分时复用 $4\times128\times256\times2\text{B}=256\text{KB}$；$K/V$ 3-Buffer $3\times128\times256\times2\text{B}=192\text{KB}$。

### 多场景覆盖

关键入参：`ori_kv`, `ori_win_left/right`, `cmp_kv`, `cmp_ratio`，组合覆盖 C1A(仅 SWA)、C4A(SWA+稀疏cmp)、C128A(SWA+稠密cmp) 场景。

## AICPU Scheduler

值依赖算子需运行时上下文长度。传统 Host Scheduler 打断执行流水；AICPU Scheduler 将分核策略计算放到 AICPU：

- Host 计算：max workspace、tiling key、block dim、tiling data
- AICPU 计算：具体分核策略 metadata

优势：灵活不需框架特殊识别；对 aclgraph 图模式友好；每计算模式只执行一次可复用。

调用方式：
```python
metadata = torch_npu.npu_sparse_attn_sharedkv_metadata(...)
result = torch.ops.custom.npu_sparse_attn_sharedkv(..., metadata=metadata, ...)
```

## 参考文档

- [AscendC V4 算子文档](https://gitcode.com/cann/cann-recipes-infer/blob/master/docs/models/deepseek-v4/deepseek_v4_ascendc_operator_guide.md)
- [SAS AICPU Scheduler](https://gitcode.com/cann/ops-transformer/tree/master/experimental/attention/sparse_attn_sharedkv_metadata)
- [LI AICPU Scheduler](https://gitcode.com/cann/ops-transformer/tree/master/experimental/attention/quant_lightning_indexer_metadata)
- [AICPU算子开发](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/850alpha001/opdevg/tbeaicpudevg/atlasopdev_10_0001.html)
- [Atlas-A3 LI Tiling](https://gitcode.com/cann/cann-recipes-infer/blob/master/docs/models/deepseek-v3.2-exp/deepseek_v3.2_exp_ascendc_operator_guide.md)
- [[AscendC融合算子(V3.2-Exp)]] — V3.2 版本 LI/SFA 算子
- [[PyPTO融合算子(V4)]] — PyPTO 实现的 Compressor/SWA/CFA/SCFA