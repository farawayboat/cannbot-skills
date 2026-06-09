---
title: AscendC 基础API数据变换与收集
ID: wiki_static_ascendc_guide_api_vector_data_transform
tags: [ascendc, api, transpose, transdata, gather, format-conversion, nd2nz, 5hd]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Transpose.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/TransDataTo5HD.md lines 1-200", "raw/static/ascendc/asc-devkit/docs/api/context/Gather.md lines 1-200"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 基础API数据变换与收集

本文汇总 AscendC 基础API中 3 个数据变换与收集接口：Transpose（矩阵转置）、TransDataTo5HD（格式转换）、Gather（按偏移收集）。

## Transpose — 矩阵转置

16×16 二维矩阵数据块转置，支持 NCHW↔NHWC 格式转换。

**两种函数原型**：
1. 普通转置：`void Transpose(LocalTensor<T>& dst, LocalTensor<T>& src, const TransposeParams& params)` — 16×16块转置
2. 增强转置：`void Transpose(LocalTensor<T>& dst, LocalTensor<T>& src, const TransposeParamsExt& params)` — 支持更灵活的配置

**TransposeParams 结构体**：
- 支持 3 种转置模式：`TRANSPOSE_ND2ND_B16`、`TRANSPOSE_NCHW2NHWC`、`TRANSPOSE_NHWC2NCHW`

**支持的数据类型**：half/float/int16/int32/bfloat16（按芯片型号不同）

**关键约束**：
- src/dst 必须32字节对齐
- 单次转置大小固定为16×16块（256元素）
- 需要sharedTmpBuffer（通过GetTransposeMaxMinTmpSize计算）

## TransDataTo5HD — NCHW→5HD格式转换

将 NCHW 格式数据转换为 NC1HWC0（5HD）格式，或反向转换。这是 Cube 计算单元要求的数据布局。

**8条转换规则**（以16/32/64bit粒度）：
- 每条规则由 `dst_stride` 和 `src_stride` 两个参数控制
- 转换粒度：`TRANSDATA_16BIT`/`TRANSDATA_32BIT`/`TRANSDATA_64BIT`

**函数原型**：
```c++
void TransDataTo5HD(LocalTensor<DST_T>& dst, LocalTensor<SRC_T>& src, const TransDataParams& params)
```

**支持的数据类型**：half→half、float→float、int16→int16、half→float（按芯片型号）

**关键约束**：
- 需要 sharedTmpBuffer（通过GetTransDataTo5HDMaxMinTmpSize计算）
- ND→NZ 转换时 dst 维度扩展为 5 维
- 反向（NZ→ND）时 src 维度为 5 维

## Gather — 按偏移收集

按偏移量从 src 中收集指定元素到 dst，每个 repeat 收集一个元素。

**函数原型**：
```c++
void Gather(LocalTensor<DST_T>& dst, LocalTensor<SRC_T>& src, LocalTensor<int32_t>& index, const GatherParams& params)
```

**两种模式**：
1. offset模式：index存储元素偏移量
2. datablock模式：index存储DataBlock偏移量（`GatherMaskParams`）

**支持的数据类型**：half/float/int8/int16/int32/bfloat16

**关键约束**：
- index类型为int32_t
- offset值需在合法范围内（不超过src长度）
- 需sharedTmpBuffer

## 格式转换对比

| 接口 | 输入格式 | 输出格式 | 用途 |
|---|---|---|---|
| Transpose(ND2ND) | ND | ND(转置) | 矩阵行列互换 |
| Transpose(NCHW→NHWC) | NCHW | NHWC | 推理框架适配 |
| TransDataTo5HD(ND→NZ) | ND | NC1HWC0 | Cube计算输入 |
| TransDataTo5HD(NZ→ND) | NC1HWC0 | ND | Vector计算输入 |

## 与其他API的关系

- 数据搬运：[[wiki/static/ascendc/guide/api/data_copy.md]]
- 精度转换：[[wiki/static/ascendc/guide/api/vector_cast.md]]
- C API格式转换：[[wiki/static/ascendc/guide/api/c_api_vector_compute_mask_sort_dequant_format.md]]
- 高阶API变换：[[wiki/static/ascendc/guide/api/high_transform.md]]
- Matmul（依赖5HD格式）：[[wiki/static/ascendc/guide/api/high_compute.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Transpose.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/TransDataTo5HD.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Gather.md]]