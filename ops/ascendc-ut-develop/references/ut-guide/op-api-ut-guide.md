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

**关键理解**：def 文件中的 DataType 定义有两种形式。

#### 形式 1：`.DataType({...})` - 数组形式

```cpp
// 示例：FlashAttention 算子定义
this->Input("query")
    .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT16, ge::DT_BF16, 
               ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
             ge::FORMAT_ND, ge::FORMAT_ND});

this->Input("key")
    .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT16, ge::DT_BF16,
               ge::DT_FLOAT, ge::DT_FLOAT})
    .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
             ge::FORMAT_ND, ge::FORMAT_ND});
```

**规则**：
- **数组长度 = 组合数量**（不去重）
- 所有使用 `.DataType({...})` 的参数，数组长度必须相同
- 每个位置 i 代表一个独立的组合场景

| 位置 i | query[i] | key[i] | 组合说明 |
|--------|----------|--------|---------|
| 0 | DT_FLOAT16 | DT_FLOAT16 | 组合 1 |
| 1 | DT_BF16 | DT_BF16 | 组合 2 |
| 2 | DT_FLOAT16 | DT_FLOAT16 | 组合 3（即使与组合 1 dtype 相同，仍是独立场景） |
| 3 | DT_BF16 | DT_BF16 | 组合 4 |
| 4 | DT_FLOAT | DT_FLOAT | 组合 5 |
| 5 | DT_FLOAT | DT_FLOAT | 组合 6 |

**总计 6 种组合**（数组长度 = 6）

#### 形式 2：`.DataTypeList({...})` - 固定 dtype

```cpp
this->Input("axis")
    .DataTypeList({ge::DT_INT32});  // axis 在所有组合中都是 INT32
```

**规则**：
- 该参数在**所有组合场景**中都使用相同的 dtype
- 不影响组合数量计算

#### 组合数量计算公式

```
组合数量 = 所有 .DataType({...}) 参数的数组长度
         （所有数组长度必须相同，否则 def 文件定义错误）
```

#### 非法组合判定

- 同一位置使用不同 dtype：query=DataType[0]，key=DataType[1]（跨位置组合）
- 使用 DataType 数组中未出现的 dtype

### 分析方法

在 UT 开发流程中（Step 4.5），可使用辅助脚本提取 dtype 组合：

```bash
python scripts/extract_dtype_combinations.py ${op_path}/op_host/${op_name}_def.cpp
```

脚本输出：
- 输入/输出 Tensor 的 dtype 信息
- 组合数量（数组长度，不去重）
- 每个位置的 dtype 组合
- 测试用例代码模板

**直接使用脚本输出的测试用例模板**，补充到 `test_aclnn_${op_name}.cpp`。

### 手动生成示例

**场景 1：数组形式 `.DataType({...})`**

```cpp
// FlashAttention 算子定义
// query.DataType = [FLOAT16, BF16, FLOAT16, BF16, FLOAT, FLOAT]（长度 6）
// key.DataType   = [FLOAT16, BF16, FLOAT16, BF16, FLOAT, FLOAT]（长度 6）
// value.DataType = [FLOAT16, BF16, FLOAT16, BF16, FLOAT, FLOAT]（长度 6）

// 总计 6 种组合（数组长度 = 组合数量，不去重）
// 即使位置 0 和位置 2 的 dtype 相同，仍是两个独立的测试场景

TEST_F(l2_flash_attention_test, case_0_dtype_float16) {
    // 位置 0：query=FLOAT16, key=FLOAT16, value=FLOAT16
    auto query = TensorDesc({4, 13, 8192}, ACL_FLOAT16, ACL_FORMAT_ND);
    auto key = TensorDesc({4, 13, 1024}, ACL_FLOAT16, ACL_FORMAT_ND);
    auto value = TensorDesc({4, 13, 1024}, ACL_FLOAT16, ACL_FORMAT_ND);
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

TEST_F(l2_flash_attention_test, case_1_dtype_bf16) {
    // 位置 1：query=BF16, key=BF16, value=BF16
    auto query = TensorDesc({4, 13, 8192}, ACL_BF16, ACL_FORMAT_ND);
    auto key = TensorDesc({4, 13, 1024}, ACL_BF16, ACL_FORMAT_ND);
    auto value = TensorDesc({4, 13, 1024}, ACL_BF16, ACL_FORMAT_ND);
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

TEST_F(l2_flash_attention_test, case_2_dtype_float16) {
    // 位置 2：query=FLOAT16, key=FLOAT16, value=FLOAT16
    // 注意：虽然 dtype 与位置 0 相同，但这是独立的测试场景
    auto query = TensorDesc({2, 256, 512}, ACL_FLOAT16, ACL_FORMAT_ND);  // 可能 shape 不同
    auto key = TensorDesc({2, 256, 64}, ACL_FLOAT16, ACL_FORMAT_ND);
    auto value = TensorDesc({2, 256, 64}, ACL_FLOAT16, ACL_FORMAT_ND);
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

TEST_F(l2_flash_attention_test, case_4_dtype_float) {
    // 位置 4：query=FLOAT, key=FLOAT, value=FLOAT
    auto query = TensorDesc({4, 13, 8192}, ACL_FLOAT, ACL_FORMAT_ND);
    auto key = TensorDesc({4, 13, 1024}, ACL_FLOAT, ACL_FORMAT_ND);
    auto value = TensorDesc({4, 13, 1024}, ACL_FLOAT, ACL_FORMAT_ND);
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

// ... 继续位置 3, 5 的测试用例

// 非法组合：跨位置组合
TEST_F(l2_flash_attention_test, case_invalid_cross_position) {
    // query 使用位置 0 的 dtype=FLOAT16
    // key 使用位置 1 的 dtype=BF16（跨位置，非法）
    auto query = TensorDesc({4, 13, 8192}, ACL_FLOAT16, ACL_FORMAT_ND);
    auto key = TensorDesc({4, 13, 1024}, ACL_BF16, ACL_FORMAT_ND);
    auto value = TensorDesc({4, 13, 1024}, ACL_FLOAT16, ACL_FORMAT_ND);
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACLNN_ERR_PARAM_INVALID);
}
```

