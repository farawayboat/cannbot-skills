<!-- @file: 910b_membase_api_sync.md
     @topic: api, kernel, sync, multicore, ascend910b
     @agents: implementer, compile_debugger
     @platform: ascend910b -->
# ascend910b 同步与多核 API 参考

> 本文件覆盖 membase 场景下的同步、事件和跨核接口。
> 典型触发条件：设计中出现流水线屏障、事件同步或多核协作。

## §1 PipeBarrier

- `PipeBarrier<PIPE_V>()`
- `PipeBarrier<PIPE_MTE2>()`
- `PipeBarrier<PIPE_MTE3>()`
- `PipeBarrier<PIPE_ALL>()`

## §2 HardEvent / SetFlag / WaitFlag

常见事件包括：

- `V_MTE2`, `MTE2_V`
- `V_MTE3`, `MTE3_V`
- `S_V`, `V_S`
- `MTE1_M`, `M_MTE1`
- `M_FIX`

使用方式：

1. `GetTPipePtr()->FetchEventID(...)`
2. `SetFlag<HardEvent>(...)`
3. `WaitFlag<HardEvent>(...)`

## §3 CrossCoreSetFlag / CrossCoreWaitFlag

用于 AIC / AIV 跨核同步。若设计中没有明确核间依赖，不要提前引入。

## §4 本 team 约定

- 先确认是否真需要同步，再选择 `PipeBarrier` 或 `HardEvent`
- 同步语义优先从 `910b_membase_api_reference.md` 和当前安装头文件验证
