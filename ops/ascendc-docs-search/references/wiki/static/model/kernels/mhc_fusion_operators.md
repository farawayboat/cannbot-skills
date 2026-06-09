---
id: wiki_static_model_kernels_mhc_fusion_operators
title: mHC融合算子(V4)
created: 2026-06-03
updated: 2026-06-03
tags: [mhc, hcpre, hcpost, cv-pipeline, a3-disaggregation, deepseek-v4]
class: model/kernels
---

# mHC融合算子(V4)

针对 [Manifold-Constrained Hyper-Connections](https://arxiv.org/abs/2512.24880) 结构，发布两个融合算子：**HcPre** 和 **HcPost**，分别处理 mHC 前后处理计算。融合消除内存墙，CV 流水并行，极致 Tiling 与流水设计。

A3 为分离架构（Cube:Vector=1:2），CV 数据交换需借助 HBM workspace。

## HcPre 融合算子

### A3 Decode 场景实现

m 较小，需在 K 轴做多核切分提升性能。

**阶段一流水**：搬运→类型转换→Cube 计算，形成 CV 流水。中间内存较小基本 L2 命中，提升流水效率。

**阶段二流水**：提前搬运 x，掩盖 pre、post 和 combine 的 Vector 计算开销。

性能测试：

| 规格 | 性能(us) |
|---|---|
| b*s=16; hc=4; d=4096 | 32.8 |
| b*s=32; hc=4; d=4096 | 37 |
| b*s=64; hc=4; d=4096 | 44 |
| b*s=128; hc=4; d=4096 | 60 |

### A3 Prefill 场景实现

根据 token 分核，形成 CV 流水。一阶段和二阶段串行执行（后续优化可让两个 V 核分别执行不同阶段形成流水）。

性能测试：

| 规格 | 性能(us) |
|---|---|
| b*s=4K; hc=4; d=4096 | 1254.916 |
| b*s=16K; hc=4; d=4096 | 4784.204 |
| b*s=64K; hc=4; d=4096 | 18545.39 |

## HcPost 融合算子

小算子下瓶颈在于内存墙。融合后数据不出 UBuffer（核内 buffer），减少 HBM 访存，极大提升性能。

### A3 实现设计

Vector 中间计算结果在 UBuffer 上完成，避免 GM 往返搬运。

### Tiling 与流水设计

在 b、s、d 轴分核（b+s 合为 bs 轴）。每个核最低搬运 4KB，n 维数据 ≥1KB 且512B对齐。

根据 hc 大小分两种模板：

1. **hc 较小**：一次性将 residual tile `(m, hc, n)` 搬入 UB，流水执行
2. **hc 泛化**：UB 可能不够用，在 residual 的 hc 上开循环流水，每次搬入 t 个

性能测试：

| 规格 | 性能(us) |
|---|---|
| b*s=8; hc=4; d=4096 | 5.09 |
| b*s=16; hc=4; d=4096 | 5.37 |
| b*s=32; hc=4; d=4096 | 6.99 |
| b*s=64; hc=4; d=4096 | 9.16 |
| b*s=128; hc=4; d=4096 | 13.85 |
| b*s=4K; hc=4; d=4096 | 319.86 |
| b*s=16K; hc=4; d=4096 | 1264.68 |
| b*s=64K; hc=4; d=4096 | 5044.53 |

## 跨框架参考

mHC 算子同时在多个框架实现：
- **AscendC**：本页所述 HcPre/HcPost 融合算子
- **PyPTO**：hc_pre 通过流水并行+指令优化+MatMul切K实现，hc_post 通过 PTO-ISA VF 融合提升22.7%
- **TileLang**：通过 T.Parallel/T.Pipelined 原语表达 Sinkhorn-Knopp 行列归一化与多流特征缩放

## 参考文档

- [mHC 论文](https://arxiv.org/abs/2512.24880)
- [mHC 融合算子文档](https://gitcode.com/cann/cann-recipes-infer/blob/master/docs/models/deepseek-v4/deepseek_v4_mHC_guide.md)
- [A3 基本架构](https://www.hiascend.com/document/detail/zh/canncommercial/82RC1/opdevg/Ascendcopdevg/atlas_ascendc_10_0008.html)
- [[PyPTO融合算子(V4)]] — hc_pre/hc_post PyPTO 实现
- [[TileLang融合算子(V4)]] — MHC TileLang 实现
- [[AscendC融合算子(V4)]] — SAS/Compressor/LI AscendC 实现