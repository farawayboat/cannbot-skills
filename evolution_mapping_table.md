# AscendC 性能优化演进映射表

## 概述

本文档映射不同 AscendC 算子优化之间的技术演进关系，展示核心优化概念如何在不同算子族之间复用和扩展。

---

## 1. 核心优化概念族谱

```
内存带宽优化
├── DataCopy 优化
│   ├── conversion-datacopy: 批量 DataCopy 合并输出
│   ├── conversion-transpose: 消除独立算子额外搬运
│   └── tail-block: 避免 padding 浪费
│
├── 尾块处理 (Tail Block)
│   ├── convolution-tail: 双轨制 norm/tail 核分离
│   ├── conversion-datacopy: DataCopyPad 对齐填充
│   └── matmul-tiling: Tiling 尾块参数独立计算
│
└── 内存对齐
    ├── tail-block: 32B/64B 对齐 + GatherMask
    ├── conversion-datacopy: DataCopyPad 自动对齐
    └── matmul-quant: 量化数据类型对齐

计算流水线优化
├── 异步/预取
│   ├── matmul-advanced-api: Iterate<false> 异步接口
│   ├── matmul-advanced-api: L1 多缓冲预取
│   └── matmul-l2-cache: L2 Cache 预加载
│
├── 融合 (Fusion)
│   ├── nn-moe-fusion: SwiGLU API 融合 (5步→1步)
│   ├── nn-moe-fusion: Cube-Vector Workspace 融合
│   ├── conversion-transpose: 消除独立 transpose 算子
│   └── matmul-quant: 计算+量化融合
│
└── 屏障优化
    ├── nn-moe-fusion: PipeBarrier 减少 75%
    └── matmul-advanced-api: UnitFlag 细粒度同步

负载均衡优化
├── 分核策略
│   ├── nn-fa-partition: 三级层次化分配 (Batch→Row→Block)
│   ├── nn-fa-partition: 代价模型 + 容忍度机制
│   └── tail-block: 动态 costLimit + 容忍度
│
└── 跳过无效计算
    ├── nn-fa-partition: Causal Mask 块级跳过 (~50%)
    └── online-softmax: Causal Mask Tile Skip (~45%)

Workspace/缓存优化
├── 双缓冲/多缓冲
│   ├── matmul-advanced-api: L0/L1 双缓冲
│   ├── nn-moe-fusion: 4-Workspace 消除互等
│   └── elementwise-double-buffer: Vector Double Buffer
│
└── 片上缓存
    ├── matmul-advanced-api: TSCM/L1 Carry 预加载
    └── sort-topk: TopK Index Cache
```

---

## 2. 算子族 → 优化技术映射

### 2.1 Conversion 族

| 优化 | 核心概念 | 复用来源 | 验证文件 |
|------|---------|---------|---------|
| datacopy_optimization | 批量 DataCopy 合并 | MTE3 带宽优化通用模式 | `verify_datacopy_optimization.py` |
| transpose_fusion | 消除独立算子额外搬运 | datacopy_optimization (合并输出) | `verify_transpose_fusion.py` |

**演进路径**: `datacopy_optimization` → `transpose_fusion`
- datacopy_optimization 解决"单 loop 内多次 MTE3"问题
- transpose_fusion 扩展到"跨算子边界消除额外搬运"

### 2.2 Convolution 族

| 优化 | 核心概念 | 复用来源 | 验证文件 |
|------|---------|---------|---------|
| tail_block | 尾块动态处理 + 对齐 | 通用尾块处理模式 | `verify_tail_block.py` |

**演进路径**: 尾块处理是通用基础设施，被多个算子族复用

### 2.3 NN 族

| 优化 | 核心概念 | 复用来源 | 验证文件 |
|------|---------|---------|---------|
| flash_attention_pipeline | Pipeline 流水并行 | Cube-Vector 通用流水线 | `verify_flash_attention_pipeline.py` |
| flash_attention_partition | 三级分核 + 代价模型 | tail-block (costLimit) | `verify_flash_attention_partition.py` |
| flash_attention_memory | 内存复用 + 分块 | online-softmax (tile 内存) | `verify_flash_attention_memory.py` |
| moe_fusion | SwiGLU 融合 + 4-Workspace | 融合优化通用模式 | `verify_moe_fusion.py` |

