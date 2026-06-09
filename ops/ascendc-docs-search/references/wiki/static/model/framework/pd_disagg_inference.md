---
title: PD 分离推理架构
ID: wiki_static_model_framework_pd_disagg_inference
tags: [pd-disaggregation, online-inference, prefill-decode, router, bootstrap, kv-transfer, rdma]
sources: ["raw/static/model/cann-recipes-infer/docs/design/online_inference_design.md lines 1-706"]
created: 2026-06-03
updated: 2026-06-03
---

# PD 分离推理架构

cann-recipes-infer 在线推理采用 Prefill-Decode（PD）分离部署：Prefill 计算密集（NPU 算力瓶颈）倾向 TP，Decode 访存密集（HBM 带宽瓶颈）倾向 DP，分离后各自按最优策略配置，Prefill 算完 KV 经 RDMA 直发 Decode。

## 核心术语

| 术语 | 含义 |
|------|------|
| 服务实例 | 一组并行 rank 构成的 Prefill/Decode 实例，有完整 TP×CP×DP×PP 拓扑 |
| 实例 Leader | `node_index==0` 的节点；Prefill leader 额外运行 Bootstrap server |
| bootstrap_room | 请求级唯一 ID，跨 PD 关联同一请求 |

## 进程结构

每节点由 `server.py main()` 拉起父进程，按 rank spawn N 个 worker 子进程（一卡一 worker）。父进程跑 FastAPI HTTP + DPDispatcher（ZMQ）；worker 跑 `OnlineInference` 推理循环。

| 角色 | 父进程 | Worker 子进程 |
|------|--------|---------------|
| Prefill leader | HTTP + DPDispatcher + Bootstrap server(daemon thread) | N × OnlineInference + KVTransferManager(sender) |
| Prefill follower | 仅 worker_mgr.wait | N × OnlineInference + KVTransferManager(sender) |
| Decode leader | HTTP + DPDispatcher | N × OnlineInference + KVTransferManager(receiver) |
| Router | create_router_app(uvicorn ROUTER_HTTP_PORT=8000) | 无 |

## 四大 PD 专用组件

| 组件 | 文件 | 部署 | 职责 |
|------|------|------|------|
| Router | `router.py` | Prefill node-0 独立进程 | 按 `bootstrap_room % N` 选实例并双发 |
| Bootstrap Server | `bootstrap.py` | Prefill leader 父进程 daemon 线程 | rank_table 注册/查询、`room→dp_rank` 路由 |
| KVTransferManager | `kv_transfer/` | 每个 worker 子进程 | ZMQ 控制面 + RDMA/HCCL 数据面 |
| PD Scheduler | `scheduler/{prefill,decode}.py` | 每个 worker 子进程 | Prefill 完成释放 KV；Decode 等 KV 到齐再计算 |

## 控制面：Bootstrap Server

监听 `0.0.0.0:BOOTSTRAP_PORT(18800)`，独立 uvicorn daemon 线程。

| HTTP 端点 | 调用方 | 作用 |
|-----------|--------|------|
| `PUT /bootstrap/register_rank` | Prefill rank（启动时） | 注册 rank_ip/port + 拓扑参数 |
| `GET /bootstrap/route` | Decode rank（首次拉拓扑） | 返回 rank_table + 集群视图 |
| `POST /bootstrap/register_dp_rank` | Prefill（per-request） | 写入 `room→dp_rank` |
| `POST /bootstrap/query_dp_ranks` | Decode（per-request） | 批量查 `room→dp_rank` |

`is_ready = len(rank_table) >= expected_count`；所有 prefill rank 注册后变为 True。

## 控制面：Router

`ROUTER_HTTP_PORT=8000`。按 `bootstrap_room % N` 选 Prefill/Decode 实例 leader；`asyncio.gather` 并发 POST；透传 Decode 200 响应给 Client；Prefill HTTP 响应被丢弃。连接异常时返回 503。

注入字段：`bootstrap_room / bootstrap_host / bootstrap_port / disagg_prefill_dp_rank`。

## 数据面：KVTransferManager

每个 worker 一个实例。ZMQ PULL 监听（bind `0.0.0.0`，advertise `local_ip`）；Prefill rank 启动时 `PUT /bootstrap/register_rank`（含 10 次重试）；Decode 端 `MetadataBufferPool` 在 NPU HBM 预分配 64B 槽，Prefill 经 RDMA 直写 metadata，Decode 轮询检测到达。

`PrefillServerInfo`（bootstrap `/route` 原始拓扑）与 `TargetRankMapping`（decode 本地推导的目标 rank 映射）两类数据并列管理。

## PD Scheduler

### PrefillDisaggScheduler

`add_request` → 建立 sender + 写 bootstrap `room→dp_rank`；`_schedule_prefill_batch` → 选 prefill batch（sender 已 bootstrap ready）；`_on_prefill_complete` → 构造 send_metadata + RDMA 直发 KV + 释放本地 KV。

### DecodeDisaggScheduler

`add_request` → `DecodePreallocQueue`；入场控制（`pop_preallocated`）：每个 pipeline 按 `num_reserved_decode_tokens` 预留 KV 空间；Retraction：尾部 OOM 按"最便宜受害者优先"驱逐（`min(output_ids_len, -prompt_tokens)`）。

### 队列

| 队列 | 作用 |
|------|------|
| `DecodePreallocQueue` | 等待 KV 到达：ensure_parallel_info + 入场控制 |
| `DecodeTransferQueue` | 轮询 MetadataBufferPool，metadata 到齐后请求入 running |

## 端到端请求流

Client → Router(注入bootstrap_room) → asyncio.gather 并发双发 Prefill/Decode → Prefill 算 KV + register_dp_rank → Decode init receiver + ZMQ PUSH metadata → Prefill sender.send(RDMA KV) → Decode 轮询 metadata 到齐 → Decode 循环采样 → HTTP 200 → Router 透传 → Client。

控制面/数据面分离：HTTP/ZMQ 承载拓扑和请求关联（控制面）；RDMA/HCCL 承载 KV 块传输（数据面）。

## 配置与启动

```bash
# Prefill 节点
bash executor/scripts/infer.sh --model <name> --mode online --pd_role prefill

# Decode 节点
bash executor/scripts/infer.sh --model <name> --mode online --pd_role decode
```

YAML 布局：`models/<MODEL>/config/<MODEL>_pd/prefill.yaml` + `decode.yaml`。`DisaggConfig` 由 `server.py` CLI 参数构造，YAML 不含该字段。

固定端口：`ROUTER_HTTP_PORT=8000`、`PREFILL_HTTP_PORT=8001`、`DECODE_HTTP_PORT=8100`、`BOOTSTRAP_PORT=18800`。

## 参考文档

- [[raw/static/model/cann-recipes-infer/docs/design/online_inference_design.md]]
- [[wiki/static/model/framework/executor_framework.md]]
- [[wiki/static/model/framework/paged_kv_cache.md]]