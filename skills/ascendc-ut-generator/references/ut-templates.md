# UT 代码模板

> 本文档提供常用UT代码模板的快速参考

---

## op_api 测试框架

```cpp
#include "op_api_ut_common/op_api_ut.h"
#include "op_api_ut_common/tensor_desc.h"

// 异常用例
TEST_F(l2_<op>_test, case_<op>_nullptr) {
    auto self = TensorDesc({3, 3, 3}, ACL_FLOAT, ACL_FORMAT_ND);
    auto ut = OP_API_UT(aclnn<Op>, INPUT(nullptr), OUTPUT(self));
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACLNN_ERR_PARAM_NULLPTR);
}

// 正常用例
TEST_F(l2_<op>_test, case_<op>_float) {
    auto self = TensorDesc({3, 3, 3}, ACL_FLOAT, ACL_FORMAT_ND).ValueRange(-2.0, 2.0);
    auto out = TensorDesc(self).Precision(0.0001, 0.0001);
    auto ut = OP_API_UT(aclnn<Op>, INPUT(self), OUTPUT(out));
    uint64_t workspace_size = 0;
    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);
}
```

### Tiling 测试框架

```cpp
#include "tiling_context_faker.h"
#include "tiling_case_executor.h"

// 成功场景
TEST_F(<Op>TilingTest, test_<op>_success) {
    optiling::<Op>CompileInfo compileInfo = {64, 262144};
    gert::TilingContextPara tilingContextPara("<Op>",
        {{{{1, 64, 2, 64}, {1, 64, 2, 64}}, ge::DT_FLOAT16, ge::FORMAT_ND}},
        {{{{1, 64, 2, 64}, {1, 64, 2, 64}}, ge::DT_FLOAT16, ge::FORMAT_ND}},        &compileInfo);
    uint64_t expectTilingKey = 102;
    string expectTilingData = "...";
    std::vector<size_t> expectWorkspaces = {16777216};
    ExecuteTestCase(tilingContextPara, ge::GRAPH_SUCCESS, expectTilingKey, expectTilingData, expectWorkspaces);
}

// 失败场景
TEST_F(<Op>TilingTest, test_<op>_failed) {
    optiling::<Op>CompileInfo compileInfo = {64, 262144};
    gert::TilingContextPara tilingContextPara("<Op>",
        {{{{1, 64, 2, 64}, {1, 64, 2, 64}}, ge::DT_DOUBLE, ge::FORMAT_ND}},  // 不支持的dtype
 {{{{1, 64, 2, 64}, {1, 64, 2, 64}}, ge::DT_DOUBLE, ge::FORMAT_ND}},        &compileInfo);
    ExecuteTestCase(tilingContextPara, ge::GRAPH_FAILED, 0, "", {});
}
```

### Kernel 测试框架

```cpp
#include "tikicpulib.h"

extern "C" __global__ __aicore__ void <op>(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling);

TEST_F(<op>_test, test_<op>_basic) {
    size_t inputSize = 1024 * sizeof(half);
    size_t outputSize = 1024 * sizeof(half);

    uint8_t* x = (uint8_t*)AscendC::GmAlloc(inputSize);
    uint8_t* y = (uint8_t*)AscendC::GmAlloc(outputSize);
    uint8_t* workspace = (uint8_t*)AscendC::GmAlloc(16 * 1024 * 1024);
    uint8_t* tiling = (uint8_t*)AscendC::GmAlloc(sizeof(<Op>TilingData));

    // 设置Tiling数据
    <Op>TilingData* tilingData = reinterpret_cast<<Op>TilingData*>(tiling);
    tilingData->usedCoreNum = 1;
    tilingData->totalLength = 1024;

    // 执行Kernel
    uint64_t tilingKey = 101;
    uint32_t numBlocks = 1;
    ICPU_SET_TILING_KEY(tilingKey);
    ICPU_RUN_KF(<op>, numBlocks, x, y, workspace, tilingData);

    // 释放内存
    AscendC::GmFree((void*)x);
    AscendC::GmFree((void*)y);
    AscendC::GmFree((void*)workspace);
    AscendC::GmFree((void*)tiling);
}
```

## CMakeLists.txt 模板

```cmake
if(UT_TEST_ALL OR OP_API_UT)
    add_modules_ut_sources(UT_NAME ${OP_API_MODULE_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR})
endif()
```

> 更多模板和示例请参考各仓库的参考实现算子
