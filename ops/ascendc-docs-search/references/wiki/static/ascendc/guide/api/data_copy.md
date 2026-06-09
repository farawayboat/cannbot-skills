---
title: AscendC 数据搬运API
ID: wiki_static_ascendc_guide_api_data_copy
tags: [ascendc, api, datacopy, copy, memory-transfer]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md lines 474-494", "raw/static/ascendc/asc-devkit/docs/api/context/DataCopy简介.md lines 1-99", "raw/static/ascendc/asc-devkit/docs/api/context/Copy.md lines 1-60", "raw/static/ascendc/asc-devkit/docs/api/context/DataCopy.md lines 1-20"]
created: 2026-06-02
updated: 2026-06-02
---

# AscendC 数据搬运API

数据搬运是 AscendC 编程的核心操作，实现数据在不同层级存储间的移动。主要提供 DataCopy 和 Copy 两大接口。

## DataCopy — 全功能数据搬运

DataCopy 系列接口提供全面的数据搬运功能，支持 Local Memory 与 Global Memory 之间、以及 Local Memory 内部的数据搬运，并可在搬运过程中实现随路格式转换和量化激活。

### 搬运功能与通路支持

| 功能 | 描述 | Local→Global | Global→Local | Local→Local |
|------|------|:---:|:---:|:---:|
| **基础数据搬运** | 数据传输保持原始格式不变，支持连续和非连续搬运 | √ | √ | √ |
| **增强数据搬运** | 增加CO1→CO2通路的随路计算 | √ | √ | √ |
| **切片数据搬运** | 提取多维Tensor子集搬运 | √ | √ | × |
| **随路转换ND2NZ** | 搬运时 ND→NZ 格式转换 | × | √ | √ |
| **随路转换NZ2ND** | 搬运时 NZ→ND 格式转换 | √ | × | × |
| **随路转换DN2NZ(ISASI)** | 搬运时 DN→NZ 格式转换 | × | √ | √ |
| **随路量化激活搬运** | 搬运中进行量化和 Relu 激活，支持 NZ→ND 格式转换 | √ | √ | × |
| **多维数据搬运(ISASI)** | 多维数据搬运能力 | √ | √ | × |

## Copy — Local Memory 内部搬运

Copy 接口用于 VECIN、VECCALC、VECOUT 之间的搬运指令，支持 mask 操作和 DataBlock 间隔操作。

**函数原型**：

```cpp
// tensor 前 n 个数据搬运
template <typename T, bool isSetMask = true>
__aicore__ inline void Copy(const LocalTensor<T>& dst, const LocalTensor<T>& src, const uint32_t count);

// mask 逐bit模式 - 高维切分计算
template <typename T, bool isSetMask = true>
__aicore__ inline void Copy(const LocalTensor<T>& dst, const LocalTensor<T>& src,
    const uint64_t mask[], const uint8_t repeatTime, const CopyRepeatParams& repeatParams);
```

**产品支持**：Ascend 950PR/950DT、Atlas A3 训练/推理系列、Atlas A2 训练/推理系列、Kirin X90、Kirin 9030

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/README.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/DataCopy简介.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/DataCopy.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/Copy.md]]