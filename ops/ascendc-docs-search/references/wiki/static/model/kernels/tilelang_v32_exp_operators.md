---
id: wiki_static_model_kernels_tilelang_v32_exp_operators
title: TileLang融合算子(V3.2-Exp)
created: 2026-06-03
updated: 2026-06-03
tags: [tilelang, bisheng, li, sfa, npu-adapt, deepseek-v3.2]
class: model/kernels
---

# TileLang融合算子(V3.2-Exp)

TileLang 是 TileAI 开源社区提出的算子编程语言，采用类 Python 语法，基于 TVM 构建底层编译器，将调度空间与数据流解耦封装为可自定义注解和原语。本文介绍 TileLang 在 Ascend NPU 上的适配及推理/训练算子开发实践。

## TileLang NPU 工作流程

- **编译阶段**：多级 Lowering → TensorIR → Ascend Codegen 生成 AscendC 代码 → 毕昇编译器 (bisheng) 编译为 .so 动态库
- **运行阶段**：torch_npu 加载 .so → 封装为 Python 函数 → 用户调用执行

## TileLang NPU 适配

### TileLang API 原语

封装 AscendC 后端接口，提供精简高效原语指令：

| 原语类型 | 名称 | 用法示例 | 功能 |
|---|---|---|---|
| 内核原语 | kernel | `T.kernel(block_num, is_npu=True)` | 对应 AscendC kernel，cid/vid 核索引 |
| 内存分配 | alloc_L1/L0A/L0B/L0C/UB | `T.alloc_L1(shape, dtype)` | 分配片上 buffer |
| 数据搬运 | copy | `T.copy(src, dst)` | Buffer 间拷贝 |
| 计算 | gemm/add/mul/reduce_max | `T.reduce_max(dst, src, tmp, dim)` | 计算原语 |
| 同步 | set_flag/wait_flag/pipe_barrier | `T.set_cross_flag(pipe, eventId)` | 同步原语 |

### CodeGen 适配

- **指令模板封装**：基于 AscendC API 封装指令模板（如 `copy_gm_to_l1`）
- **指令映射**：前端 Tile API 原语映射到后端指令模板
- **编译**：bisheng 编译 AscendC 代码为 .so

### JIT 适配

JIT 动态编译：实时解析输入参数 → 传递维度/类型给 CodeGen → 检测 NPU 硬件资源约束 → 结合运行状态优化指令分配 → 编译为 .so → Python 集成调用。

### API 扩展方式

- **简单 API**：直接调用 Ascend C API 封装（如 `T.exp`：Python 接口 → Codegen 映射）
- **复杂 API**：需 AscendC 多接口封装（如 `T.gemm_v0`：Python 接口 → AscendC 封装 `tl::ascend::gemm_v0` → Codegen 映射）

## 推理算子实现

### SparseFlashAttention

引入 **index 索引张量**显式指定稀疏关联子集，将计算限制在预定义子集上，复杂度从 $O(N^2)$降至 $O(N\cdot S)$。

Block-Level 实现步骤：
1. **查询块加载**：batch/seq_len_q 数据并行，num_heads 张量并行（block=64）
2. **稀疏键值收集**：index 驱动按 topk_tile=64 收集 kv
3. **注意力分数计算**：Cube 计算 `q_tile @ kv_tile.T`，尾部块累加
4. **Online Softmax**：分块稳定在线 softmax，动态维护 m/l 统计量
5. **上下文向量计算**：`P_block @ kv_tile`
6. **循环累加与重缩放**：以64粒度遍历 topk，最终全局重缩放
7. **全局内存写回**

### LightningIndexer

输入 Query/Key，针对每个 Query 输出 TopK 的 Key/Value 索引。

**Cube 核计算**：L1/L0C 缓存设计，核间 Batch 切分，核内多重循环（n2→g→m→n）。每步：`T.copy` 加载 → `T.gemm_v0` 计算 → `T.copy` 写回（`enable_relu=True` 利用 Fixpipe 随路 ReLU）。

**Vector 核计算**：双核负载均衡，ReduceSum 加权相似度计算，增量式 Top-K 归并排序。

CV 协同：`T.barrier_all()` 同步，`T.set_cross_flag("FIX", 0)` 通知 Vector 核开始处理。

## 训练算子

8 个训练算子覆盖 DeepSeek-V3.2 训练场景：

| 算子 | 功能 |
|---|---|
| Rotary Position Embedding | RoPE 前向/反向，支持 interleave/half 模式 |
| moe_token_permute | Token 分发：直方图+前缀和+流水线 Scatter |
| moe_token_permute_grad | 梯度反向 Gather-Reduce，FP32 高精度累加 |
| moe_token_unpermute | Token 回收：Gather + Scale + Accumulate |
| moe_token_unpermute_grad | 双路梯度计算：perm_grad + probs_grad |
| rms_norm | RMS 归一化：平方和→规约→rsqrt→归一化 |
| swiglu | Swish门控激活：Swish(x1)⋅x2 |
| swiglu_grad | SwiGLU 反向：dx1/dx2 计算 |

## 参考文档

- [TileLang-Ascend 代码仓](https://github.com/tile-ai/tilelang-ascend)
- [DeepSeek-V3.2 训练优化](https://gitcode.com/cann/cann-recipes-train/blob/master/docs/llm_pretrain/deepseekv32_pre_train_optimization.md)
- [TileLang 算子替换](https://gitcode.com/cann/torchtitan-npu/blob/master/docs/feature_guides/tilelang_ops.md)
- [Ascend C API 接口](https://www.hiascend.com/document/detail/zh/canncommercial/82RC1/API/ascendcopapi/atlasascendc_api_07_0003.html)
- [[AscendC融合算子(V3.2-Exp)]] — LI/SFA AscendC 实现
- [[PyPTO融合算子(V3.2-Exp)]] — LI/SFA PyPTO 实现
- [[TileLang融合算子(V4)]] — V4 版本 SFA/MHC 算子