---
title: AscendC API开发流程与Axpy实战
ID: wiki_static_ascendc_guide_engineering_api_development_workflow
tags: [ascendc, engineering, development, axpy, workflow, kernel, tiling]
sources: ["raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md lines 17-48,290-358", "raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md lines 22-68,103-270", "raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md lines 246-284"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC API开发流程与Axpy实战

本文以 Axpy（dst = src × scalar + dst）为例，对比三类API的开发流程，展示从需求分析到接口设计、实现、测试的完整端到端过程。

## 三类API开发流程对比

| 步骤 | 基础API | 高阶API | C API |
|------|---------|---------|-------|
| **需求分析** | 明确功能+数据类型+硬件支持 | 确定算法功能+临时空间需求 | 明确功能+三种调用模式 |
| **接口设计** | LocalTensor双层接口 | Kernel侧+Tiling侧双接口 | 指针式三种数据流模式 |
| **实现开发** | 3层架构(声明→Impl→封装) | 对外接口→内部Impl→Tiling Impl | 指令封装+参数转换 |
| **测试验证** | gTest UT | gTest UT+单算子测试 | gTest+MockCPP |
| **文档编写** | API文档+示例 | API文档+Tiling文档 | API文档+约束说明 |

## 高阶API Axpy 完整开发实战

### 1. 设计API

Axpy 算法公式：`dst_i = src_i × scalar + dst_i`

**Kernel侧接口分析**：
- 输入：srcTensor（源操作数）、scalarValue（标量）
- 输出：dstTensor（目的操作数）
- 参数：calCount（参与计算的元素个数）
- 临时空间：sharedTmpBuffer（中间计算结果存储）
- 模板参数：T（目的类型）、U（源类型）、isReuseSource（预留）

```cpp
template <typename T, typename U, bool isReuseSource = false>
__aicore__ inline void Axpy(const LocalTensor<T>& dstTensor,
    const LocalTensor<U>& srcTensor, const U scalarValue,
    const LocalTensor<uint8_t>& sharedTmpBuffer, const uint32_t calCount);
```

**Tiling侧接口分析**：需计算临时空间 maxValue/minValue：

```cpp
void GetAxpyMaxMinTmpSize(const ge::Shape& srcShape,
    const uint32_t typeSize, const bool isReuseSource,
    uint32_t& maxValue, uint32_t& minValue);
```

### 2. 编写对外接口

- Kernel侧：在 `include/adv_api/math/axpy.h` 中编写接口，内部调用 `AxpyImpl`
- Tiling侧：在 `include/adv_api/math/axpy_tiling.h` 中声明 Tiling 函数
- 总入口：在 `kernel_api.h` 和 `tiling_api.h` 中引入头文件

### 3. 编写内部实现

**Kernel侧实现策略**：

- float类型：直接调用基础API Axpy（无需临时空间）
- half类型：调用 `AxpySub`，通过 Cast+Muls+Add 组合提升精度

**分块计算流程**：
```
stackSize = Align32(tmpBufferSize / 2)  // half时减半
round = calCount / stackSize
tail = calCount % stackSize
→ 循环处理整块 → 尾块用SetMaskCount模式处理
```

**half精度AxpyIntrinsicsImpl实现**：Cast(src→float) → Cast(dst→float) → Muls → Add → Cast(float→half)，每个步骤间插入 `PipeBarrier<PIPE_V>()`。

### 4. Tiling侧实现

临时空间推导的关键常量：

| 常量 | 值 | 说明 |
|------|---|------|
| `AXPY_HALF_CALC_PROC` | 4 | half时临时变量倍数 |
| `AXPY_FLOAT_CALC_PROC` | 1 | float时临时变量倍数 |
| `AXPY_ONE_REPEAT_BYTE_SIZE` | 256 | 单次Repeat处理字节 |

**MaxValue公式**：
```
MaxValue = max(inputSize × typeSize, 256) × calcProc
```

**MinValue公式**：
```
MinValue = 256 × calcProc
```

实现完成后在 `CMakeLists.txt` 的 `add_library(tiling_api STATIC ...)` 中注册文件。

## 基础API Axpy 开发

基础API使用 LocalTensor 前n个数据计算接口：

```cpp
template <typename T, typename U>
__aicore__ inline void Axpy(const LocalTensor<T>& dst,
    const LocalTensor<U>& src, const U scalar, const int32_t& count);
```

遵循三层架构：接口声明 → Impl实现 → 接口封装（`dst.GetPtr()` 转换）。

## C API asc_axpy 开发

C API提供三种调用模式：

```cpp
// 模式1：前n个数据计算
asc_axpy(__ubuf__ half* dst, __ubuf__ half* src, half scalar, uint32_t count);

// 模式2：高维切分计算
asc_axpy(__ubuf__ half* dst, __ubuf__ half* src, half value, uint8_t repeat,
    uint16_t dst_bs, uint16_t src_bs, uint16_t dst_rs, uint16_t src_rs);

// 模式3：同步计算
asc_axpy_sync(__ubuf__ half* dst, __ubuf__ half* src, half scalar, uint32_t count);
```

## 与其他页面的关系

- 工程结构详见 [[wiki/static/ascendc/guide/engineering/project_structure.md]]
- Tiling策略详见 [[wiki/static/ascendc/guide/concepts/tiling_and_dataflow.md]]
- 测试规范详见 [[wiki/static/ascendc/guide/engineering/testing_and_code_style.md]]
- 基础数据结构详见 [[wiki/static/ascendc/guide/concepts/basic_data_structures.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md]]