---
title: AscendC ISASI底层指令与Cube分组管理
ID: wiki_static_ascendc_guide_api_isasi_cube
tags: [ascendc, api, isasi, cube, mmad, fixpipe, cuberesgroup, setflag, waitflag]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md lines 780-900"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC ISASI底层指令与Cube分组管理

ISASI（Instruction Set Architecture for Scalar/Vector/Cube）是 AscendC 的底层指令级接口，覆盖标量/矢量/矩阵/搬运/同步/缓存/系统/原子/调试全栈。Cube分组管理（CubeResGroupHandle）是分离模式下 AIC-AIV 协作的核心机制。

## 标量计算（ISASI）

| 接口 | 功能 |
|------|------|
| WriteGmByPassDCache | 不经DCache向GM写数据 |
| ReadGmByPassDCache | 不经DCache从GM读数据 |

## 矢量计算（ISASI）

| 接口 | 功能 |
|------|------|
| VectorPadding | 按datablock填充 |
| BilinearInterpolation | 双线性插值 |
| GetCmpMask/SetCmpMask | 比较/选择寄存器操作 |
| GetReduceRepeatSumSpr | 获取ReduceSum前n个结果 |
| GetReduceRepeatMaxMinSpr | 获取ReduceMax/Min结果 |
| ProposalConcat/Extract | Region Proposal合并/抽取 |
| RpSort16/MrgSort4/Sort32/MrgSort | 排序系列 |
| Gatherb/Scatter | 基于偏移收集/分散 |
| Prelu | 条件选择（src0>0写src0, 否写src0*src1） |
| Mull | 前count个数据相乘，溢出写入dst1 |
| AbsSub | src0-src1取绝对值 |
| FusedExpSub | e^(src0-src1) |
| MulsCast | 矢量*标量+CAST_ROUND转half |
| Truncate | 浮点数截断到整数 |
| Interleave/DeInterleave | 元素交织/解交织 |

## 数据搬运（ISASI）

| 接口 | 功能 |
|------|------|
| DataCopyPad | 非对齐数据搬运 |
| SetPadValue | 设置DataCopyPad填充数值 |

## 矩阵计算（ISASI）

| 接口 | 功能 |
|------|------|
| Mmad | 矩阵乘加（核心运算） |
| MmadWithSparse | 稀疏矩阵乘加 |
| SetHF32Mode/SetHF32TransMode | HF32模式设置 |
| SetMMRowMajor/SetMMColumnMajor | MMAD计算方向设置 |
| Fixpipe | 矩阵结果处理（量化+CO1→GM搬出） |
| SetFixPipeConfig/ClipRelu | 随路量化参数设置 |
| SetFixpipeNz2ndFlag | 随路NZ→ND格式转换 |
| SetFixpipePreQuantFlag | 随路量化scalar参数 |
| SetFixPipeAddr | 随路element-wise操作地址 |
| Fill | 初始化A1/A2/B1/B2为指定数值 |
| LoadData/LoadDataWithTranspose | 2D/3D数据加载 |
| LoadImageToLocal | 图像数据GM→A1/B1搬运+AIPP预处理 |
| LoadDataUnzip | GM数据解压+搬运 |
| LoadDataWithSparse | 稀疏权重搬运 |
| SetFmatrix/SetLoadDataBoundary/SetLoadDataRepeat/SetLoadDataPaddingValue | Load3D配置系列 |

## 同步控制（ISASI）

| 接口 | 功能 |
|------|------|
| SetFlag/WaitFlag | 核内流水线间同步 |
| PipeBarrier | 同流水线数据依赖同步 |
| DataSyncBarrier | 内存访问指令完成屏障 |
| CrossCoreSetFlag/CrossCoreWaitFlag | 分离模式AIC↔AIV同步 |
| Mutex/MutexID | 核内异步流水线锁机制（ID范围0-27） |
| AllocMutexID/ReleaseMutexID | 从框架获取/释放MutexID |

## 缓存/系统/原子/调试（ISASI）

- ICachePreLoad/GetICachePreloadStatus：ICache预加载
- GetProgramCounter/GetSubBlockNum/GetSubBlockIdx/GetSystemCycle：系统变量
- SetCtrlSpr/GetCtrlSpr/ResetCtrlSpr：CTRL寄存器操作
- SetAtomicMax/SetAtomicMin/SetStoreAtomicConfig：原子操作配置
- CheckLocalMemoryIA：UB读写行为监视

## Cube分组管理

| 接口 | 功能 |
|------|------|
| CubeResGroupHandle | 分离模式下AIC/AIV通讯+计算资源分组 |
| GroupBarrier | 同CubeResGroupHandle中两个AIV任务间同步 |
| KfcWorkspace | 通信空间描述符，管理不同CubeResGroupHandle的消息区划分 |

## 约束说明

- ISASI 接口大多为底层硬件指令级，高阶API（Matmul/Softmax等）已封装常用场景
- Mmad/Fixpipe 建议通过高阶API（Matmul）间接使用
- Mutex ID 范围 0-27
- 分离模式才能使用 Async/CrossCoreSetFlag/CubeResGroupHandle 等

## 与其他API的关系

- 队列/同步见 [[wiki/static/ascendc/guide/api/resource_queue.md]]、[[wiki/static/ascendc/guide/api/sync_control.md]]
- 矢量计算基础API见 [[wiki/static/ascendc/guide/api/vector_arithmetic_binary.md]] 系列
- 矩阵高阶API（Matmul）见 B39 批次
- 工具函数见 [[wiki/static/ascendc/guide/api/util_tiling.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/README.md]]