**演进路径**:
```
flash_attention_pipeline (流水基础)
    → flash_attention_partition (分核负载均衡)
    → flash_attention_memory (内存极致优化)

moe_fusion (Workspace 流水线)
    ← flash_attention_pipeline (Cube-Vector 流水)
    ← datacopy_optimization (批量输出)
```

### 2.4 MatMul 族

| 优化 | 核心概念 | 复用来源 | 验证文件 |
|------|---------|---------|---------|
| advanced_api | 高阶 API + 异步预取 | 通用 Cube 优化模式 | `verify_advanced_api.py` |
| tiling_partition | Tiling 尾块分离 | tail-block (双轨制) | `verify_tiling_partition.py` |
| l2_cache | L2 缓存预加载 | advanced_api (TSCM/L1) | `verify_l2_cache.py` |
| quantization | 计算+量化融合 | moe_fusion (融合模式) | `verify_quantization.py` |

**演进路径**:
```
advanced_api (高阶 API 基础)
    → tiling_partition (Tiling 细化)
    → l2_cache (缓存层次扩展)
    → quantization (数据类型融合)
```

### 2.5 Reduction 族

| 优化 | 核心概念 | 复用来源 | 验证文件 |
|------|---------|---------|---------|
| reduction_optimization | 向量化规约 + 尾块 | tail-block (GatherMask) | `verify_reduction_optimization.py` |

### 2.6 Sort 族

| 优化 | 核心概念 | 复用来源 | 验证文件 |
|------|---------|---------|---------|
| topk_index_cache | 索引缓存复用 | l2_cache (缓存预加载) | `verify_topk_index_cache.py` |

**演进路径**: `l2_cache` (数据缓存) → `topk_index_cache` (索引缓存)

### 2.7 Random 族

| 优化 | 核心概念 | 复用来源 | 验证文件 |
|------|---------|---------|---------|
| launch_overhead | Kernel Launch 优化 | 通用 Host 侧优化 | `verify_launch_overhead.py` |

---

## 3. 技术概念横向对比

### 3.1 尾块处理技术对比

| 算子 | 尾块策略 | 对齐方式 | 特殊处理 |
|------|---------|---------|---------|
| convolution-tail | 双轨制 norm/tail | GatherMask / DataCopyPad | AtomicAdd |
| conversion-datacopy | 动态 tile 大小 | DataCopyPad | 批量合并 |
| matmul-tiling | 独立尾块参数 | 16/32 对齐 | 代价模型 |

### 3.2 融合技术对比

| 算子 | 融合类型 | 融合前 | 融合后 | 收益 |
|------|---------|--------|--------|------|
| nn-moe-fusion | SwiGLU API | 5 步 + 4 屏障 | 1 步 + 1 屏障 | 指令数 -80% |
| conversion-transpose | 算子消除 | 2 次 CopyOut | 1 次 CopyOut | 搬运 -50% |
| matmul-quant | 计算+量化 | 2 阶段 | 1 阶段 | 阶段数 -50% |

### 3.3 缓存技术对比

| 算子 | 缓存层级 | 缓存对象 | 预加载策略 |
|------|---------|---------|-----------|
| matmul-l2-cache | L2 | A/B 矩阵 | 双缓冲预取 |
| matmul-advanced-api | L1/TSCM | 输入矩阵 | Nd2Nz 预转换 |
| sort-topk | UB/Register | TopK 索引 | Index Cache |
| online-softmax | UB | KV Tile | 逐 tile 加载 |

---

## 4. 性能收益映射

| 优化 | 理论收益 | 实测收益 | 适用场景 |
|------|---------|---------|---------|
| tail-block | 10-30% | 1.08-1.28x | 数据量非 tile 整数倍 |
| conversion-datacopy | MTE3 次数减少 | 1.1-1.3x | loopCount > 2 |
| conversion-transpose | 消除额外搬运 | 1.2-1.5x | 含 transpose 的融合 |
| nn-fa-partition | 跳过 ~50% 无效计算 | 1.5-2.0x | causal attention |
| nn-moe-fusion | 指令数 -80% | 1.2-1.4x | MoE FFN |
| matmul-advanced-api | 带宽提升 20-30% | 1.1-1.25x | 大 K MatMul |
| matmul-quant | 阶段数 -50% | 1.1-1.2x | 量化 MatMul |
| sort-topk |  reduction -50% | 1.1-1.3x | 重复 TopK 查询 |
| online-softmax | 内存 28-960x | 延迟 ~1.0x | 长序列 attention |

