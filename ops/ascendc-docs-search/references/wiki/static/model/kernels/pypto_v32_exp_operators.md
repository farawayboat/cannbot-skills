---
id: wiki_static_model_kernels_pypto_v32_exp_operators
title: PyPTO融合算子(V3.2-Exp)
created: 2026-06-03
updated: 2026-06-03
tags: [pypto, tensor-tile, mpmd, pto-isa, dsa, deepseek-v3.2]
class: model/kernels
---

# PyPTO融合算子(V3.2-Exp)

PyPTO 是 CANN 自研高效编程框架，提供面向 MPMD（类似 Mega Kernel）开发的 Tensor/Tile 编程范式，简化融合算子开发流程同时保持高性能。

## PyPTO 核心特性

### Tensor/Tile 编程范式

- **Tensor** 为基础数据结构，计算对 Tensor 进行数学运算
- **Tile** 是 Tensor 切分后的小块数据，切分过程称为 Tiling，使核内 SRAM 容纳 Tile 数据并复用
- 开发者聚焦算法逻辑与 Tile Shape 设置，无需感知内存/调度/硬件底层细节

### PTO 指令

PTO (Parallel Tile Operation) 指令是框架提供的底层硬件抽象 Tile Operation，可针对不同芯片适配实现跨平台支持。开发者也可自定义扩充 PTO 指令。

主要 PTO 指令类别：
| 分类 | 指令 | 功能 |
|---|---|---|
| Element Op | TADD | 逐元素加法 |
| Tile-Scalar Op | TADDS | 标量+Tile逐元素 |
| Axis Op | TROWSUM | 行方向求和 |
| MATMUL Op | MAMULB | Tile矩阵乘法 |
| Fix Pipe Op | TMOV | 寄存器搬移+随路运算 |
| MEM Op | TLOAD/TSTORE | 内存加载/写回 |
| Complex Op | TCVT | 类型转换 |

### 核内 SRAM 管理

两种 Tiling 调优方式：设定 Tile Shape（框架内置展开）或自定义 Tiling 方法。子图切分考虑 Operation 亲和性、子图同构性、并行度与搬运权衡。

### MPMD 运行时

不同于 SPMD，MPMD 无需全局同步，利用数据生产消费关系构建任务间依赖：创建依赖 → AICPU 按拓扑下发无依赖任务到空闲 AI 核 → 回调解除后续依赖。

### Human-In-The-Loop 调优

可视化集成开发环境，查看各阶段输出，控制运行过程，修改后重新提交执行，快速迭代优化。

## 融合算子示例

### Indexer Prolog

Indexer Prolog 是 Deepseek Indexer Attention 前半部分，计算流程包括 Indexer Q、Indexer Cache、Indexer Weight 三条独立计算流。

**量化策略**：Q_b_proj 使用 W8A8 量化；Indexer Q 使用 A8 量化，Indexer Cache 使用 C8 量化；反量化因子 FP16 存储；量化前进行 Hadamard 变换消除 outlier。

**性能**：典型 Shape（4 Batch, MTP1, KV-Cache 64K）下已逼近理论极限性能。

计算公式：
- Indexer Q: $\bold{q}, \bold{q}_{scale} = \text{DynamicQuant}(\text{Hadamard}(\text{RoPE}(\text{DeQuant}(\bold{q} \cdot \bold{w}_{qb}))))$
- Indexer Cache: $\bold{k}, \bold{k}_{scale} = \text{DynamicQuant}(\text{Hadamard}(\text{RoPE}(\text{LayerNorm}(\bold{x} \cdot \bold{w}_k))))$

### Deepseek Indexer Attention

DIA 由 MLA Prolog、Indexer Prolog、LightningIndexer、SparseFlashAttention 四部分构成，PyPTO 允许将四部分融合成一个完整大算子。

**泳道图优化**：
- 离散 Gather 占耗时 70%+ → 自定义 Gather TileOp 从 GM 离散搬运到 L1 连续空间
- Indexer Prolog matmul M轴=1 → 合轴撑大 M轴
- 子图间 barrier → 消除 barrier 充分融合
- reshape 空子图 → 消除空子图减少 delay

优化后运行时长缩短 **75%**。

### Lightning Indexer

LI 是 DIA 的一部分。泳道图分析发现三个异常点：MatMul 未第一时间执行、第三列核未对齐、TopK 拖尾。

**优化措施**：
- 补齐数据搬运 Pass 泛化能力（+10%）
- 调整 L1 复用参数 `config::SetPassOption(L1_REUSE, 32)`
- 调整 Tile Shape `TileShape::Current().SetVecTile({64, 256})`（+17%）

总优化 **27%**。

## 参考文档

- [PyPTO Deepseek Lightning Indexer Prolog 源码](https://gitcode.com/cann/cann-recipes-infer/tree/master/ops/pypto/src/lightning_indexer_prolog_pto/op_kernel/)
- [PyPTO Deepseek Indexer Attention 源码](https://gitcode.com/cann/cann-recipes-infer/tree/master/ops/pypto/src/deepseek_indexer_attention/op_kernel/)
- [PyPTO Deepseek Lightning Indexer 源码](https://gitcode.com/cann/cann-recipes-infer/tree/master/ops/pypto/src/lightning_indexer_pto/op_kernel/)
- [Cann-PyPTO 仓库](https://gitcode.com/cann/pypto)
- [[PyPTO融合算子(V4)]] — V4 版本 hc_pre/Compressor/SWA/CFA/SCFA 算子
- [[AscendC融合算子(V3.2-Exp)]] — AscendC 实现的 LI/SFA 算子