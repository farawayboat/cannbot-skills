---
title: AscendC 高阶矩阵计算与通信API
ID: wiki_static_ascendc_guide_api_high_compute
tags: [ascendc, api, matmul, hccl, conv3d, philoxrandom]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Matmul-Kernel侧接口.md", "raw/static/ascendc/asc-devkit/docs/api/context/HCCL通信类.md", "raw/static/ascendc/asc-devkit/docs/api/context/Conv3D.md", "raw/static/ascendc/asc-devkit/docs/api/context/Conv3DBackpropInput.md", "raw/static/ascendc/asc-devkit/docs/api/context/Conv3DBackpropFilter.md", "raw/static/ascendc/asc-devkit/docs/api/context/PhiloxRandom.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 高阶矩阵计算与通信API

矩阵计算与通信API是 AscendC 的核心计算组件：**Matmul** 是矩阵乘法引擎，**HCCL** 提供集合通信能力，**Conv3D** 是3D卷积运算，**PhiloxRandom** 是随机数生成器。

## API 总览

| 接口 | 运算 | 计算单元 |
|------|------|----------|
| Matmul | 矩阵乘法 C=A×B | Cube（AIC） |
| HCCL通信类 | 集合通信 | 多核协同 |
| Conv3D | 3D卷积正向 | Cube（AIC） |
| Conv3DBackpropInput | 卷积反向（特征矩阵） | Cube（AIC） |
| Conv3DBackpropFilter | 卷积反向（权重） | Cube（AIC） |
| PhiloxRandom | 随机数生成 | Vector（AIV） |

## Matmul

矩阵乘法是 AI Core Cube 计算单元的核心功能：

```cpp
// Matmul 使用流程
matmulObj.SetTensorA(aTensor);   // 设置左矩阵A
matmulObj.SetTensorB(bTensor);   // 设置右矩阵B
matmulObj.Iterate();              // 执行矩阵乘法迭代
matmulObj.GetTensorC(cTensor);   // 获取结果C
matmulObj.End();                  // 结束Matmul
```

- Matmul 是一个**类对象**，需先构造再使用
- 支持多种数据类型组合：half×half→float、float×float→float 等
- 支持 batch 多矩阵乘法（BatchMatmul）
- 支持 NZ/ND 等多种排布格式
- 临时空间通过 `BatchMatmulGetTmpBufSize` 计算

### Matmul 数据类型

| A类型 | B类型 | C类型 | 偏移类型 |
|-------|-------|-------|----------|
| half | half | float | float |
| float | float | float | float |
| int8_t | int8_t | int32_t | int32_t |
| bfloat16_t | bfloat16_t | float | float |

## HCCL 通信类

HCCL（Huawei Collective Communication Library）在 AI Core 侧编排集合通信任务：

- **AllReduce**：所有核累加/取最大等后广播
- **AllGather**：所有核数据收集
- **ReduceScatter**：归约后分散
- **Broadcast**：一个核数据广播到所有核
- **AlltoAll/AlltoAllv**：全互联通信

> HCCL 通信需配合框架侧 HCCL 原语使用，AI Core 侧负责编排通信任务。

## Conv3D 系列

3D卷积用于视频、医学影像等时空数据处理：

```cpp
// Conv3D 正向
void Conv3D(dstTensor, featureMapTensor, filterTensor, sharedTmpBuffer, params);

// Conv3D 反向（特征矩阵）
void Conv3DBackpropInput(dstTensor, gradTensor, filterTensor, sharedTmpBuffer, params);

// Conv3D 反向（权重）
void Conv3DBackpropFilter(dstTensor, gradTensor, featureMapTensor, sharedTmpBuffer, params);
```

- Conv3D：正向3D卷积计算
- Conv3DBackpropInput：求解特征矩阵反向传播误差
- Conv3DBackpropFilter：求解权重反向传播误差
- 需设置 Load3D 相关参数（fmatrix、boundary 等）

## PhiloxRandom

基于 Philox 算法的随机数生成器：

```cpp
template <typename T>
void PhiloxRandom(dstTensor, seed, count, sharedTmpBuffer);
```

- 给定随机数种子（seed），生成指定数量的随机数
- 输出类型：float/half
- 适用于 DropOut 等需要随机掩码的场景

## 约束说明

- **Matmul**：需在 Cube 计算单元上执行，与 Vector 计算异步
- **HCCL**：需要系统 workspace，调用前需 SetSysWorkSpace
- **Conv3D**：需配置 Load3D 参数和 fmatrix 描述
- **PhiloxRandom**：seed 为编译期常量
- 所有接口 LocalTensor 起始地址 **32字节对齐**

## 与其他API的关系

- 基础 MMAD/Fixpipe 见 [[wiki/static/ascendc/guide/api/isasi_cube.md]]
- SoftMax/Flash 见 [[wiki/static/ascendc/guide/api/high_softmax.md]]
- 激活函数见 [[wiki/static/ascendc/guide/api/high_activation.md]]
- 数据搬运见 [[wiki/static/ascendc/guide/api/data_copy.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Matmul-Kernel侧接口.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/HCCL通信类.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Conv3D.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Conv3DBackpropInput.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Conv3DBackpropFilter.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/PhiloxRandom.md]]