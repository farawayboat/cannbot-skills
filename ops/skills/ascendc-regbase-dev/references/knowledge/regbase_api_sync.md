<!-- @file: regbase_api_sync.md
     @topic: api, kernel, sync, multicore, ascend950
     @agents: implementer, compile_debugger
     @platform: ascend950 -->
# ascend950 同步与多核 API 参考

> 本文件覆盖 regbase 场景下的同步、事件和跨核接口。
> 典型触发条件：design.md 中出现多核同步、事件等待或核间协作。

## §1 PipeBarrier

- `PipeBarrier<PIPE_V>()`
- `PipeBarrier<PIPE_MTE2>()`
- `PipeBarrier<PIPE_MTE3>()`
- `PipeBarrier<PIPE_ALL>()`

用于等待向量、搬运或全部流水线完成。

## §2 HardEvent / SetFlag / WaitFlag

常见事件包括：

- `V_MTE2`
- `MTE2_V`
- `V_MTE3`
- `MTE3_V`
- `S_MTE2`
- `S_MTE3`
- `MTE1_M`
- `M_FIX`

使用方式保持一致：

1. 先通过 `GetTPipePtr()->FetchEventID(...)` 或 `AllocEventID(...)` 获取事件
2. 再配合 `SetFlag` / `WaitFlag`
3. 双缓冲场景按 `bufferIdx` 或 `& 0x1` 区分事件槽位

## §3 CrossCoreSetFlag / CrossCoreWaitFlag

在 AIC / AIV 协同或核间通知时使用。

## §4 本 team 约定

- 先确认是否真的需要跨核同步
- 先查 `regbase_api_reference.md`，再查本文件
- 如果实际需要的是 `ascend910b / membase` 兼容语义，回到 `ops/teams/ops-direct-invoke/workflows/development-guide.md` 查看默认直调路径约束，再结合 `/ascendc-api-best-practices` 核对同步 API 与使用边界；本 regbase skill 不提供 membase 细节真源