**场景 2：固定 dtype `.DataTypeList({...})`**

```cpp
// Concat 算子定义
// x.DataType = [FLOAT, FLOAT16, INT32]（长度 3）
// axis.DataTypeList = [INT32]（固定 dtype）

// 总计 3 种组合
// axis 在所有组合中都是 INT32

TEST_F(l2_concat_test, case_0_dtype_float) {
    auto x = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto axis = ScalarDesc(0);  // INT32 固定
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

TEST_F(l2_concat_test, case_1_dtype_float16) {
    auto x = TensorDesc({2, 3}, ACL_FLOAT16, ACL_FORMAT_ND);
    auto axis = ScalarDesc(0);  // INT32 固定
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

TEST_F(l2_concat_test, case_2_dtype_int32) {
    auto x = TensorDesc({2, 3}, ACL_INT32, ACL_FORMAT_ND);
    auto axis = ScalarDesc(0);  // INT32 固定
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

// 非法：axis 使用其他 dtype
TEST_F(l2_concat_test, case_invalid_axis_dtype) {
    auto x = TensorDesc({2, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto axis = ScalarDesc(0.0f);  // FLOAT，不是 INT32
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACLNN_ERR_PARAM_INVALID);
}
```

**场景 3：单输入算子**

```cpp
// Abs 算子定义
// self.DataType = [FLOAT, FLOAT16, INT32]（长度 3）

// 总计 3 种组合

TEST_F(l2_abs_test, case_0_float) {
    auto self = TensorDesc({3, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto out = TensorDesc({3, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

TEST_F(l2_abs_test, case_1_float16) {
    auto self = TensorDesc({3, 3}, ACL_FLOAT16, ACL_FORMAT_ND);
    auto out = TensorDesc({3, 3}, ACL_FLOAT16, ACL_FORMAT_ND);
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}

TEST_F(l2_abs_test, case_2_int32) {
    auto self = TensorDesc({3, 3}, ACL_INT32, ACL_FORMAT_ND);
    auto out = TensorDesc({3, 3}, ACL_INT32, ACL_FORMAT_ND);
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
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

| DataType 定义形式 | 特征 | 组合数量 | 说明 |
|-----------------|------|---------|------|
| `.DataType({...})` | 数组形式 | 数组长度 | 每个位置是一个独立组合 |
| `.DataTypeList({...})` | 固定 dtype | 不计入 | 所有组合都使用相同 dtype |
| 混合使用 | 多个 `.DataType` + `.DataTypeList` | `.DataType` 数组长度 | `.DataTypeList` 参数在所有组合中固定 |

**关键规则**：
- 所有 `.DataType({...})` 参数的数组长度必须相同
- 组合数量 = 数组长度（不去重）
- 即使不同位置的 dtype 相同，仍是独立的测试场景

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