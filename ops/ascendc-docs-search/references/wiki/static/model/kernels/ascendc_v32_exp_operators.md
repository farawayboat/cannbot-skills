---
id: wiki_static_model_kernels_ascendc_v32_exp_operators
title: AscendC融合算子(V3.2-Exp)
created: 2026-06-03
updated: 2026-06-03
tags: [ascendc, lightning-indexer, sparse-flash-attention, sfa, tiling, pipeline, deepseek-v3.2]
class: model/kernels
---

# AscendC融合算子(V3.2-Exp)

面向 DeepSeek-V3.2-Exp 架构，基于 Ascend C API 在 Atlas-A3 上实现两个全新融合算子：**LightningIndexer (LI)** 与 **SparseFlashAttention (SFA)**。LI 用于对重要上下文进行稀疏选择（Top-$k$ 已融入算子，较外置收益约20%）；SFA 针对稀疏 Attention 场景做特殊优化。

## LightningIndexer

LI 计算公式：

$$\text{Top-}k\left\{[1]_{1\times g}@\left[(W@[1]_{1\times S_{k}})\odot\text{ReLU}\left(Q_{index}@K_{index}^T\right)\right]\right\}$$

可拆分为：矩阵乘 $S=Q@K^T$ → ReLU → 广播乘权重 → G轴 ReduceSum → Top-$k$。

### LI Tiling 设计

核间基本块大小 $(512,512)$：512行减少右矩阵重复搬运（$g=64$时一次合并8个token），$S_k$方向512保证流水头尾可控与 CV 同步开销可掩盖。

核内 Tiling：
- L1：$Q_{index}$ 常驻 $512\times128\times2\text{B}=128\text{KB}$，实际搬运 $(256,128)$；$K_{index}$ 3-Buffer 循环复用 $3\times256\times128\times2\text{B}=192\text{KB}$
- L0A/L0B/L0C 使能 Double Buffer，矩阵块大小 $(128,128)$ 对昇腾硬件亲和

$Q$ 基本块 $(512,128)$ 将 $K$ 重复搬运次数从 $\lceil S_q/128\rceil$ 降至 $\lceil S_q/512\rceil$；3-Buffer 提升带宽爬坡期搬运效率。

### LI Pipeline 设计

两阶段：$C_1$（MatMul+ReLU）与 $V_1$（向量计算）。采用 Preload 流水排布，提前下发一次 $C_1$ 实现 Cube/Vector 流互相掩盖。

### ReLU 随路实现

Cube 核 FixP 组件提供随路 ReLU：MatMul 结果搬运过程中直接完成 ReLU，无需显式 Vector 核计算。

### Top-k 指令实现

基于昇腾排序指令全量排序，三步流程：
1. **分组排序**：`VBS32` 指令每32个 token 稳定降序排列
2. **归并**：`VMS4v2` 至多4组归并，直到向量长度达到2048
3. **规约**：`VMS4v2` 耗尽模式归并，取前 $k$ 个

总计算量 $totalCount = 4.36S_k + 3.32k$。

### LI 量化支持 — Mat-Duce 算法

`LightningIndexerQuant` 支持 Per-Token-Head INT8 量化输入。采用 Mat-Duce 算法，通过数学变换将规约操作用矩阵乘实现，充分利用 Cube 核与 FixP 随路能力：

计算流程：$\tilde{W}=Scale_Q\odot W$ → $S^{INT32}=Q^{INT8}@K^{INT32^T}$ → FixP DEQF16 转 FP16 → FixP 随路 ReLU → Cube $\tilde{W}^T@S'$ → Vector $P\odot Scale_K^T$ → Top-$k$

步骤5同时完成 $Scale_Q$ 反量化、$W$ 行方向放缩及多头求和，显著提升性能。

## SparseFlashAttention

SFA 计算公式：$\text{softmax}(Q@\tilde{K}^T/\sqrt{d_k})@\tilde{V}$，沿用 FlashAttention 四阶段：$C_1(Q@K^T)$ → $V_1$(online softmax) → $C_2(P@V)$ → $V_2$(rescaling)。

### SFA Tiling 设计

核间基本块 $(256,512)$。核内：
- L1：$Q/P$ 分时复用 $4\times128\times288\times2\text{B}=288\text{KB}$；$K/V$ 3-Buffer $3\times128\times288\times2\text{B}=216\text{KB}$
- L0A/L0B/L0C Double Buffer，$C_1$ 阶段块大小 $(128,96),(96,128)$；$C_2$ 阶段 $(128,128)$

### SFA Pipeline 设计

采用 Preload 流水排布消除依赖，平台期 Cube 流完美掩盖 Vector 流，较朴素排布有较大性能收益。

### 访存优化

稀疏场景单次访存数据量小，指令下发成为瓶颈。优化：
- 利用 A3 1:2 CV 比特性，Vector 核发射访存指令，指令下发效率提高一倍
- 离散数据点成对聚合，利用 `srcGap` 参数实现成对访存，提升带宽

## 易用性提升

### TilingKey 模板化

采用 Ascend C Tiling 模板编程替代传统 TilingKey，定义模板参数及组合实现分支管理，减少对数字型 TilingKey 依赖。

### 分核计算下沉

将分核计算从 AICPU 进一步下沉到 AICore 内部执行，简化调用链条，消除 Tiling 依赖前序算子引入的调度开销。

## 参考文档

- [AscendC LI/SFA 算子源码](https://gitcode.com/cann/cann-recipes-infer/blob/master/docs/models/deepseek-v3.2-exp/deepseek_v3.2_exp_ascendc_operator_guide.md)
- [FixP 随路量化激活搬运](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/83RC1alpha003/API/ascendcopapi/atlasascendc_api_07_00130.html)
- [Tiling模板编程](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/83RC1alpha002/opdevg/Ascendcopdevg/atlas_ascendc_10_00025.html)
- [srcGap 参数](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/83RC1alpha002/API/ascendcopapi/atlasascendc_api_07_0103.html)
- [[AscendC融合算子(V4)]] — V4 版本 SAS/Compressor/LI 算子
- [[DeepSeek-V3.2-Exp 推理指南]] — 模型整体推理方案