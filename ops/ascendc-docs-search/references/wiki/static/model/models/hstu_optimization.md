---
title: "HSTU 模型 NPU 推理优化"
ID: wiki_static_model_models_hstu_optimization
tags: [hstu, paged, reshape-and-cache, kv-cache, recommendation]
sources: ["raw/static/model/cann-recipes-infer/docs/models/hstu/hstu_optimization.md"]
created: 2026-06-03
updated: 2026-06-03
---

# HSTU 模型 NPU 推理优化

HSTU（生成式推荐模型）基于 NPU 的推理优化策略。ModelRunner 接入，参考 [[wiki/static/model/framework/executor_framework.md]]。

## NPU 模型适配

基于 Nvidia Recsys-Examples 实现 GPU 算子 Torch 小算子替换及 KV Cache 管理逻辑，替代原有 tensorrt-llm 框架。

### KV Cache 管理

实现 `kv_cache_manager_impl` 类（`models/hstu/modules/kv_cache_manager_impl.py`），包含：

| 方法 | 功能 |
|------|------|
| `allocate_pools` | 分配 KV Cache 内存池 |
| `get_primary_pool` | 获取主内存池 |
| `get_num_free_blocks` | 查询空闲 block 数 |
| `add_sequence_with_eviction` | 添加序列（含淘汰逻辑） |
| `remove_sequence` | 移除序列 |
| `evict_all_sequences` | 淘汰所有序列 |
| `get_cached_start_position` | 获取缓存起始位置 |
| `get_num_tokens_cached` | 获取已缓存 token 数 |
| `get_cache_block_ids` | 获取缓存 block ID |

参考 [[wiki/static/model/framework/paged_kv_cache.md]]。

### 小算子适配

`jagged_2D_tensor_concat`、`torch_split_2D_jagged`、`torch_add_position_embeddings`、`torch_add_timestamp_positional_embeddings` 等用 Torch 实现替代 GPU 算子。GPU dynamic embedding 用 `nn.Embedding` 替代。

## NPU 融合算子

### hstu_paged

HSTU attention 部分 Nvidia 自定义 cuda 算子，NPU 对应融合算子 `torch.ops.mxrec.hstu_paged`：

```python
jagged_attn_output = torch.ops.mxrec.hstu_paged(
    q=query, k=key, v=value, kv_cache=kv_cache_table,
    mask_type=2, max_seq_len=self._max_seqlen,
    silu_scale=1.0 / self._max_seqlen,
    seq_offset=jd.seqlen_offsets,
    page_offsets=kv_cache_metadata.kv_indptr,
    page_ids=kv_cache_metadata.kv_indices,
    last_page_len=kv_cache_metadata.kv_last_page_len,
    num_target=jd.num_candidates, target_group_size=1,
)
```

### _npu_reshape_and_cache

KV Cache layout 从 `[num_pages, num_layers, 2, block_size]` 改为 `[num_layers, 2, num_pages, block_size]`，使能 `_npu_reshape_and_cache` 加速 append_kv_cache：

```python
torch_npu._npu_reshape_and_cache(src_k, src_v, paged_k_cache, paged_v_cache, slot_i32)
```

### concat_nd_jagged

替换 GPU Triton `triton_concat_2D_jagged` 和 CUDA `jagged_2D_tensor_concat`。基于 RecSDK `concat_2d_jagged`（仅支持 2 tensor concat）增强为支持 n≥2 tensor 的 jagged concat，覆盖更通用的融合拼接需求。

## 分布式推理

### Embedding TP + DP

生成式推荐词表可达千万甚至上亿，Embedding Tables 占绝大部分模型容量。Embedding TP 按 vocab 维切分到不同 NPU 减少单卡显存；TP 外采用 DP 并行处理，流程 DP → TP → DP。

### KV Offload 并行

原仓 HSTU dense 完成后逐层 KV offload（串行）。NPU 优化：每层 Attention 结束后立即触发该层 KV offload，放到另一条 NPU stream 异步执行，计算链路（HSTU dense + MLP + 后处理）与通信链路（KV offload）重叠，显著降低流水线空泡。

## 后续优化方向

- 前处理 `concat_2d_jagged` 融合算子化
- hstu dense 计算与 offload 进一步并行
- 更多融合算子开发接入
- embedding 处理使能 shmem

## 参考文档

- [HSTU 优化原文](raw/static/model/cann-recipes-infer/docs/models/hstu/hstu_optimization.md)
- [[wiki/static/model/framework/executor_framework.md]] — Executor 框架
- [[wiki/static/model/framework/paged_kv_cache.md]] — Paged KV Cache
- [[wiki/static/model/kernels/mhc_fusion_operators.md]] — 融合算子总览