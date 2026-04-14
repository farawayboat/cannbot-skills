<!-- @file: 910b_membase_api_whitelist.md
     @topic: api, whitelist, hallucination, validation
     @agents: implementer, validator
     @platform: ascend910b -->
# Ascend C API 白名单 — ascend910b membase 专用

本文件是 `ascend910b / membase` 算子开发的首查白名单。未列入本文件的 API 不应默认使用。

## §A 基础计算

- `Abs`, `Add`, `Adds`, `Sub`, `Subs`, `Mul`, `Muls`
- `Div`, `Divs`, `Max`, `Min`
- `Compare`, `Select`
- `Cast`, `Duplicate`, `Arange`
- `ReduceMax`, `ReduceMin`, `ReduceSum`, `WholeReduceSum`

## §B 内存管理与同步

- `DataCopy`
- `DataCopyPad`
- `DataCopyCustom`
- `DataCopyGather`
- `DataCopyScatter`
- `DataCopyUnAlignPre`
- `DataCopyUnAlign`
- `DataCopyUnAlignPost`
- `TPipe`
- `TQue`
- `TBuf`
- `PipeBarrier`
- `SetFlag`
- `WaitFlag`
- `CrossCoreSetFlag`
- `CrossCoreWaitFlag`
- `SyncAll`

## §C 设计提醒

- membase 以 `LocalTensor` 和队列生命周期为中心
- regbase 的 MicroAPI / RegTensor 规则不要直接套用到这里
- 如果设计里出现 regbase 专有约束，回看 `950_regbase_api_reference.md`
