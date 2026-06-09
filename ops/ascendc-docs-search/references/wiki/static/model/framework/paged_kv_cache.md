---
title: Paged KV Cache 管理
ID: wiki_static_model_framework_paged_kv_cache
tags: [kv-cache, paged-attention, block-pool, memory-management, inference]
sources: ["raw/static/model/cann-recipes-infer/docs/design/kv_cache_design.md lines 1-646"]
created: 2026-06-03
updated: 2026-06-03
---

# Paged KV Cache 管理

cann-recipes-infer 采用 Paged Attention 技术管理 KV Cache，以块（Block）为单位分配和回收内存，支持多请求并发共享 NPU 内存资源，兼容 Full Attention 和 Sliding Window Attention 等多种注意力类型。

## 三层架构

| 层 | 类 | 职责 |
|----|-----|------|
| 顶层协调器 | `KVCacheManager` | 请求级入口，跨 attention type 一致性预检查后分配 |
| 逻辑块管理 | `SingleTypeKVCacheManager` | 单一 attn_type 的 block 管理：决定块数、回收旧块、维护 block table |
| 物理块池 | `BlockPool` | block id 的发放与回收，`deque`+`set` 双结构保证 FIFO 和 O(1) 重复释放检测 |

架构图：Scheduler → KVCacheManager → {FullAttentionManager, SlidingWindowManager} → BlockPool

### KVCacheManager 核心接口

- `allocate_slots(request_id, computed_tokens, num_new_tokens, lookahead_tokens=0)` — 两阶段处理：预检查（回收旧块+计算新块数+检查空闲量）→ 分配
- `free(request_id)` — 请求结束时释放全部 block
- `format_usage()` — 逐 attn_type 的 `used/total` 汇总（如 `"full:12/100,sliding:8/100"`）
- `get_contiguous_buf_infos()` — 扁平化导出 cache tensor，供 PD KV 传输使用

### SingleTypeKVCacheManager 子类

| 子类 | 特性 | `get_num_skipped_tokens` |
|------|------|--------------------------|
| `FullAttentionManager` | 全注意力，块随序列线性追加 | 返回 0 |
| `SlidingWindowManager` | 滑窗注意力，过期块置 `_null_block` 并回收 | `max(0, computed_tokens - sliding_window + 1)` |

`_null_block` 用于满足算子约束下的逻辑占位需求，不承载实际 KV 数据。

### BlockPool

初始化时从 `0 ~ num_blocks-1` 创建 block 队列，取出首个作为 `_null_block`。`get_new_blocks(n)` 弹出 n 个 block；`free_blocks(blocks)` 追加回队列尾部。

## 块分配核心流程：allocate_slots

两阶段设计确保不会部分分配导致资源不一致：

1. **预检查阶段**：对每个 Manager → `remove_skipped_blocks` → `get_num_blocks_to_allocate` → `get_num_free_blocks`；任一 Manager 空闲不足则返回 `False`
2. **分配阶段**：全部通过后 → `allocate_new_blocks` → 从 BlockPool 申领 → 更新 `req_to_blocks`

## 辅助模块

### CacheInfo（三层元数据）

- `CacheEntry`：单 cache 条目（cache_name/attn_type/dim/num_head/dtype/needs_block/tensor_setter）
- `LayerCacheInfo`：按 layer 聚合 CacheEntry
- `ModelCacheInfo`：汇总全模型 cache 信息（num_layers/block_size/layer_infos）

分组维度是 `attn_type`，支持单层多 cache、单层多类型。模型通过 `get_cache_info()` 构建元数据。

### CacheUtils

- `validate_cache_info()` — 校验合法性
- `calculate_block_num()` — 固定 block 类型（SWA）优先预留，非固定类型用剩余显存估算
- `allocate_cache_tensors()` — 按 block 规划分配 cache tensor
- `prepare_block_tables()` / `prepare_slot_mapping()` — 按 attn_type 构造批次 block_table 和 slot_mapping

`calculate_block_num()` 对 SWA 固定类型：`max_concurrency × (ceil((sliding_window + 2×next_n) / block_size) + 1) + 1`；对 FullAttention 非固定类型：在线模式下用剩余显存 / per_token_bytes 估算最大 token 数再折算 block 数。

## 新模型适配 Checklist

1. **分析 Attention 形态**：确定每个 cache 的 `attn_type`（FullAttention / SlidingWindow）
2. **配置 Cache 信息**：在 attention `__init__` 中定义 cache 变量 + CacheEntry 列表；在模型类中实现 `get_cache_info()` 返回 `ModelCacheInfo`
3. **接入 block_table / slot_mapping**：从 `forward_metadata` 按 `self.attn_type` 取出对应 tensor，传入 attention forward
4. **验证链路**：初始化链路（`get_cache_info` → `validate` → `calculate_block_num` → `allocate` → `KVCacheManager`）+ 运行期链路（`allocate_slots` → `prepare_block_tables/slot_mapping` → forward）+ 释放链路（`free` → BlockPool 回收）
5. **可选扩展**：新增 `SingleTypeKVCacheManager` 子类 + 注册到 `ATTN_TYPE_MANAGER_MAP`

## 参考文档

- [[raw/static/model/cann-recipes-infer/docs/design/kv_cache_design.md]]