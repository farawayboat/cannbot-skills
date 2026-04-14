<!-- @file: 910b_membase_api_reference.md
     @topic: api, kernel, membase, ascend910b
     @agents: implementer, compile_debugger
     @platform: ascend910b -->
# ascend910b membase Kernel API Reference

> 本文件覆盖 ascend910b（及兼容的 membase 场景）Kernel 侧 API。
> 消费者：implementer（ascend910b 算子）、compile_debugger
> 触发条件：`ascend910b` + `membase`

> **⚠ 范式隔离警告**
>
> 本文件描述的是 **membase（LocalTensor / TPipe）** 接口，与 regbase（MicroAPI / RegTensor）是**完全不同的编程范式**。
> `ascend950` 默认走 regbase，不要把这里的 `LocalTensor`、`TQue`、`DataCopyPad` 习惯直接搬过去。

## §1 Kernel 基础

- `extern "C" __global__ __aicore__ void ...`
- `REGISTER_TILING_DEFAULT`
- `GET_TILING_DATA`
- `TILING_KEY_IS`
- `KERNEL_TASK_TYPE_DEFAULT`

## §2 内存管理：TPipe / TQue / TBuf

- `TPipe`
- `TQue<QuePosition, DEPTH>`
- `TBuf<QuePosition>`
- `LocalTensor<T>`
- `pipe.InitBuffer(...)`
- `AllocTensor`, `EnQue`, `DeQue`, `FreeTensor`

推荐使用：

- 输入 / 输出走 `TQue`
- 临时中间态走 `TBuf`
- CopyIn / Compute / CopyOut 保持清晰生命周期

## §3 数据搬运

- `DataCopy`
- `DataCopyPad`
- `DataCopyCustom`
- `DataCopyGather`
- `DataCopyScatter`
- `DataCopyUnAlignPre`
- `DataCopyUnAlign`
- `DataCopyUnAlignPost`

## §4 Tensor 级向量计算

常见条目：

- `Abs`, `Add`, `Sub`, `Mul`, `Div`
- `Adds`, `Muls`
- `Cast`
- `Compare`
- `Select`

## §5 归约与同步

- `ReduceMax`, `ReduceMin`, `ReduceSum`
- `WholeReduceSum`
- `PipeBarrier`
- `SetFlag`, `WaitFlag`
- `CrossCoreSetFlag`, `CrossCoreWaitFlag`

## §6 本 team 约定

- `ascend910b / membase` 保留支持，但不作为默认路径
- 开发前先读 `910b_membase_api_whitelist.md`
- 再读本文件确认签名与用法
- 精度问题统一对照 `operator_precision_guide.md`
