# OP_HOST UT 详细指南

## 概述

OP_HOST UT 包含两种测试类型：
- **Tiling测试**：验证Tiling策略、TilingKey、TilingData、Workspace
- **InferShape测试**：验证输出Shape和Dtype推导

### 前置要求：检测CompileInfo类型 ⭐

**在编写Tiling测试前，必须检测CompileInfo类型：**

```bash
# 在 tiling 实现文件中查找 TilingParse<TYPE>
grep -n "TilingParse" op_host/arch35/<op>_tiling_arch35.cpp
```

| TYPE | 命名空间 | 头文件 |
|------|---------|--------|
| `BroadcastCompileInfo` | `Ops::Base::` | `atvoss/broadcast/broadcast_tiling.h` |
| `<Op>CompileInfo` | `optiling::` | 算子tiling头文件 |

详细说明见 [compileinfo-detection.md](../compileinfo-detection.md)

---

## 目录结构

```
<repo>/<category>/<op>/tests/ut/op_host/
├── CMakeLists.txt
├── test_<op>_infershape.cpp    # Shape推导测试
├── test_<op>_tiling.cpp        # Tiling测试（或放在arch35/下）
└── arch35/                     # 芯片架构目录（如需要）
    └── test_<op>_tiling.cpp
```

---

## Tiling 测试

### 核心组件

```cpp
#include "tiling_context_faker.h"
#include "tiling_case_executor.h"

// 1. CompileInfo（必须先检测类型）
optiling::AddCompileInfo compileInfo = {64, 245760};
// 或
Ops::Base::BroadcastCompileInfo compileInfo = {64, 245760};

// 2. TilingContextPara
gert::TilingContextPara tilingContextPara("Add",
    { {{{1, 64}, {1, 64}}, ge::DT_FLOAT16, ge::FORMAT_ND} },  // 输入
    { {{{1, 64}, {1, 64}}, ge::DT_FLOAT16, ge::FORMAT_ND} },  // 输出
    &compileInfo);

// 3. ExecuteTestCase
ExecuteTestCase(tilingContextPara, ge::GRAPH_SUCCESS, expectTilingKey, expectTilingData, expectWorkspaces);
```

### 测试用例示例

```cpp
// 成功场景
TEST_F(AddTilingTest, test_tiling_fp16_001) {
    optiling::AddCompileInfo compileInfo = {64, 245760};
    gert::TilingContextPara tilingContextPara("Add",
        { {{{1, 64, 2, 64}, {1, 64, 2, 64}}, ge::DT_FLOAT16, ge::FORMAT_ND} },
        { {{{1, 64, 2, 64}, {1, 64, 2, 64}}, ge::DT_FLOAT16, ge::FORMAT_ND} },
        &compileInfo);
    ExecuteTestCase(tilingContextPara, ge::GRAPH_SUCCESS, 102, "...", {16777216});
}

// 失败场景
TEST_F(AddTilingTest, test_tiling_failed_dtype) {
    optiling::AddCompileInfo compileInfo = {64, 245760};
    gert::TilingContextPara tilingContextPara("Add",
        { {{{1, 64}, {1, 64}}, ge::DT_DOUBLE, ge::FORMAT_ND} },  // 不支持的dtype
        { {{{1, 64}, {1, 64}}, ge::DT_DOUBLE, ge::FORMAT_ND} },
        &compileInfo);
    ExecuteTestCase(tilingContextPara, ge::GRAPH_FAILED, 0, "", {});
}
```

---

## InferShape 测试

### 核心组件

```cpp
#include "infershape_context_faker.h"
#include "infershape_case_executor.h"

// InferShapeContextPara
gert::InfershapeContextPara infershapeContextPara("Abs",
    { {{{4, 3, 4}, {4, 3, 4}}, ge::DT_FLOAT16, ge::FORMAT_ND} },  // 输入
    { {{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND} });               // 输出（空shape待推导）

// ExecuteTestCase
std::vector<std::vector<int64_t>> expectOutputShape = {{4, 3, 4}};
ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
```

### 测试用例示例

```cpp
TEST_F(AbsInfershape, abs_infershape_basic) {
    gert::InfershapeContextPara infershapeContextPara("Abs",
        {{{{4, 3, 4}, {4, 3, 4}}, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{{{}, {}}, ge::DT_FLOAT16, ge::FORMAT_ND}});
    std::vector<std::vector<int64_t>> expectOutputShape = {{4, 3, 4}};
    ExecuteTestCase(infershapeContextPara, ge::GRAPH_SUCCESS, expectOutputShape);
}
```

### 带属性的InferShape

```cpp
gert::InfershapeContextPara infershapeContextPara("SortWithIndex",
    { /* inputs */ },
    { /* outputs */ },
    {
        {"axis", Ops::Math::AnyValue::CreateFrom<int64_t>(-1)},
        {"descending", Ops::Math::AnyValue::CreateFrom<bool>(true)},
    });
```

---

## CMakeLists.txt

```cmake
if(UT_TEST_ALL OR OP_HOST_UT)
    add_modules_ut_sources(UT_NAME ${OP_INFERSHAPE_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
    add_modules_ut_sources(UT_NAME ${OP_TILING_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
endif()

# 子目录（如arch35）
file(GLOB CURRENT_DIRS RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/*)
foreach(SUB_DIR ${CURRENT_DIRS})
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${SUB_DIR}/CMakeLists.txt")
        add_subdirectory(${SUB_DIR})
    endif()
endforeach()
```

### 常见问题速查

| 问题 | 解决方案 |
|------|----------|
| `'BroadcastCompileInfo' is not a member` | 检测CompileInfo类型，使用正确命名空间 ⭐ |
| cmake未发现测试文件 | 直接放在op_host/目录，避免使用TILING_DIR |
| `Expected GRAPH_FAILED, got GRAPH_SUCCESS` | infershape不做校验，改期望成功 |
| 头文件路径错误 | 根据测试文件位置计算正确的相对路径 |
