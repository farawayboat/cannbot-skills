---
title: Executor 框架架构
ID: wiki_static_model_framework_executor_framework
tags: [executor, framework, offline-inference, online-inference, scheduler, model-worker, execution-engine]
sources: ["raw/static/model/cann-recipes-infer/docs/design/executor_design.md lines 1-478"]
created: 2026-06-03
updated: 2026-06-03
---

# Executor 框架架构

cann-recipes-infer 的 Executor 模块统一模型执行流程，提供 offline（批处理）和 online（Client-Server PD 分离）两种执行方式，使模型工作集中在性能优化而非重复流程代码。

## 目录结构

```
executor/
├── core/                  # 核心引擎组件
│   ├── config/            # 配置类（InferenceConfig、CommManager）
│   ├── engine/            # 执行引擎（ExecutionEngine）
│   ├── kv_cache/          # Paged KV cache 管理（KVCacheManager / BlockPool）
│   ├── model_worker/      # 模型 Worker（ModelWorker、MTPWorker）
│   ├── scheduler/         # 调度器基类（Scheduler）
│   └── types_/            # 公共类型（Request、Batch、ForwardMetaData 等）
├── offline/               # 离线推理入口（OfflineInference）
├── online/                # 在线推理入口（Router / Bootstrap / KVTransfer / PD Scheduler）
├── model_loader/          # 权重加载
├── scripts/               # 启动脚本
└── utils/                 # 工具函数
```

## 核心组件

### InferenceConfig

统一配置容器，包含五个子配置：DataConfig（数据集/序列长度）、ModelConfig（模型路径/执行模式/MTP）、ParallelConfig（TP/DP/EP 并行）、SchedulerConfig（batch_size/max_tokens）、DisaggConfig（PD 分离运行时）。前四个由 YAML 加载；DisaggConfig 由 `server.py` 启动时按 CLI 参数构造。详见 [[wiki/static/model/framework/inference_config.md]]。

### CommManager

通信组管理器，分两阶段：模型计算 HCCL 组（离线/在线均建）和调度 Gloo 组（仅 online）。调度组含 `dp_leader_group`（跨 DP 组同步）和 `tp_cpu_group`（DP 组内广播请求）。

### ModelWorker

模型执行载体，持有模型实例、KV cache、图编译后的执行图。核心方法：`init()` → 加载 hf_config → CommManager → 权重；`init_kvcache()` → 分配 KV Cache；`compile_model()` → 图模式编译；`inference()` → 单次 forward。

### ExecutionEngine

连接 Scheduler 与 ModelWorker：`forward_batch(batch)` 调用 `_build_model_inputs` → `ModelWorker.inference` → `_sample_tokens` → `Batch.update_requests_from_batch`。`warm_up()` 执行 dummy prefill + decode 触发算子预热，图模式下在 dummy prefill 后调用 `compile_model`。

### Scheduler

请求生命周期管理：Waiting → Prefilling → Running → Finished。关键接口：`_schedule_prefill_batch()`（从等待队列取出请求）、`_on_prefill_complete()`（prefill 完成入 running）、`_should_finish()`（EOS 或长度限制命中时结束）。详见 [[wiki/static/model/framework/paged_kv_cache.md]] 和 [[wiki/static/model/framework/pd_disagg_inference.md]]。

## 离线推理流程

```
OfflineInference.__init__(config)
  → ExecutionEngine.__init__(config)   # Phase 1: 资源占位
  → ExecutionEngine.init()             # Phase 2: 加载权重 + KV Cache
  → engine.warm_up()                   # dummy prefill + decode
  → Scheduler.__init__()               # 初始化请求队列

OfflineInference.generate(prompts)
  → scheduler.add_request(prompt) ×N
  → 推理循环 while scheduler.has_work()
    → scheduler.run_step(engine)
      → _schedule_batch() → 创建 Batch
      → engine.forward_batch(batch) → model forward
      → _process_batch_output() → 更新 request 状态
```

关键数据流：`waiting_queue[Request]` → `Batch.input_ids[TotalTokens]` → `ForwardMetaData` → `model.forward()` → `logits` → `next_tokens` → `Batch.update_requests_from_batch()` → Scheduler 状态机推进。

## 在线推理（PD 分离）

Prefill 与 Decode 拆到独立服务实例，分别按最优策略部署。`disaggregation_mode ∈ {PREFILL, DECODE}` 即在线，`NONE` 即离线。

核心组件：Router（双发请求）、Bootstrap Server（rank table 注册/查询）、KVTransferManager（ZMQ + RDMA/HCCL）、PD Scheduler（Prefill/Decode 专用调度器）。

请求路径：Client → Router → 并发双发到 Prefill/Decode 实例 → Prefill 算 KV 经 RDMA 直发 Decode → Decode 等 KV 到齐后完成 → HTTP response → Client。

## 框架对模型的接口契约

模型必须提供：`model.forward(input_ids, position_ids, forward_metadata, **kwargs)` → logits；`init_cache(device)` → KV Cache 构造；`load_weights(weights_iterator)` → 权重加载。

框架提供：通信域创建、Paged KV Cache、Packed Sequence 唯一布局、图编译、Profiler。

## 参考文档

- [[raw/static/model/cann-recipes-infer/docs/design/executor_design.md]]