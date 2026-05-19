# OP_API UT 详细指南

## 概述

测试 ACLNN 算子接口的正确性：
- GetWorkspaceSize 返回值
- 输入参数校验（dtype、shape、format、nullptr）
- 输出结果正确性

---

## 目录结构

```
<repo>/<category>/<op>/tests/ut/op_api/
├── CMakeLists.txt
├── test_aclnn_<op>.cpp          # 主接口测试
├── test_aclnn_<op>_out.cpp      # out变体测试（如有）
└── test_aclnn_<op>_inplace.cpp  # inplace变体测试（如有）
```

---

## 核心组件

### TensorDesc

```cpp
// 基本构造
auto tensor = TensorDesc({3, 3, 3}, ACL_FLOAT, ACL_FORMAT_ND);

// 链式调用
auto tensor = TensorDesc({3, 3}, ACL_FLOAT, ACL_FORMAT_ND)
              .ValueRange(-2.0, 2.0)
              .Precision(0.0001, 0.0001);

// 非连续内存
auto tensor = TensorDesc({5, 4}, ACL_FLOAT, ACL_FORMAT_ND, {1, 5}, 0, {4, 5});
```

### ScalarDesc

```cpp
auto alpha = ScalarDesc(1.0f);           // float
auto value = ScalarDesc(42);             // int
auto flag = ScalarDesc(true);            // bool
```

### OP_API_UT 宏

```cpp
// 单输入单输出
auto ut = OP_API_UT(aclnnAbs, INPUT(self), OUTPUT(out));

// 多输入带Scalar
auto ut = OP_API_UT(aclnnAdd, INPUT(self, other, alpha), OUTPUT(out));

// nullptr测试
auto ut = OP_API_UT(aclnnAbs, INPUT((aclTensor*)nullptr), OUTPUT(out));
```

---

## 测试用例示例

### 异常用例（最先编写）

```cpp
TEST_F(l2_abs_test, case_anullptr_input) {
    auto out = TensorDesc({2, 2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto ut = OP_API_UT(aclnnAbs, INPUT((aclTensor*)nullptr), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACLNN_ERR_PARAM_NULLPTR);
}

TEST_F(l2_abs_test, case_invalid_dtype) {
    auto self = TensorDesc({3, 3, 3}, ACL_DOUBLE, ACL_FORMAT_ND);
    auto out = TensorDesc(self);
    auto ut = OP_API_UT(aclnnAbs, INPUT(self), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACLNN_ERR_PARAM_INVALID);
}
```

### 正常用例

```cpp
TEST_F(l2_abs_test, case_abs_for_float_type) {
    auto self = TensorDesc({3, 3, 3}, ACL_FLOAT, ACL_FORMAT_ND).ValueRange(-2.0, 2.0);
    auto out = TensorDesc(self).Precision(0.0001, 0.0001);
    auto ut = OP_API_UT(aclnnAbs, INPUT(self), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}
```

---

## CMakeLists.txt

```cmake
if(UT_TEST_ALL OR OP_API_UT)
    add_modules_ut_sources(UT_NAME ${OP_API_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
endif()
```

---

## 常见返回值

| 返回值 | 说明 |
|-------|------|
| `ACL_SUCCESS` | 成功 |
| `ACLNN_ERR_PARAM_NULLPTR` | 参数为空指针 |
| `ACLNN_ERR_PARAM_INVALID` | 参数无效 |

---

## 编译命令

```bash
# 编译 op_api UT
bash build.sh -u --opapi --ops='<op_name>' --soc='<soc_version>'

# 编译并生成覆盖率
bash build.sh -u --opapi --ops='<op_name>' --soc='<soc_version>' --cov
```

---

## 测试用例编写顺序（TDD）

1. **异常用例**：nullptr 测试、无效 dtype 测试、shape 不匹配测试、超过 8 维测试
2. **正常用例**：所有支持的 dtype、所有支持的 format
3. **边界用例**：空 tensor、0 维 tensor

---

## Dtype 排列组合校验

### 概述

从算子定义文件（`xxx_def.cpp`）中提取输入 Tensor 支持的 dtype 列表，自动生成所有合法的 dtype 排列组合测试用例，确保：

- 所有支持的 dtype 组合都被覆盖
- 不支持的 dtype 组合被识别为异常用例
- 提升算子 dtype 分支的覆盖率

### 前置步骤

**1. 定位算子定义文件**

```bash
# 在算子目录下查找 def 文件
find ${op_path}/op_host -name "*_def.cpp"
```

**2. 提取 dtype 信息**

从 def 文件中提取每个输入 Tensor 的 dtype 列表：

```cpp
// 示例：Add 算子定义
this->Input("x")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_INT32})
    .FormatList({ge::FORMAT_ND});

this->Input("y")
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_INT32})
    .FormatList({ge::FORMAT_ND});
```

### Dtype 组合生成规则

**合法组合**：
- 所有输入 Tensor 的 dtype 来自各自的支持列表
- 输入 Tensor 的 dtype 满足算子定义的约束关系（如广播运算要求 dtype 一致）

**非法组合**：
- 任一输入 Tensor 的 dtype 不在支持列表中
- 输入 Tensor 的 dtype 不满足约束关系

