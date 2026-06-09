---
title: AscendC 缓存处理与系统变量API
ID: wiki_static_ascendc_guide_api_cache_sysvar
tags: [ascendc, api, cache, sysvar, blockidx, datablocksize]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/DataCachePreload.md", "raw/static/ascendc/asc-devkit/docs/api/context/DataCacheCleanAndInvalid.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetBlockIdx.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetBlockNum.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetDataBlockSizeInBytes.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetArchVersion.md", "raw/static/ascendc/asc-devkit/docs/api/context/InitSocState.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 缓存处理与系统变量API

缓存处理API管理 Data Cache 预加载和一致性刷新；系统变量API获取核编号、核数、datablock大小、架构版本等运行时信息。

## 缓存处理（表7）

| 接口 | 功能 | 平台 |
|------|------|------|
| DataCachePreload | 从GM预加载数据到Data Cache | 950PR/DT, A3, A2 |
| DataCacheCleanAndInvalid | 刷新Cache保证一致性 | 全5平台 |

### DataCachePreload

```cpp
template <typename T> void DataCachePreload(const GlobalTensor<uint64_t>& src, const T cacheOffset);
```

- Scalar单元访问GM时经过Data Cache；DMA不经过Cache
- 预加载减少后续Scalar读取GM的延迟

### DataCacheCleanAndInvalid

```cpp
// GlobalTensor变体
template <typename T, CacheLine entireType, DcciDst dcciDst>
void DataCacheCleanAndInvalid(const GlobalTensor<T>& dst);

// LocalTensor变体
template <typename T, CacheLine entireType, DcciDst dcciDst>
void DataCacheCleanAndInvalid(const LocalTensor<T>& dst);
```

- **entireType**：SINGLE_CACHE_LINE（仅刷新传入地址的CacheLine，需64B对齐）/ ENTIRE_DATA_CACHE（刷新全Cache，性能差慎用）
- **dcciDst**：CACHELINE_OUT / CACHELINE_ATOMIC
- 用于 Scalar 读写 GM 前刷新 Cache 保证一致性

## 系统变量（表8）

| 接口 | 原型 | 返回值 | 平台 |
|------|------|--------|------|
| GetBlockNum | `int64_t GetBlockNum()` | 当前任务核数 | 全5平台 |
| GetBlockIdx | `int64_t GetBlockIdx()` | 当前核index [0, NumBlocks-1] | 全5平台 |
| GetDataBlockSizeInBytes | `constexpr int16_t GetDataBlockSizeInBytes()` | datablock大小(byte) | 全5平台 |
| GetArchVersion | `void GetArchVersion(uint32_t& coreVersion)` | 架构版本号(A2/A3=220) | 950PR/DT, A3, A2 |
| InitSocState | — | 初始化AI Core全局状态 | 静态Tensor编程必须 |

### 常见用法

```cpp
int64_t totalBlocks = GetBlockNum();
int64_t myBlock = GetBlockIdx();
int16_t blockBytes = GetDataBlockSizeInBytes();
uint32_t archVer;
GetArchVersion(archVer);  // A2/A3 → 220
```

- GetBlockNum/GetBlockIdx 用于多核逻辑和偏移量计算
- GetDataBlockSizeInBytes 用于计算矢量指令 repeatTime/stride
- InitSocState 在静态Tensor编程场景必须于Kernel入口调用（恢复原子累加状态、Mask模式等）

## 约束说明

- DataCacheCleanAndInvalid SINGLE_CACHE_LINE 需地址 64B 对齐
- ENTIRE_DATA_CACHE 性能开销大，慎用
- InitSocState 仅在静态Tensor编程场景必须调用

## 与其他API的关系

- 同步控制见 [[wiki/static/ascendc/guide/api/sync_control.md]]
- 原子操作见 [[wiki/static/ascendc/guide/api/atomic_debug.md]]
- 数据搬运见 [[wiki/static/ascendc/guide/api/data_copy.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/DataCachePreload.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/DataCacheCleanAndInvalid.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetBlockIdx.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetBlockNum.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetDataBlockSizeInBytes.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetArchVersion.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/InitSocState.md]]