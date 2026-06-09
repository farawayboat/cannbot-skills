---
title: AscendC 工具函数与Tiling接口
ID: wiki_static_ascendc_guide_api_util_tiling
tags: [ascendc, api, util, tiling, async, numericlimits, gettaskratio]
sources: ["raw/static/ascendc/asc-devkit/docs/api/context/Async.md", "raw/static/ascendc/asc-devkit/docs/api/context/NumericLimits.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetTaskRatio.md", "raw/static/ascendc/asc-devkit/docs/api/context/GetUBSizeInBytes.md", "raw/static/ascendc/asc-devkit/docs/api/context/GET_TILING_DATA.md", "raw/static/ascendc/asc-devkit/docs/api/README.md lines 720-780"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 工具函数与Tiling接口

工具函数提供异步执行引擎、数据类型属性查询、运行时信息获取；Tiling接口是算子参数分块机制的核心，用于 Kernel 侧获取和注册 Tiling 参数。

## 工具函数（表11）

| 接口 | 功能 | 平台 |
|------|------|------|
| Async | 分离模式下AIC/AIV分支执行 | 950PR/DT, A3, A2 |
| NumericLimits | 查询数据类型极值属性 | 全平台 |
| GetTaskRatio | 获取Cube/Vector配比 | 全5平台 |
| GetUBSizeInBytes | 获取UB空间大小(byte) | 仅950PR/DT |
| GetRuntimeUBSize | 获取运行时UB空间大小 | — |

### Async

```cpp
template <EngineType engine, auto funPtr, class... Args>
void Async(Args... args);
```

- engine: AIC=1, AIV=2
- 在分离模式下根据引擎类型执行特定函数，避免 ASCEND_IS_AIV/ASCEND_IS_AIC 硬编码

### NumericLimits

提供各数据类型的属性查询（子API：Max/Lowest/Min/Infinity/NegativeInfinity/QuietNaN/SignalingNaN/DeNormMin）

```cpp
// 示例
float maxVal = NumericLimits<float>::Max();
float minVal = NumericLimits<float>::Min();
```

### GetTaskRatio

```cpp
int64_t GetTaskRatio();
```

- 分离模式：返回Cube/Vector配比；KERNEL_TYPE_MIX_AIC_1_2下AIV=2, AIC=1
- 耦合模式：固定返回1

## Kernel Tiling（表12）

### 获取Tiling参数

| 接口 | 功能 |
|------|------|
| GET_TILING_DATA(tiling_data, tiling_arg) | 获取tiling信息填入默认注册的TilingData结构体 |
| GET_TILING_DATA_WITH_STRUCT(tiling_data, struct_name, tiling_arg) | 指定结构体名称获取tiling信息 |
| GET_TILING_DATA_MEMBER | 获取tiling结构体的成员变量 |
| TILING_KEY_IS | 判断当前tiling_key是否等于某个key |

### 注册TilingData结构体

| 接口 | 功能 |
|------|------|
| REGISTER_TILING_DEFAULT | kernel侧注册默认TilingData结构体 |
| REGISTER_TILING_FOR_TILINGKEY | 注册与TilingKey匹配的TilingData结构体 |
| REGISTER_NONE_TILING | 告知框架使用未注册的标准C++语法定义TilingData |

### 设置Kernel运行类型

| 接口 | 功能 |
|------|------|
| KERNEL_TASK_TYPE_DEFAULT | 设置全局默认kernel type（对所有tiling key生效） |
| KERNEL_TASK_TYPE | 设置具体tiling key对应的kernel type（AIC_ONLY/AIV_ONLY/MIX等） |

## 约束说明

- Async 仅分离模式有意义，耦合模式下 engine 参数不生效
- GetUBSizeInBytes 仅 950PR/DT 支持
- GET_TILING_DATA 是宏接口，编译期展开
- TilingData 结构体必须先注册后使用

## 与其他API的关系

- 系统变量见 [[wiki/static/ascendc/guide/api/cache_sysvar.md]]
- 调试接口见 [[wiki/static/ascendc/guide/api/atomic_debug.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/api/context/Async.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/NumericLimits.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetTaskRatio.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GetUBSizeInBytes.md]]
- [[raw/static/ascendc/asc-devkit/docs/api/context/GET_TILING_DATA.md]]