### 分析方法

在 UT 开发流程中（Step 4.4.5），由子 Agent 分析 def 文件并动态生成 dtype 组合。

**子 Agent 需完成的任务**：
1. 读取 `xxx_def.cpp` 文件，提取所有输入 Tensor 的 dtype 列表
2. 根据算子定义判断 dtype 约束类型
3. 生成所有合法/非法 dtype 组合
4. 输出测试用例代码片段

无需依赖预置脚本，由 Agent 根据具体算子动态分析。

### 手动生成示例

**场景 1：多输入 dtype 一致约束**

```cpp
// Add 算子：x 和 y 的 dtype 必须一致
// 支持的 dtype：FLOAT, FLOAT16, INT32
// 合法组合：3 种 (FLOAT, FLOAT16, INT32)

TEST_F(l2_add_test, case_add_float) {
    auto x = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND).ValueRange(-2.0, 2.0);
    auto y = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND).ValueRange(-1.0, 1.0);
    auto out = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND).Precision(0.0001, 0.0001);
    auto ut = OP_API_UT(aclnnAdd, INPUT(x, y), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

TEST_F(l2_add_test, case_add_float16) {
    auto x = TensorDesc({2, 3}, ACL_FLOAT16, ACL_FORMAT_ND).ValueRange(-2.0, 2.0);
    auto y = TensorDesc({2, 3}, ACL_FLOAT16, ACL_FORMAT_ND).ValueRange(-1.0, 1.0);
    auto out = TensorDesc({2, 3}, ACL_FLOAT16, ACL_FORMAT_ND).Precision(0.001, 0.001);
    auto ut = OP_API_UT(aclnnAdd, INPUT(x, y), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

TEST_F(l2_add_test, case_add_int32) {
    auto x = TensorDesc({2, 3}, ACL_INT32, ACL_FORMAT_ND).ValueRange(-100, 100);
    auto y = TensorDesc({2, 3}, ACL_INT32, ACL_FORMAT_ND).ValueRange(-50, 50);
    auto out = TensorDesc({2, 3}, ACL_INT32, ACL_FORMAT_ND);
    auto ut = OP_API_UT(aclnnAdd, INPUT(x, y), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

// 非法组合：dtype 不一致
TEST_F(l2_add_test, case_add_dtype_mismatch) {
    auto x = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto y = TensorDesc({2, 3}, ACL_FLOAT16, ACL_FORMAT_ND);  // dtype 不一致
    auto out = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto ut = OP_API_UT(aclnnAdd, INPUT(x, y), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACLNN_ERR_PARAM_INVALID);
}
```

**场景 2：多输入 dtype 独立约束**

```cpp
// MatMul 算子：x 和 y 的 dtype 可以不同（量化场景）
// x 支持：FLOAT, FLOAT16, INT8
// y 支持：FLOAT, FLOAT16, INT8
// 合法组合：9 种 (3 × 3)

// 生成所有组合的测试用例模板
std::vector<std::pair<aclDataType, aclDataType>> dtype_combinations = {
    {ACL_FLOAT, ACL_FLOAT}, {ACL_FLOAT, ACL_FLOAT16}, {ACL_FLOAT, ACL_INT8},
    {ACL_FLOAT16, ACL_FLOAT}, {ACL_FLOAT16, ACL_FLOAT16}, {ACL_FLOAT16, ACL_INT8},
    {ACL_INT8, ACL_FLOAT}, {ACL_INT8, ACL_FLOAT16}, {ACL_INT8, ACL_INT8}
};

for (const auto& combo : dtype_combinations) {
    // 根据组合生成测试用例
}
```

### 覆盖率验证

生成 dtype 组合用例后，验证覆盖率：

```bash
# 编译并生成覆盖率
bash build.sh -u --opapi --ops='${op_name}' --soc='${soc_version}' --cov

# 检查 dtype 相关分支的覆盖率
lcov --list ops.info_filtered | grep -E "dtype|DataType"
```

### 常见约束类型

| 约束类型 | 说明 | 示例算子 |
|---------|------|---------|
| dtype 一致 | 所有输入 Tensor dtype 必须相同 | Add, Sub, Mul |
| dtype 独立 | 输入 Tensor dtype 可以不同 | MatMul (量化) |
| dtype 衍生 | 输出 dtype 由输入 dtype 决定 | Cast, Abs |
| dtype 固定 | 某些输入固定 dtype | Concat (axis 为 INT32) |

### Dtype 映射表

| ge::DataType | aclDataType | CSV 写法 |
|--------------|-------------|----------|
| `ge::DT_FLOAT` | `ACL_FLOAT` | `FLOAT` |
| `ge::DT_FLOAT16` | `ACL_FLOAT16` | `FLOAT16` |
| `ge::DT_BF16` | `ACL_BF16` | `BF16` |
| `ge::DT_INT8` | `ACL_INT8` | `INT8` |
| `ge::DT_INT32` | `ACL_INT32` | `INT32` |
| `ge::DT_INT64` | `ACL_INT64` | `INT64` |
| `ge::DT_BOOL` | `ACL_BOOL` | `BOOL` |