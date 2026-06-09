---
title: AscendC 测试验证与代码规范
ID: wiki_static_ascendc_guide_engineering_testing_and_code_style
tags: [ascendc, engineering, testing, code-style, naming, error-handling, gtest, mockcpp]
sources: ["raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md lines 360-458", "raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md lines 293-432", "raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md lines 286-413", "raw/static/ascendc/asc-devkit/docs/quick_start.md lines 196-250"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC 测试验证与代码规范

本文梳理三类API的测试框架、UT编码规范、命名规范、代码风格和错误处理约定。

## 测试框架

| API类别 | 测试框架 | 测试目标 |
|---------|---------|---------|
| 基础API | gTest | 编译验证 + 功能/边界/数据类型测试 |
| 高阶API | gTest | 编译验证 + UT + 单算子测试 |
| C API | gTest + MockCPP | 指令映射验证(Mock) + 功能验证 |

## UT测试编码

### Kernel侧UT结构

1. **引入头文件**：`gtest/gtest.h` + `kernel_operator.h`
2. **实现算子**：初始化TPipe/TQue → DataCopy(GM→UB) → 调用API → DataCopy(UB→GM) → FreeTensor
3. **编写测试代码**：定义参数结构体 → 测试类(`WithParamInterface`) → `INSTANTIATE_TEST_CASE_P` → `TEST_P`

高阶API UT典型编码模式：
```cpp
TPipe tpipe;
TQue<TPosition::VECIN, 1> vecInQue, vecOutQue, vecTmpQue;
tpipe.InitBuffer(vecInQue, 1, dataSize * sizeof(U));
// ... AllocTensor → DataCopy → 调用API → DataCopy → FreeTensor
```

### Tiling侧UT

统一在 `tests/api/adv_api/tiling/test_tiling.cpp` 中添加：
```cpp
TEST_F(TestTiling, TestAxpyTiling) {
    uint32_t maxVal, minVal;
    GetAxpyMaxMinTmpSize(ge::Shape({256}), 2, false, maxVal, minVal);
    EXPECT_EQ(maxVal, 256 * 4 * 2);
    EXPECT_EQ(minVal, 256 * 4);
}
```

### 测试类型

| 类型 | 目标 | 内容 |
|------|------|------|
| 功能测试 | 正确性 | 验证计算结果 |
| 边界测试 | 极端值 | count=0/1/256/257, NaN/Inf |
| 数据类型测试 | 类型兼容 | half/float/int16/int32组合 |
| Mock测试 | 指令映射 | C API是否正确调用底层指令 |

### UT执行

```bash
bash build.sh -t                    # 全量UT
bash build.sh --adv_test            # 高阶API UT
bash build.sh --basic_test_one      # 基础API Part1
```

过滤单用例：在 `main_global.cpp` 中 `::testing::GTEST_FLAG(filter) = "*Axpy*"`，修改 `build.sh` 指定 target。

## 单算子测试

完成API编码后，编译安装 → 创建简易自定义算子工程 → 调用API测试功能。

## 命名规范

### 基础API（C++风格）

- 函数名：大驼峰，首字母大写 → `Add`, `Relu`, `Axpy`
- 参数名：小驼峰 → `dstTensor`, `elementCount`
- 宏定义：全大写+下划线 → `ASCENDC_ASSERT`
- 类型名：大驼峰 → `BinaryRepeatParams`, `LocalTensor`

### C API（C风格）

- 函数名：小写+下划线 → `asc_add`, `asc_axpy`
- 参数名：小驼峰或下划线 → `dstTensor`, `element_count`
- 宏定义：全大写+下划线 → `ASC_CAPI_MAX_COUNT`
- 类型名：大驼峰 → `AscUnaryConfig`

## 代码风格

通用约定：
- 缩进：4空格
- 大括号：K&R风格
- 空格：操作符前后空格
- 注释：Doxygen风格（`@brief`, `@param`）

## 错误处理

### 基础API（编译期+运行期）

```cpp
// static_assert — 编译期类型检查
static_assert(SupportType<T, half, float, int16_t, int32_t>(),
              "Unsupported data type");

// ASCENDC_ASSERT — Debug模式运行期检查
ASCENDC_ASSERT(count > 0, "count must be positive");
ASCENDC_ASSERT(dst != nullptr, "dst cannot be nullptr");

// 架构检查 — 编译期
#if __NPU_ARCH__ != 2201 && __NPU_ARCH__ != 3510
    #error "Unsupported NPU architecture"
#endif
```

### C API（增加地址对齐+范围检查）

```cpp
ASCENDC_ASSERT((reinterpret_cast<uintptr_t>(dst) % 32) == 0,
               "dst must be 32-byte aligned");
ASCENDC_ASSERT(count <= ASC_CAPI_MAX_COUNT,
               "count exceeds maximum supported value");
```

### 宏保护

```cpp
#ifndef INCLUDE_C_API_VECTOR_COMPUTE_VECTOR_COMPUTE_H
#define INCLUDE_C_API_VECTOR_COMPUTE_VECTOR_COMPUTE_H
// 条件编译: __NPU_ARCH__ == 2201 / 3510
#endif
```

## 第三方测试依赖

| 软件 | 版本 | 用途 |
|------|------|------|
| googletest | 1.14.0 | gTest框架 |
| boost | 1.87.0 | 辅助库 |
| mockcpp | 2.7 | C API Mock框架 |

## 与其他页面的关系

- 工程结构详见 [[wiki/static/ascendc/guide/engineering/project_structure.md]]
- 开发流程详见 [[wiki/static/ascendc/guide/engineering/api_development_workflow.md]]
- 调试接口详见 [[wiki/static/ascendc/guide/api/atomic_debug.md]]

## 参考文档

- [[raw/static/ascendc/asc-devkit/docs/asc_basic_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_adv_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/asc_c_api_contributing.md]]
- [[raw/static/ascendc/asc-devkit/docs/quick_start.md]]