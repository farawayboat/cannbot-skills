<!-- @file: 950_regbase_api_whitelist.md
     @topic: api, whitelist, hallucination, validation
     @agents: implementer, validator
     @platform: ascend950 -->
# Ascend C API 白名单 - ascend950 regbase 专用

本文件是 `ascend950 / regbase` 算子开发时的首查清单。生成代码前，只能优先使用这里列出的 API。

## §A 基础计算 API

常用条目：

- 一元：`Abs`, `Exp`, `Relu`, `Sqrt`, `Reciprocal`
- 二元：`Add`, `Sub`, `Mul`, `Div`, `Max`, `Min`
- 标量：`Adds`, `Muls`
- 比较与选择：`Compare`, `Select`
- 类型转换：`Cast`, `Pack`, `UnPack`
- 归约：`ReduceSum`, `WholeReduceSum`, `BlockReduceSum`
- 填充与索引：`Duplicate`, `Arange`, `CreateVecIndex`
- 交错 / 分离：`Interleave`, `DeInterleave`

## §B 数据传输与同步

- `LoadDist`
- `StoreDist`
- `DataCopy<T>`
- `DataCopyGather`
- `DataCopyUnAlignPre`
- `DataCopyUnAlign`
- `DataCopyUnAlignPost`
- `PipeBarrier`
- `SetFlag`
- `WaitFlag`
- `CrossCoreSetFlag`
- `CrossCoreWaitFlag`

## §C 设计提醒

- 先确认 API 在白名单里，再查 `950_regbase_api_reference.md`
- regbase 不使用 membase 的 `LocalTensor` / `TQue` 范式
- 如果需要 `DataCopyPad`、`TPipe`、`TQue` 这类 membase 语义，请切换到 `910b_membase_api_reference.md`