---

## 5. 选型决策树

```
数据量是否能被 tile 整除?
├── 否 → tail-block (双轨制 + GatherMask/DataCopyPad)
│   └── 多核竞争? → AtomicAdd / 确定性模式
│
算子是否包含独立 transpose?
├── 是 → transpose_fusion (消除额外搬运)
│
算子是否包含多次 DataCopy 输出?
├── 是 → datacopy_optimization (批量合并)
│
算子是否是 causal attention?
├── 是 → flash_attention_partition (块级跳过)
│   └── 长序列? → flash_attention_memory (分块内存)
│
算子是否是 MoE FFN?
├── 是 → moe_fusion (SwiGLU + 4-Workspace)
│
算子是否包含 Cube MatMul?
├── 是 → advanced_api (高阶 API)
│   └── MTE2 Bound? → MDL + KdimReorder
│   └── 共享矩阵? → IBShare
│   └── 量化? → quantization (融合)
│
算子是否包含重复 TopK?
├── 是 → topk_index_cache (索引缓存)
│
默认 → 标准实现
```

---

## 6. 文件清单

| 算子族 | 优化 | 设计文档 | 源码映射 | 验证脚本 | 内核代码 |
|--------|------|---------|---------|---------|---------|
| Conversion | datacopy_optimization | `datacopy_optimization_design.md` | `datacopy_optimization_source_mapping.md` | `verify_datacopy_optimization.py` | `kernel/` |
| Conversion | transpose_fusion | `transpose_fusion_design.md` | `transpose_fusion_source_mapping.md` | `verify_transpose_fusion.py` | `kernel/` |
| Convolution | tail_block | `tail_block_design.md` | `tail_block_source_mapping.md` | `verify_tail_block.py` | `kernel/` |
| NN | fa_pipeline | `flash_attention_pipeline_design.md` | `flash_attention_pipeline_source_mapping.md` | `verify_flash_attention_pipeline.py` | - |
| NN | fa_partition | `flash_attention_partition_design.md` | `flash_attention_partition_source_mapping.md` | `verify_flash_attention_partition.py` | `kernel/` |
| NN | fa_memory | `flash_attention_memory_design.md` | `flash_attention_memory_source_mapping.md` | `verify_flash_attention_memory.py` | - |
| NN | moe_fusion | `moe_fusion_design.md` | `moe_fusion_source_mapping.md` | `verify_moe_fusion.py` | `kernel/` |
| MatMul | advanced_api | `advanced_api_design.md` | `advanced_api_source_mapping.md` | `verify_advanced_api.py` | `kernel/` |
| MatMul | tiling_partition | `tiling_partition_design.md` | `tiling_partition_source_mapping.md` | `verify_tiling_partition.py` | - |
| MatMul | l2_cache | `l2_cache_design.md` | `l2_cache_source_mapping.md` | `verify_l2_cache.py` | - |
| MatMul | quantization | `quantization_design.md` | `quantization_source_mapping.md` | `verify_quantization.py` | `kernel/` |
| Reduction | reduction_optimization | `reduction_optimization_design.md` | `reduction_optimization_source_mapping.md` | `verify_reduction_optimization.py` | - |
| Sort | topk_index_cache | `topk_index_cache_design.md` | `topk_index_cache_source_mapping.md` | `verify_topk_index_cache.py` | `kernel/` |
| Random | launch_overhead | `launch_overhead_design.md` | `launch_overhead_source_mapping.md` | `verify_launch_overhead.py` | - |
| Softmax | online_softmax | `online_softmax_design.md` | - | `verify_online_softmax.py` | `online_softmax_ascendc/` |

---

*Generated by CANNBot | Date: 2026-05-26*
