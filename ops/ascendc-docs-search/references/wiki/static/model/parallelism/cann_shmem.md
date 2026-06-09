---
title: CANN SHMEM 编程
ID: wiki_static_model_parallelism_cann_shmem
tags: [shmem, kvoffload, deepep, hixl, compute-communication-fusion]
sources: ["raw/static/model/cann-recipes-infer/docs/models/deepseek-v4/deepseek_v4_shmem_guide.md"]
created: 2026-06-03
updated: 2026-06-03
---

# CANN SHMEM 编程

CANN SHMEM 编程接口对标 OpenSHMEM 概念，基于 CANN 提供全局内存交互能力，封装 Host 侧与 Device 侧接口，为模型与算子开发者提供高效、易用的跨设备内存通信能力，简化卡间数据同步与通算融合算子开发流程。更多信息参考 [SHMEM 开源仓](https://gitcode.com/cann/shmem)。

核心价值：

- 简化分布式场景下的卡间通信逻辑，降低算子开发门槛
- 集成 MTE、xDMA 等高性能通信引擎，支持 D2D/D2H 通信方式
- 与 CANN 生态深度适配，支持通算融合类算子的快速部署

## KVCache Offload 优化

Offload 将 LLM 推理中的 KV Cache 卸载到 Host 内存，减轻 Device 内存压力。与稀疏注意力结合，可应对长序列推理的内存和计算瓶颈，增大 batch size。

SHMEM 提供统一内存管理：模型侧无需感知 Host/Device 内存差异，调用 torch 接口即可实现 h2d/d2h 数据搬运；同时得益于低延迟高带宽通信使能，Offload 中 KV Cache 的 h2d 耗时减少。

以 DeepSeek V3.2 为例：

1. 初始化阶段：调用 `aclshmem_malloc` 为 KV Cache 分配 Host 侧内存，映射到 Device，推理中直接当作 Device tensor 使用
2. Prefill 阶段：KV Cache 异步卸载到 Host 内存
3. Decoding 阶段：Lightning Indexer 生成 topk ids 后，`npu_gather_selection_kv_cache` 算子直接操作映射后的 Device tensor，无需感知 Host 内存排布

使能 Offload + SHMEM 后，DeepSeek V3.2 在 Atlas A3 64卡、64K 序列长度下，最大 batch size 从 1024 增长到 2048。

未来优化方向：(1) 高访问量 Token Cache 缓存 Device 侧 + 并行掩盖；(2) NOSA 等算法创新；(3) SHMEM 跨机 rH2D/D2rH 实现 Decoding 跨机 Gather。

## HIXL 单边通信

HIXL（Huawei Xfer Library）基于 SHMEM 机制，面向集群场景提供 PUT D2rH 与 GET rH2D 高性能传输。核心优势：

1. 单边零拷贝（One-Sided Zero-Copy）通信
2. 屏蔽硬件差异，兼容多链路跨设备高速互联
3. 极简 API 设计，深度适配开源生态

HIXL 集成 SHMEM 的技术实现：(1) 各进程独立向本地 DRAM 申请私有内存段；(2) 物理地址信息交换构建全局地址池；(3) 跨进程页表映射实现全局统一编址；(4) SDMA 引擎发起远程内存读写。

配置：`OPTION_ENABLE_USE_FABRIC_MEM, 1` 开启 SHMEM 模式。已与 Mooncake 社区深度集成。更多信息参考 [HIXL 开源仓](https://gitcode.com/cann/hixl)。

## DeepEP Dispatch & Combine 通算融合

DeepEP 的 Dispatch 和 Combine 是 MoE 专家并行中 All-to-All 通信的核心操作。

### Dispatch 流程

输入 x（原始 token）和 expertIds（专家分配索引），输出 expandXOut、assistInfoForCombineOut（三元组）、expertTokenNumsOut、epRecvCountsOut。

执行流程：发数据 → 发状态 → 等状态 → 本地 win 区数据拷贝。基于对称内存机制，通过 SHMEM 高效完成通算融合。

### Combine 流程

输入 expandX（专家处理后的数据）、assistInfoForCombine（三元组）、epSendCounts。输出 xOut（恢复到原 rank 的数据）。

Combine 是 Dispatch 的逆映射，执行流程相同。

### SHMEM API 使用

初始化：`MoeDistributeCppBuffer` 分配内存 → `ShmemInit` 设置 rank_id 和总 die 数 → `InitAndGetMC2CommContext` 封装 shmem_context。

使能：算子内通过 `GetShmemDataAddr` / `GetShmemSignalAddr` 获取对端卡数据区和状态区起址。die 集群共享全局虚拟地址，die 间距 1G。

### 编程框架集成

**Tilelang-shmem**：TileLang 是面向 tile 级别编程的 DSL，封装 `T.shmem_ub_put_nbi_new` 等接口，支持 `T.alloc_ub`、`T.sync_all()` 等源语。

**pyPTO-shmem**：PyPTO 采用 PTO 编程范式，API 包括 shmem_put、shmem_get、shmem_signal、shmem_wait、shmem_barrier_all，以及 create_shmem_tensor、shmem_clear_data 等非标准语义。

整网接入：放置 libcommshmem.so 和 _pyshmem.so 动态库，封装 `init_shmem_once` 确保 SHMEM 内存初始化只调用一次，dispatch/combine 入参添加 shmem_context。

## 参考文档

- [NPU DeepSeek SHMEM 通信优化实践（原始文档）](raw/static/model/cann-recipes-infer/docs/models/deepseek-v4/deepseek_v4_shmem_guide.md)
- [SHMEM 开源仓](https://gitcode.com/cann/shmem)
- [HIXL 开源仓](https://gitcode.com/cann/hixl)
- 相关框架页面：[[wiki/static/model/parallelism/r1_prefill_parallel.md]]（MoE EP 并行策略）
- 相关框架页面：[[wiki/static/model/kernels/deepep_dispatch_combine.md]]（DeepEP 算子实现）