---
title: NPU 图模式优化
ID: wiki_static_model_framework_npu_graph_mode
tags: [npu-graph, ge-graph, npugraph-ex, torch-compile, cache-compile, graph-break, recompile]
sources: ["raw/static/model/cann-recipes-infer/docs/cann/npu_graph_optimization.md lines 1-270"]
created: 2026-06-03
updated: 2026-06-03
---

# NPU 图模式优化

图模式将前向逻辑先被 `torch.compile` 捕获为图，再交给 NPU 后端编译执行，核心收益是减少 Host 逐算子下发开销、让后端在更大范围做算子融合与调度优化。通常只用于 decode（prefill shape 动态易断图）。

## 两种实现方式

| 方式 | 原理 | 特点 |
|------|------|------|
| **GE 图模式** | FX 图 → Ascend IR → GE 引擎编译执行 | 功能稳定、性能优；`dynamic=False` |
| **npugraph_ex** | npugraph capture & replay，下沉调度 | 适配轻量、体验接近 eager；`dynamic=True`（当前因 FIA 算子 `actual_seq_lengths` 仅支持 `list[int]`） |

`acl_graph` 是历史命名，对应 `npugraph_ex`；新模型优先用 `ge_graph` / `npugraph_ex`。

## 编译缓存（cache compile）

解决重复启动同一图的编译开销。缓存命中强依赖模型代码、缓存目录、输入 shape/dtype 和配置的一致性。

## 使能链路

1. **配置层**：`InferenceConfig.model_config.exe_mode` 选择 eager / ge_graph / npugraph_ex
2. **预热层**：`ExecutionEngine.warm_up()` → dummy prefill + decode → 图模式时 decode 预热触发编译
3. **编译层**：`ModelWorker.compile_model()` → `graph_utils.compile_model_forward()`
4. **执行层**：仅 `not is_prefill` 且 `exe_mode ∈ [ge_graph, npugraph_ex]` 时走 `model_compiled`
5. **元数据层**：`ForwardMetaData` 传递 is_prefill / kv_len / actual_seq_lengths 等动态信息

两种图模式在 `compile_model_forward()` 的差异：

| 项目 | npugraph_ex | ge_graph |
|------|-------------|----------|
| 配置方式 | `options` kwargs | `CompilerConfig.experimental_config` |
| 编译后端 | `backend="npugraph_ex"` | `backend=tng.get_npu_backend(...)` |
| 缓存编译 | `torch.npu.npugraph_ex.inference.cache_compile` | `tng.inference.cache_compile` |
| `dynamic` | True | False |
| 配置项 | static_kernel / frozen_parameter | frozen_parameter / tiling_schedule / topology_sorting |

## 模型适配必须条件

1. **eager 模式先跑通**：图模式不修复 eager 错误
2. **prefill/decode 明确区分**：prefill 保持 eager，decode 用图模式；用 `is_prefill` 区分路径
3. **动态信息显式传入**：kv_len / position_ids / actual_seq_lengths 等由框架构造传入，不在模型内部推导
4. **KV Cache 预分配原地更新**：用 `scatter_update_` 而非 `torch.cat`，避免 shape/地址变化导致重编译
5. **避免 Graph Break 写法**：禁用 `.item()`、Tensor 驱动的 Python if/while、forward 内临时创建 shape 控制分支

## FIA 融合算子适配

| 模式 | FIA 接口 | actual_seq_lengths |
|------|----------|--------------------|
| ge_graph | `torchair.ops` | Tensor |
| npugraph_ex | `torch_npu` | `list[int]`（当前） |

## 推荐适配步骤

1. 跑通 eager + 精度验证
2. 消除 graph break 和重编译风险（去掉 `.item()` / 动态控制流 / 固定 KV 地址和 shape）
3. 功能精度验证（对比 eager/graph 输出）
4. 按需开启增强特性（cache_compile / static_kernel / superkernel）

## Troubleshooting 速查

| 现象 | 根因 | 处理 |
|------|------|------|
| 编译前报错 | eager 本身错误 | 先单独验证 eager |
| Graph Break | `.item()` / Python 分支 / print | 改写为 Tensor 逻辑 |
| decode 性能无提升 | 重编译 | `torch._logging.set_logs(recompiles=True)` |
| actual_seq_lengths 类型报错 | FA 接口不匹配 | ge_graph→Tensor+torchair.ops；npugraph_ex→list[int] |
| cache compile 不生效 | 缓存目录/配置变化 | 固定 cache 目录和参数 |

## 参考文档

- [[raw/static/model/cann-recipes-infer/docs/cann/npu_graph_optimization.md]]
- [[wiki/static/model/framework/executor_framework.md]]
- [[wiki/static/model/framework/inference_config.md]]