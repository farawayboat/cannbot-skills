# sample_permute Operator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement a custom Ascend C operator `sample_permute` that transposes a 2D [m,n] matrix and quantizes fp32/bf16 values to uint8.

**Architecture:** Kernel processes by output rows (input columns). Each core reads an input column via stride access, applies elementwise clamp/scale/round in UB, then writes a contiguous output row of uint8. TilingKey selects dtype (fp32/bf16) and chunk mode (full-load vs chunked).

**Tech Stack:** Ascend C kernel API, CANN custom operator framework (OpDef, InferShape, Tiling, ACLNN L0/L2 API), GTest for UT.

**Spec:** `docs/superpowers/specs/2026-04-03-sample-permute-design.md`

**Reference operator:** `ops/add_rms_norm/` — follow same directory structure, patterns, and test infrastructure.

---

## File Structure

```
ops/sample_permute/
├── CMakeLists.txt
├── op_kernel/
│   ├── sample_permute_arch32.cpp          # Kernel entry point
│   └── arch32/
│       ├── sample_permute.h               # Core kernel implementation
│       ├── sample_permute_tiling_data.h   # Tiling data struct
│       └── sample_permute_tiling_key.h    # TilingKey template declarations
├── op_host/
│   ├── sample_permute_def.cpp             # OpDef registration
│   ├── sample_permute_infershape.cpp      # Shape inference [m,n] → [n,m]
│   └── arch32/
│       └── sample_permute_tiling.cpp      # Tiling computation
├── op_api/
│   ├── sample_permute.h                   # L0 API header
│   ├── sample_permute.cpp                 # L0 API implementation
│   ├── aclnn_sample_permute.h             # L2 API header
│   └── aclnn_sample_permute.cpp           # L2 API implementation
└── tests/
    └── ut/
        ├── common/                        # Reuse from add_rms_norm (symlink or copy)
        │   ├── any_value.h
        │   ├── tiling_context_faker.h
        │   ├── tiling_context_faker.cpp
        │   ├── tiling_case_executor.h
        │   ├── tiling_case_executor.cpp
        │   ├── infershape_context_faker.h
        │   ├── infershape_context_faker.cpp
        │   ├── infershape_case_executor.h
        │   └── infershape_case_executor.cpp
        └── op_host/
            ├── test_op_host_main.cpp
            ├── test_sample_permute_infershape.cpp
            └── test_sample_permute_tiling.cpp
```

---

### Task 1: Scaffold directory and TilingData struct

**Files:**
- Create: `ops/sample_permute/op_kernel/arch32/sample_permute_tiling_data.h`

- [ ] **Step 1.1: Create operator directory structure**

```bash
mkdir -p ops/sample_permute/{op_kernel/arch32,op_host/arch32,op_api,tests/ut/{common,op_host},docs}
```

- [ ] **Step 1.2: Write SamplePermuteTilingData**

Create `ops/sample_permute/op_kernel/arch32/sample_permute_tiling_data.h`:

```cpp
#ifndef _SAMPLE_PERMUTE_TILING_DATA_H_
#define _SAMPLE_PERMUTE_TILING_DATA_H_

struct SamplePermuteTilingData {
    int64_t m = 0;              // input rows = output cols
    int64_t n = 0;              // input cols = output rows
    int64_t rowsPerCore = 0;    // output rows per core
    int64_t tailRows = 0;       // output rows for tail core
    int64_t chunkSize = 0;      // elements per chunk along m (= m when full-load)
    int64_t chunkNum = 0;       // number of chunks (= 1 when full-load)
    int64_t tailChunkSize = 0;  // elements in last chunk
};

#endif // _SAMPLE_PERMUTE_TILING_DATA_H_
```

- [ ] **Step 1.3: Commit**

```bash
git add ops/sample_permute/op_kernel/arch32/sample_permute_tiling_data.h
git commit -m "feat(sample_permute): add tiling data struct"
```

---

### Task 2: TilingKey and OpDef

**Files:**
- Create: `ops/sample_permute/op_kernel/arch32/sample_permute_tiling_key.h`
- Create: `ops/sample_permute/op_host/sample_permute_def.cpp`

- [ ] **Step 2.1: Write TilingKey**

Create `ops/sample_permute/op_kernel/arch32/sample_permute_tiling_key.h`:

```cpp
#ifndef __SAMPLE_PERMUTE_TILING_KEY_H__
#define __SAMPLE_PERMUTE_TILING_KEY_H__

#include "ascendc/host_api/tiling/template_argument.h"

// Iter1: fp32 + bf16 with full-load/chunked modes
ASCENDC_TPL_ARGS_DECL(SamplePermuteCustom,
    ASCENDC_TPL_DATATYPE_DECL(D_T_X, C_DT_FLOAT, ASCENDC_TPL_INPUT(0)),
    ASCENDC_TPL_UINT_DECL(NEED_CHUNK, 8, ASCENDC_TPL_UI_LIST, 0, 1)
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(D_T_X, C_DT_FLOAT, C_DT_BF16),
        ASCENDC_TPL_UINT_SEL(NEED_CHUNK, ASCENDC_TPL_UI_LIST, 0, 1)
    ),
);

#endif // __SAMPLE_PERMUTE_TILING_KEY_H__
```

- [ ] **Step 2.2: Write OpDef**

Create `ops/sample_permute/op_host/sample_permute_def.cpp`:

```cpp
/*!
 * \file sample_permute_def.cpp
 * \brief SamplePermuteCustom operator definition
 */
#include "register/op_def_registry.h"

namespace ops {
class SamplePermuteCustom : public OpDef {
public:
    explicit SamplePermuteCustom(const char* name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_BF16})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_UINT8})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND})
            .AutoContiguous();

        OpAICoreConfig aicoreConfig910B;
        aicoreConfig910B.DynamicCompileStaticFlag(true)
            .DynamicFormatFlag(false)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .NeedCheckSupportFlag(false)
            .PrecisionReduceFlag(false)
            .ExtendCfgInfo("opFile.value", "sample_permute_arch32");
        this->AICore().AddConfig("ascend910b", aicoreConfig910B);
    }
};
OP_ADD(SamplePermuteCustom);
} // namespace ops
```

- [ ] **Step 2.3: Commit**

```bash
git add ops/sample_permute/op_kernel/arch32/sample_permute_tiling_key.h \
        ops/sample_permute/op_host/sample_permute_def.cpp
git commit -m "feat(sample_permute): add tiling key and op definition"
```

---

### Task 3: InferShape with tests

**Files:**
- Create: `ops/sample_permute/op_host/sample_permute_infershape.cpp`
- Create: `ops/sample_permute/tests/ut/op_host/test_sample_permute_infershape.cpp`

- [ ] **Step 3.1: Write failing infershape test**

Create `ops/sample_permute/tests/ut/op_host/test_sample_permute_infershape.cpp`:

```cpp
#include <gtest/gtest.h>
#include <iostream>
#include "infershape_context_faker.h"
#include "infershape_case_executor.h"

class SamplePermuteCustomInfershape : public testing::Test {
protected:
    static void SetUpTestCase()
    {
        std::cout << "SamplePermuteCustomInfershape SetUp" << std::endl;
    }
    static void TearDownTestCase()
    {
        std::cout << "SamplePermuteCustomInfershape TearDown" << std::endl;
    }
};

// Basic 2D: input [m, n] -> output [n, m]
TEST_F(SamplePermuteCustomInfershape, infershape_2d_basic)
{
    gert::InfershapeContextPara para(
        "SamplePermuteCustom",
        {
            {{{64, 32}, {64, 32}}, ge::DT_FLOAT, ge::FORMAT_ND},  // x
        },
        {
            {{{}, {}}, ge::DT_UINT8, ge::FORMAT_ND},  // y (to be inferred)
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {32, 64},  // y: transposed shape [n, m]
    };
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, expectOutputShape);
}

// Square matrix
TEST_F(SamplePermuteCustomInfershape, infershape_square)
{
    gert::InfershapeContextPara para(
        "SamplePermuteCustom",
        {
            {{{128, 128}, {128, 128}}, ge::DT_FLOAT, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_UINT8, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {128, 128},
    };
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, expectOutputShape);
}

// Tall matrix [1024, 8]
TEST_F(SamplePermuteCustomInfershape, infershape_tall)
{
    gert::InfershapeContextPara para(
        "SamplePermuteCustom",
        {
            {{{1024, 8}, {1024, 8}}, ge::DT_BF16, ge::FORMAT_ND},
        },
        {
            {{{}, {}}, ge::DT_UINT8, ge::FORMAT_ND},
        });
    std::vector<std::vector<int64_t>> expectOutputShape = {
        {8, 1024},
    };
    ExecuteTestCase(para, ge::GRAPH_SUCCESS, expectOutputShape);
}
```

- [ ] **Step 3.2: Write infershape implementation**

Create `ops/sample_permute/op_host/sample_permute_infershape.cpp`:

```cpp
/*!
 * \file sample_permute_infershape.cpp
 * \brief SamplePermuteCustom shape inference: [m, n] -> [n, m]
 */

#include "register/op_impl_registry.h"
#include "exe_graph/runtime/infer_shape_context.h"

using namespace ge;

namespace ops {

static ge::graphStatus InferShape4SamplePermuteCustom(gert::InferShapeContext* context)
{
    const gert::Shape* inputShape = context->GetInputShape(0);
    if (inputShape == nullptr) {
        return ge::GRAPH_FAILED;
    }

    int64_t ndim = inputShape->GetDimNum();
    if (ndim != 2) {
        return ge::GRAPH_FAILED;
    }

    int64_t m = inputShape->GetDim(0);
    int64_t n = inputShape->GetDim(1);

    // output y: transposed shape [n, m]
    gert::Shape* outputShapeY = context->GetOutputShape(0);
    if (outputShapeY == nullptr) {
        return ge::GRAPH_FAILED;
    }
    *outputShapeY = *inputShape;
    outputShapeY->SetDim(0, n);
    outputShapeY->SetDim(1, m);

    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(SamplePermuteCustom).InferShape(InferShape4SamplePermuteCustom);

} // namespace ops
```

- [ ] **Step 3.3: Copy common test infrastructure**

Copy the `common/` test utilities from `add_rms_norm`:

```bash
cp ops/add_rms_norm/tests/ut/common/*.h ops/sample_permute/tests/ut/common/
cp ops/add_rms_norm/tests/ut/common/*.cpp ops/sample_permute/tests/ut/common/
cp ops/add_rms_norm/tests/ut/op_host/test_op_host_main.cpp ops/sample_permute/tests/ut/op_host/
```

- [ ] **Step 3.4: Commit**

```bash
git add ops/sample_permute/op_host/sample_permute_infershape.cpp \
        ops/sample_permute/tests/ut/
git commit -m "feat(sample_permute): add infershape with tests"
```

---

### Task 4: Tiling implementation with tests

**Files:**
- Create: `ops/sample_permute/op_host/arch32/sample_permute_tiling.cpp`
- Create: `ops/sample_permute/tests/ut/op_host/test_sample_permute_tiling.cpp`

- [ ] **Step 4.1: Write failing tiling tests**

Create `ops/sample_permute/tests/ut/op_host/test_sample_permute_tiling.cpp`:

```cpp
#include <iostream>
#include <cstring>
#include <gtest/gtest.h>
#include "tiling_context_faker.h"
#include "tiling_case_executor.h"
#include "sample_permute_tiling_data.h"

namespace SamplePermuteCustomUT {
using namespace std;
using namespace ge;
using namespace gert;

static const std::string OP_NAME = "SamplePermuteCustom";

struct SamplePermuteCustomCompileInfo {
} compileInfo;

class SamplePermuteCustomTilingTest : public testing::Test {
protected:
    static void SetUpTestCase()
    {
        std::cout << "SamplePermuteCustomTilingTest SetUp." << std::endl;
    }
    static void TearDownTestCase()
    {
        std::cout << "SamplePermuteCustomTilingTest TearDown." << std::endl;
    }
};

static bool RunTilingAndGetData(
    const gert::TilingContextPara& para,
    TilingInfo& info,
    SamplePermuteTilingData& td)
{
    bool ok = ExecuteTiling(para, info);
    if (!ok) return false;
    if (info.tilingDataSize < sizeof(SamplePermuteTilingData)) return false;
    std::memcpy(&td, info.tilingData.get(), sizeof(SamplePermuteTilingData));
    return true;
}

// fp32, small shape, full-load
TEST_F(SamplePermuteCustomTilingTest, fp32_small_fullload)
{
    gert::StorageShape xShape = {{64, 32}, {64, 32}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},
        {{{{32, 64}, {32, 64}}, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 64);
    EXPECT_EQ(td.n, 32);
    EXPECT_EQ(td.chunkNum, 1);
    EXPECT_EQ(td.chunkSize, 64);
    EXPECT_EQ(td.tailChunkSize, 64);
    EXPECT_GT(td.rowsPerCore, 0);
    EXPECT_GT(td.tailRows, 0);
    EXPECT_LE(td.tailRows, td.rowsPerCore);
    EXPECT_GT(info.blockNum, 0U);
}

// bf16, small shape, full-load
TEST_F(SamplePermuteCustomTilingTest, bf16_small_fullload)
{
    gert::StorageShape xShape = {{64, 32}, {64, 32}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_BF16, ge::FORMAT_ND}},
        {{{{32, 64}, {32, 64}}, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 64);
    EXPECT_EQ(td.n, 32);
    EXPECT_EQ(td.chunkNum, 1);
}

// Multi-core: many output rows
TEST_F(SamplePermuteCustomTilingTest, fp32_multi_core)
{
    gert::StorageShape xShape = {{32, 128}, {32, 128}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},
        {{{{128, 32}, {128, 32}}, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 32);
    EXPECT_EQ(td.n, 128);
    EXPECT_EQ(td.rowsPerCore, 2);
    EXPECT_EQ(td.tailRows, 2);
    EXPECT_EQ(info.blockNum, 64U);
}

// Single output row
TEST_F(SamplePermuteCustomTilingTest, fp32_single_output_row)
{
    gert::StorageShape xShape = {{256, 1}, {256, 1}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},
        {{{{1, 256}, {1, 256}}, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 256);
    EXPECT_EQ(td.n, 1);
    EXPECT_EQ(td.rowsPerCore, 1);
    EXPECT_EQ(info.blockNum, 1U);
}

// Force chunk mode with small UB
TEST_F(SamplePermuteCustomTilingTest, fp32_chunk_mode)
{
    gert::StorageShape xShape = {{16384, 4}, {16384, 4}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},
        {{{{4, 16384}, {4, 16384}}, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 8192, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    EXPECT_EQ(td.m, 16384);
    EXPECT_EQ(td.n, 4);
    EXPECT_GT(td.chunkNum, 1);
    EXPECT_LT(td.chunkSize, 16384);
    EXPECT_GT(td.chunkSize, 0);
    EXPECT_GT(td.tailChunkSize, 0);
    EXPECT_LE(td.tailChunkSize, td.chunkSize);
}

// Workspace should be 0
TEST_F(SamplePermuteCustomTilingTest, fp32_workspace)
{
    gert::StorageShape xShape = {{8, 16}, {8, 16}};
    gert::TilingContextPara para(
        OP_NAME,
        {{xShape, ge::DT_FLOAT, ge::FORMAT_ND}},
        {{{{16, 8}, {16, 8}}, ge::DT_UINT8, ge::FORMAT_ND}},
        {},
        &compileInfo, 64, 262144, 4096);

    TilingInfo info;
    SamplePermuteTilingData td;
    ASSERT_TRUE(RunTilingAndGetData(para, info, td));

    ASSERT_GE(info.workspaceSizes.size(), 1U);
    EXPECT_EQ(info.workspaceSizes[0], 0U);
}

} // namespace SamplePermuteCustomUT
```

- [ ] **Step 4.2: Write tiling implementation**

Create `ops/sample_permute/op_host/arch32/sample_permute_tiling.cpp`:

```cpp
/*!
 * \file sample_permute_tiling.cpp
 * \brief SamplePermuteCustom tiling implementation (arch32 / Ascend910B)
 *
 * Tiling strategy:
 *   - Multi-core split by output rows (n dimension)
 *   - UB split by m dimension (chunk if m too large for UB)
 *   - For each output row j: stride-read input column j, elementwise, contiguous-write output row j
 *
 * UB buffers needed simultaneously:
 *   - inputBuf(T): chunkSize * sizeof(T)         -- stride-read from GM
 *   - fp32Buf(float): chunkSize * 4              -- cast + compute
 *   - uint8Buf(uint8): chunkSize * 1             -- output after cast
 *   Total per element: sizeof(T) + 4 + 1 bytes
 */

#include "register/op_def_registry.h"
#include "op_common/log/log.h"
#include "op_common/op_host/util/math_util.h"
#include "op_common/op_host/util/platform_util.h"
#include "../../op_kernel/arch32/sample_permute_tiling_data.h"
#include "../../op_kernel/arch32/sample_permute_tiling_key.h"

namespace optiling {

using Ops::Base::CeilDiv;
using Ops::Base::CeilAlign;

constexpr uint32_t WS_SYS_SIZE = 0U;

static ge::graphStatus GetPlatformInfo(gert::TilingContext* context, uint64_t& ubSize, int64_t& coreNum)
{
    fe::PlatFormInfos* platformInfoPtr = context->GetPlatformInfo();
    OP_CHECK_NULL_WITH_CONTEXT(context, platformInfoPtr);
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfoPtr);
    coreNum = ascendcPlatform.GetCoreNumAiv();
    if (coreNum == 0) {
        coreNum = ascendcPlatform.GetCoreNum();
    }
    if (coreNum == 0) {
        coreNum = 20;
        OP_LOGW(context, "GetCoreNum returned 0, using default %ld for Ascend910B", coreNum);
    }
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
    if (ubSize == 0) {
        ubSize = 196608;
        OP_LOGW(context, "GetCoreMemSize returned 0, using default %lu for Ascend910B", ubSize);
    }
    return ge::GRAPH_SUCCESS;
}

// Calculate total buffer size for full-load mode.
// Buffers: inputBuf(T) + fp32Buf(float) + uint8Buf(uint8)
static int64_t CalcTotalBufferSize(int64_t mAligned, ge::DataType dtype)
{
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    int64_t bufferSize = 0;
    bufferSize += mAligned * typeSize;    // inputBuf (original dtype)
    bufferSize += mAligned * 4;           // fp32Buf (compute)
    bufferSize += mAligned * 1;           // uint8Buf (output)
    return bufferSize;
}

// Calculate max chunk size that fits in UB
static int64_t CalcMaxChunkSize(uint64_t ubSize, ge::DataType dtype, int64_t alignElements)
{
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    int64_t available = static_cast<int64_t>(ubSize) - 32;

    // bytes per element: sizeof(T) + sizeof(float) + sizeof(uint8)
    int64_t bytesPerElement = typeSize + 4 + 1;
    int64_t maxElements = available / bytesPerElement;
    maxElements = (maxElements / alignElements) * alignElements;
    return maxElements;
}

static ge::graphStatus GetWorkspaceSize(gert::TilingContext* context)
{
    size_t* currentWorkspace = context->GetWorkspaceSizes(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, currentWorkspace);
    currentWorkspace[0] = WS_SYS_SIZE;
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus SamplePermuteCustomTilingFunc(gert::TilingContext* context)
{
    // 1. Get platform info
    uint64_t ubSize;
    int64_t coreNum;
    OP_CHECK_IF(
        GetPlatformInfo(context, ubSize, coreNum) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetPlatformInfo error"),
        return ge::GRAPH_FAILED);

    // 2. Get input info
    auto inputDesc = context->GetInputDesc(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputDesc);
    ge::DataType dtype = inputDesc->GetDataType();

    auto inputShapePtr = context->GetInputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputShapePtr);
    auto inputShape = inputShapePtr->GetStorageShape();
    int64_t ndim = inputShape.GetDimNum();
    OP_CHECK_IF(ndim != 2, OP_LOGE(context, "input must be 2D"), return ge::GRAPH_FAILED);

    int64_t m = inputShape.GetDim(0);  // input rows
    int64_t n = inputShape.GetDim(1);  // input cols = output rows

    // 3. Calculate UB tiling
    int64_t typeSize = (dtype == ge::DT_FLOAT) ? 4 : 2;
    int64_t alignElements = 32 / typeSize;  // 32-byte alignment
    int64_t mAligned = CeilAlign(m, alignElements);

    int64_t bufferTotal = CalcTotalBufferSize(mAligned, dtype);
    constexpr int64_t UB_SAFETY_MARGIN = 2048;
    bool needChunk = (bufferTotal + UB_SAFETY_MARGIN > static_cast<int64_t>(ubSize));

    int64_t chunkSize, chunkNum, tailChunkSize;
    if (!needChunk) {
        chunkSize = m;
        chunkNum = 1;
        tailChunkSize = m;
    } else {
        chunkSize = CalcMaxChunkSize(ubSize, dtype, alignElements);
        OP_CHECK_IF(chunkSize <= 0, OP_LOGE(context, "UB too small"), return ge::GRAPH_FAILED);
        chunkNum = CeilDiv(m, chunkSize);
        tailChunkSize = m - (chunkNum - 1) * chunkSize;
    }

    // 4. Multi-core tiling (by output rows = n)
    int64_t rowsPerCore = CeilDiv(n, coreNum);
    int64_t usedCoreNum = CeilDiv(n, rowsPerCore);
    int64_t tailRows = n - (usedCoreNum - 1) * rowsPerCore;

    // 5. Fill TilingData
    auto tiling = context->GetTilingData<SamplePermuteTilingData>();
    OP_CHECK_NULL_WITH_CONTEXT(context, tiling);
    OP_CHECK_IF(
        memset_s(tiling, sizeof(SamplePermuteTilingData), 0, sizeof(SamplePermuteTilingData)) != EOK,
        OP_LOGE(context, "set tiling data error"), return ge::GRAPH_FAILED);

    tiling->m = m;
    tiling->n = n;
    tiling->rowsPerCore = rowsPerCore;
    tiling->tailRows = tailRows;
    tiling->chunkSize = chunkSize;
    tiling->chunkNum = chunkNum;
    tiling->tailChunkSize = tailChunkSize;

    context->SetBlockDim(usedCoreNum);

    // 6. Set TilingKey
    uint32_t dTypeX = static_cast<uint32_t>(dtype);
    uint32_t needChunkVal = needChunk ? 1 : 0;
    ASCENDC_TPL_SEL_PARAM(context, dTypeX, needChunkVal);

    // 7. Workspace
    OP_CHECK_IF(
        GetWorkspaceSize(context) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetWorkspaceSize error"),
        return ge::GRAPH_FAILED);

    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus TilingParseForSamplePermuteCustom([[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}

struct SamplePermuteCustomCompileInfo {};

IMPL_OP_OPTILING(SamplePermuteCustom).Tiling(SamplePermuteCustomTilingFunc).TilingParse<SamplePermuteCustomCompileInfo>(TilingParseForSamplePermuteCustom);

} // namespace optiling
```

- [ ] **Step 4.3: Commit**

```bash
git add ops/sample_permute/op_host/arch32/sample_permute_tiling.cpp \
        ops/sample_permute/tests/ut/op_host/test_sample_permute_tiling.cpp
git commit -m "feat(sample_permute): add tiling implementation with tests"
```

---

### Task 5: Kernel implementation

**Files:**
- Create: `ops/sample_permute/op_kernel/arch32/sample_permute.h`
- Create: `ops/sample_permute/op_kernel/sample_permute_arch32.cpp`

- [ ] **Step 5.1: Write kernel implementation**

Create `ops/sample_permute/op_kernel/arch32/sample_permute.h`:

```cpp
/*!
 * \file sample_permute.h
 * \brief SamplePermute kernel implementation (arch32 / Ascend910B)
 *
 * Template parameters:
 *   - T: input data type (float / bfloat16_t)
 *   - NEED_CHUNK: 0 = full-load mode, 1 = chunked mode
 *
 * Computation per output row j (= input column j):
 *   1. Stride-read input column j (m elements, stride=n) into UB
 *   2. Cast to fp32 (if bf16)
 *   3. Clamp to [-1, 1]
 *   4. Scale: *0.5 + 0.5
 *   5. Scale: *255
 *   6. Round + cast to uint8
 *   7. Contiguous-write to output row j
 */
#ifndef SAMPLE_PERMUTE_H
#define SAMPLE_PERMUTE_H

#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "sample_permute_tiling_data.h"
#include "sample_permute_tiling_key.h"

namespace NsSamplePermute {

using namespace AscendC;

template <typename T, int NEED_CHUNK>
class KernelSamplePermute {
    static constexpr bool needCast = !std::is_same_v<T, float>;
    static constexpr int64_t ALIGN_ELEMENTS = 32 / static_cast<int64_t>(sizeof(T));
    static constexpr int64_t FLOAT_ALIGN = 32 / static_cast<int64_t>(sizeof(float));
    static constexpr int64_t UINT8_ALIGN = 32;  // 32-byte alignment for uint8

public:
    __aicore__ inline KernelSamplePermute() {}
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, GM_ADDR workspace,
                                const SamplePermuteTilingData& tilingData);
    __aicore__ inline void Process();

private:
    __aicore__ inline void ProcessFullLoad();
    __aicore__ inline void ProcessChunked();
    __aicore__ inline void ProcessOneColumn(int64_t colIdx, int64_t chunkStart, int64_t curChunkSz);

private:
    GlobalTensor<T> gmX;
    GlobalTensor<uint8_t> gmY;

    SamplePermuteTilingData tiling;
    int64_t startRow;     // first output row for this core
    int64_t myRows;       // output rows for this core
    int64_t mAligned;
    int64_t floatAligned;
    int64_t uint8Aligned;
};

template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::Init(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspace,
    const SamplePermuteTilingData& tilingData)
{
    tiling = tilingData;

    int64_t blockIdx = GetBlockIdx();
    startRow = blockIdx * tiling.rowsPerCore;
    int64_t usedCoreNum = (tiling.n + tiling.rowsPerCore - 1) / tiling.rowsPerCore;
    bool isTailCore = (blockIdx == usedCoreNum - 1);
    myRows = isTailCore ? tiling.tailRows : tiling.rowsPerCore;

    int64_t typeAlign = 32 / static_cast<int64_t>(sizeof(T));
    mAligned = ((tiling.m + typeAlign - 1) / typeAlign) * typeAlign;
    floatAligned = ((tiling.m + FLOAT_ALIGN - 1) / FLOAT_ALIGN) * FLOAT_ALIGN;
    uint8Aligned = ((tiling.m + UINT8_ALIGN - 1) / UINT8_ALIGN) * UINT8_ALIGN;

    gmX.SetGlobalBuffer((__gm__ T*)x, tiling.m * tiling.n);
    gmY.SetGlobalBuffer((__gm__ uint8_t*)y, tiling.n * tiling.m);
}

template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::Process()
{
    if constexpr (NEED_CHUNK == 0) {
        ProcessFullLoad();
    } else {
        ProcessChunked();
    }
}

template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::ProcessFullLoad()
{
    int64_t m = tiling.m;
    int64_t n = tiling.n;

    TPipe pipe;

    int64_t typeBufBytes = mAligned * sizeof(T);
    int64_t fp32BufBytes = floatAligned * sizeof(float);
    int64_t uint8BufBytes = uint8Aligned;

    TBuf<TPosition::VECCALC> inputTBuf, fp32TBuf, uint8TBuf;
    pipe.InitBuffer(inputTBuf, typeBufBytes);
    pipe.InitBuffer(fp32TBuf, fp32BufBytes);
    pipe.InitBuffer(uint8TBuf, uint8BufBytes);

    LocalTensor<T> inputBuf = inputTBuf.Get<T>();
    LocalTensor<float> fp32Buf = fp32TBuf.Get<float>();
    LocalTensor<uint8_t> uint8Buf = uint8TBuf.Get<uint8_t>();

    for (int64_t r = 0; r < myRows; r++) {
        int64_t colIdx = startRow + r;  // output row = input column

        // 1. Stride-read input column colIdx: x[0][colIdx], x[1][colIdx], ..., x[m-1][colIdx]
        // Using DataCopyParams with blockCount=m, blockLen=sizeof(T), srcStride=(n-1)*sizeof(T)
        DataCopyParams readParams;
        readParams.blockCount = static_cast<uint16_t>(m);
        readParams.blockLen = static_cast<uint16_t>(sizeof(T));
        readParams.srcStride = static_cast<uint16_t>((n - 1) * sizeof(T));
        readParams.dstStride = 0;
        DataCopyPad(inputBuf, gmX[colIdx], readParams, {true, 0, 0, 0});
        PipeBarrier<PIPE_ALL>();

        // 2. Cast to fp32 if needed
        if constexpr (needCast) {
            Cast(fp32Buf, inputBuf, RoundMode::CAST_NONE, floatAligned);
        } else {
            DataCopy(fp32Buf, inputBuf.template ReinterpretCast<float>(), floatAligned);
        }

        // 3. Clamp to [-1, 1]
        Maxs(fp32Buf, fp32Buf, -1.0f, floatAligned);
        Mins(fp32Buf, fp32Buf, 1.0f, floatAligned);

        // 4. Scale: *0.5 + 0.5
        Muls(fp32Buf, fp32Buf, 0.5f, floatAligned);
        Adds(fp32Buf, fp32Buf, 0.5f, floatAligned);

        // 5. Scale: *255
        Muls(fp32Buf, fp32Buf, 255.0f, floatAligned);

        // 6. Round + cast to uint8
        // Cast fp32 -> int8 with ROUND, then reinterpret as uint8
        // Note: AscendC Cast supports fp32 -> uint8 via CAST_ROUND
        Cast(uint8Buf, fp32Buf, RoundMode::CAST_ROUND, uint8Aligned);
        PipeBarrier<PIPE_V>();

        // 7. Contiguous-write output row colIdx: y[colIdx][0..m-1]
        DataCopyParams writeParams;
        writeParams.blockCount = 1;
        writeParams.blockLen = static_cast<uint16_t>(m * sizeof(uint8_t));
        writeParams.srcStride = 0;
        writeParams.dstStride = 0;
        DataCopyPad(gmY[colIdx * m], uint8Buf, writeParams);
        PipeBarrier<PIPE_ALL>();
    }
}

template <typename T, int NEED_CHUNK>
__aicore__ inline void KernelSamplePermute<T, NEED_CHUNK>::ProcessChunked()
{
    int64_t m = tiling.m;
    int64_t n = tiling.n;
    int64_t chunkSz = tiling.chunkSize;
    int64_t numChunks = tiling.chunkNum;
    int64_t tailChunkSz = tiling.tailChunkSize;

    for (int64_t r = 0; r < myRows; r++) {
        int64_t colIdx = startRow + r;

        int64_t typeAlign = 32 / static_cast<int64_t>(sizeof(T));

        TPipe pipe;

        int64_t chunkAligned = ((chunkSz + typeAlign - 1) / typeAlign) * typeAlign;
        int64_t chunkFloatAligned = ((chunkSz + FLOAT_ALIGN - 1) / FLOAT_ALIGN) * FLOAT_ALIGN;
        int64_t chunkUint8Aligned = ((chunkSz + UINT8_ALIGN - 1) / UINT8_ALIGN) * UINT8_ALIGN;

        int64_t typeBufBytes = chunkAligned * sizeof(T);
        int64_t fp32BufBytes = chunkFloatAligned * sizeof(float);
        int64_t uint8BufBytes = chunkUint8Aligned;

        TBuf<TPosition::VECCALC> inputTBuf, fp32TBuf, uint8TBuf;
        pipe.InitBuffer(inputTBuf, typeBufBytes);
        pipe.InitBuffer(fp32TBuf, fp32BufBytes);
        pipe.InitBuffer(uint8TBuf, uint8BufBytes);

        LocalTensor<T> inputBuf = inputTBuf.Get<T>();
        LocalTensor<float> fp32Buf = fp32TBuf.Get<float>();
        LocalTensor<uint8_t> uint8Buf = uint8TBuf.Get<uint8_t>();

        for (int64_t c = 0; c < numChunks; c++) {
            int64_t curChunkSz = (c == numChunks - 1) ? tailChunkSz : chunkSz;
            int64_t curAligned = ((curChunkSz + typeAlign - 1) / typeAlign) * typeAlign;
            int64_t curFloatAligned = ((curChunkSz + FLOAT_ALIGN - 1) / FLOAT_ALIGN) * FLOAT_ALIGN;
            int64_t curUint8Aligned = ((curChunkSz + UINT8_ALIGN - 1) / UINT8_ALIGN) * UINT8_ALIGN;
            int64_t chunkStart = c * chunkSz;

            // 1. Stride-read chunk of input column
            // Read curChunkSz elements starting from x[chunkStart][colIdx]
            DataCopyParams readParams;
            readParams.blockCount = static_cast<uint16_t>(curChunkSz);
            readParams.blockLen = static_cast<uint16_t>(sizeof(T));
            readParams.srcStride = static_cast<uint16_t>((n - 1) * sizeof(T));
            readParams.dstStride = 0;
            DataCopyPad(inputBuf, gmX[chunkStart * n + colIdx], readParams, {true, 0, 0, 0});
            PipeBarrier<PIPE_ALL>();

            // 2. Cast to fp32 if needed
            if constexpr (needCast) {
                Cast(fp32Buf, inputBuf, RoundMode::CAST_NONE, curFloatAligned);
            } else {
                DataCopy(fp32Buf, inputBuf.template ReinterpretCast<float>(), curFloatAligned);
            }

            // 3. Clamp [-1, 1]
            Maxs(fp32Buf, fp32Buf, -1.0f, curFloatAligned);
            Mins(fp32Buf, fp32Buf, 1.0f, curFloatAligned);

            // 4. Scale
            Muls(fp32Buf, fp32Buf, 0.5f, curFloatAligned);
            Adds(fp32Buf, fp32Buf, 0.5f, curFloatAligned);
            Muls(fp32Buf, fp32Buf, 255.0f, curFloatAligned);

            // 5. Round + cast to uint8
            Cast(uint8Buf, fp32Buf, RoundMode::CAST_ROUND, curUint8Aligned);
            PipeBarrier<PIPE_V>();

            // 6. Write chunk to output row
            DataCopyParams writeParams;
            writeParams.blockCount = 1;
            writeParams.blockLen = static_cast<uint16_t>(curChunkSz * sizeof(uint8_t));
            writeParams.srcStride = 0;
            writeParams.dstStride = 0;
            DataCopyPad(gmY[colIdx * m + chunkStart], uint8Buf, writeParams);
            PipeBarrier<PIPE_ALL>();
        }
    }
}

} // namespace NsSamplePermute
#endif // SAMPLE_PERMUTE_H
```

- [ ] **Step 5.2: Write kernel entry point**

Create `ops/sample_permute/op_kernel/sample_permute_arch32.cpp`:

```cpp
/*!
 * \file sample_permute_arch32.cpp
 * \brief SamplePermuteCustom kernel entry (arch32 / Ascend910B)
 */

#include "arch32/sample_permute.h"

template <typename D_T_X, int NEED_CHUNK>
__global__ __aicore__ void sample_permute_custom(
    GM_ADDR x, GM_ADDR y,
    GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(SamplePermuteTilingData);
    GET_TILING_DATA_WITH_STRUCT(SamplePermuteTilingData, tilingData, tiling);

    NsSamplePermute::KernelSamplePermute<D_T_X, NEED_CHUNK> op;
    op.Init(x, y, workspace, tilingData);
    op.Process();
}
```

- [ ] **Step 5.3: Commit**

```bash
git add ops/sample_permute/op_kernel/
git commit -m "feat(sample_permute): add kernel implementation"
```

---

### Task 6: ACLNN API layer (L0 + L2)

**Files:**
- Create: `ops/sample_permute/op_api/sample_permute.h`
- Create: `ops/sample_permute/op_api/sample_permute.cpp`
- Create: `ops/sample_permute/op_api/aclnn_sample_permute.h`
- Create: `ops/sample_permute/op_api/aclnn_sample_permute.cpp`

- [ ] **Step 6.1: Write L0 API header**

Create `ops/sample_permute/op_api/sample_permute.h`:

```cpp
/**
 * @file sample_permute.h
 * @brief ACLNN L0 API declaration for SamplePermuteCustom
 */

#ifndef OP_API_INC_LEVEL0_SAMPLE_PERMUTE_H_
#define OP_API_INC_LEVEL0_SAMPLE_PERMUTE_H_

#include "opdev/op_executor.h"

namespace l0op {

const aclTensor* SamplePermuteCustom(
    const aclTensor* x,
    aclOpExecutor* executor);

} // namespace l0op

#endif // OP_API_INC_LEVEL0_SAMPLE_PERMUTE_H_
```

- [ ] **Step 6.2: Write L0 API implementation**

Create `ops/sample_permute/op_api/sample_permute.cpp`:

```cpp
/**
 * @file sample_permute.cpp
 * @brief ACLNN L0 API implementation for SamplePermuteCustom
 */

#include "sample_permute.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/shape_utils.h"
#include "opdev/make_op_executor.h"

using namespace op;

namespace l0op {

OP_TYPE_REGISTER(SamplePermuteCustom);

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_FLOAT, DataType::DT_BF16
};

static bool IsAiCoreSupport(const aclTensor* x)
{
    return CheckType(x->GetDataType(), AICORE_DTYPE_SUPPORT_LIST);
}

static const aclTensor* SamplePermuteCustomAiCore(const aclTensor* x,
                                                    const aclTensor* outY,
                                                    aclOpExecutor* executor)
{
    auto ret = ADD_TO_LAUNCHER_LIST_AICORE(SamplePermuteCustom,
        OP_INPUT(x), OP_OUTPUT(outY), OP_ATTR());
    OP_CHECK(
        ret == ACLNN_SUCCESS,
        OP_LOGE(ACLNN_ERR_INNER_NULLPTR, "SamplePermuteCustomAiCore failed."),
        return nullptr);
    return outY;
}

const aclTensor* SamplePermuteCustom(
    const aclTensor* x,
    aclOpExecutor* executor)
{
    if (!IsAiCoreSupport(x)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
                "SamplePermuteCustom not supported: dtype=%d.",
                static_cast<int>(x->GetDataType()));
        return nullptr;
    }

    // Input shape [m, n] -> output shape [n, m]
    Shape inShape = x->GetViewShape();
    Shape outShape = inShape;
    outShape.SetDim(0, inShape.GetDim(1));
    outShape.SetDim(1, inShape.GetDim(0));

    const aclTensor* outY = executor->AllocTensor(outShape, DataType::DT_UINT8);

    auto result = SamplePermuteCustomAiCore(x, outY, executor);
    if (result == nullptr) {
        return nullptr;
    }

    return outY;
}

} // namespace l0op
```

- [ ] **Step 6.3: Write L2 API header**

Create `ops/sample_permute/op_api/aclnn_sample_permute.h`:

```cpp
/**
 * @file aclnn_sample_permute.h
 * @brief ACLNN L2 API for SamplePermute operator
 */

#ifndef ACLNN_SAMPLE_PERMUTE_H_
#define ACLNN_SAMPLE_PERMUTE_H_

#include "aclnn/aclnn_base.h"

#ifndef ACLNN_API
#define ACLNN_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

ACLNN_API aclnnStatus aclnnSamplePermuteCustomGetWorkspaceSize(
    const aclTensor *x,
    const aclTensor *y,
    uint64_t *workspaceSize,
    aclOpExecutor **executor);

ACLNN_API aclnnStatus aclnnSamplePermuteCustom(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);

#ifdef __cplusplus
}
#endif

#endif // ACLNN_SAMPLE_PERMUTE_H_
```

- [ ] **Step 6.4: Write L2 API implementation**

Create `ops/sample_permute/op_api/aclnn_sample_permute.cpp`:

```cpp
/**
 * @file aclnn_sample_permute.cpp
 * @brief ACLNN L2 API implementation for SamplePermute
 */

#include "aclnn_sample_permute.h"
#include "sample_permute.h"
#include "aclnn_kernels/contiguous.h"
#include "aclnn_kernels/common/op_error_check.h"
#include "opdev/op_log.h"
#include "opdev/op_dfx.h"
#include "opdev/common_types.h"
#include "opdev/data_type_utils.h"
#include "opdev/make_op_executor.h"
#include "opdev/platform.h"

using namespace op;

#define ACLNN_MAX_SHAPE_RANK 8

static const std::initializer_list<op::DataType> AICORE_DTYPE_SUPPORT_LIST = {
    DataType::DT_FLOAT, DataType::DT_BF16
};

static bool CheckNotNull(const aclTensor* x, const aclTensor* y)
{
    OP_CHECK_NULL(x, return false);
    OP_CHECK_NULL(y, return false);
    return true;
}

static bool CheckDtypeValid(const aclTensor* x)
{
    if (!CheckType(x->GetDataType(), AICORE_DTYPE_SUPPORT_LIST)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID,
                "Dtype not supported: dtype=%d. Supported: FLOAT, BF16.",
                static_cast<int>(x->GetDataType()));
        return false;
    }
    return true;
}

static bool CheckShape(const aclTensor* x)
{
    OP_CHECK_MAX_DIM(x, ACLNN_MAX_SHAPE_RANK, return false);
    return true;
}

static aclnnStatus CheckParams(const aclTensor* x, const aclTensor* y)
{
    if (!CheckNotNull(x, y)) {
        OP_LOGE(ACLNN_ERR_PARAM_NULLPTR, "CheckNotNull failed");
        return ACLNN_ERR_PARAM_NULLPTR;
    }
    if (!CheckDtypeValid(x)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "CheckDtypeValid failed");
        return ACLNN_ERR_PARAM_INVALID;
    }
    if (!CheckShape(x)) {
        OP_LOGE(ACLNN_ERR_PARAM_INVALID, "CheckShape failed");
        return ACLNN_ERR_PARAM_INVALID;
    }
    return ACLNN_SUCCESS;
}

extern "C" aclnnStatus aclnnSamplePermuteCustomGetWorkspaceSize(
    const aclTensor* x,
    const aclTensor* y,
    uint64_t* workspaceSize,
    aclOpExecutor** executor)
{
    auto uniqueExecutor = CREATE_EXECUTOR();
    CHECK_RET(uniqueExecutor.get() != nullptr, ACLNN_ERR_INNER_CREATE_EXECUTOR);

    auto ret = CheckParams(x, y);
    CHECK_RET(ret == ACLNN_SUCCESS, ret);

    if (x->IsEmpty()) {
        *workspaceSize = 0;
        uniqueExecutor.ReleaseTo(executor);
        return ACLNN_SUCCESS;
    }

    auto xContiguous = l0op::Contiguous(x, uniqueExecutor.get());
    CHECK_RET(xContiguous != nullptr, ACLNN_ERR_INNER_NULLPTR);

    auto result = l0op::SamplePermuteCustom(xContiguous, uniqueExecutor.get());
    CHECK_RET(result != nullptr, ACLNN_ERR_INNER_NULLPTR);

    auto viewCopyY = l0op::ViewCopy(result, y, uniqueExecutor.get());
    CHECK_RET(viewCopyY != nullptr, ACLNN_ERR_INNER_NULLPTR);

    *workspaceSize = uniqueExecutor->GetWorkspaceSize();
    uniqueExecutor.ReleaseTo(executor);
    return ACLNN_SUCCESS;
}

extern "C" aclnnStatus aclnnSamplePermuteCustom(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream)
{
    return CommonOpExecutorRun(workspace, workspaceSize, executor, stream);
}
```

- [ ] **Step 6.5: Commit**

```bash
git add ops/sample_permute/op_api/
git commit -m "feat(sample_permute): add ACLNN L0/L2 API layer"
```

---

### Task 7: CMakeLists.txt and build configuration

**Files:**
- Create: `ops/sample_permute/CMakeLists.txt`

- [ ] **Step 7.1: Write CMakeLists.txt**

Create `ops/sample_permute/CMakeLists.txt`:

```cmake
cmake_minimum_required(VERSION 3.16.0)
project(sample_permute_op_prj)
find_package(ASC REQUIRED)

set(ARCH32_COMPUTE_UNITS ascend910b)

if(NOT DEFINED ASCEND_COMPUTE_UNIT OR ASCEND_COMPUTE_UNIT STREQUAL "")
    set(ASCEND_COMPUTE_UNIT ${ARCH32_COMPUTE_UNITS})
endif()
set(package_name sample_permute_custom)

npu_op_package(${package_name}
    TYPE RUN
    CONFIG
        INSTALL_PATH ${CMAKE_BINARY_DIR}
)

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/op_host")
    add_subdirectory(op_host)
endif()

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/op_kernel")
    add_subdirectory(op_kernel)
endif()

message(WARNING "cmake 'make' does NOT build kernel binary by default. Use: bash build.sh --soc=<soc>")
```

- [ ] **Step 7.2: Commit**

```bash
git add ops/sample_permute/CMakeLists.txt
git commit -m "feat(sample_permute): add build configuration"
```

---

### Task 8: Final review and integration test

- [ ] **Step 8.1: Verify all files are present**

```bash
find ops/sample_permute -type f | sort
```

Expected output should list all files from the file structure above.

- [ ] **Step 8.2: Review complete operator against design spec**

Verify the implementation matches `docs/superpowers/specs/2026-04-03-sample-permute-design.md`:
- Input: x [m,n] fp32/bf16
- Output: y [n,m] uint8
- Computation: transpose + clamp + scale + round + cast
- Multi-core by output rows
- UB chunking when m is large

- [ ] **Step 8.3: Final commit with all remaining files**

```bash
git add ops/sample_permute/
git commit -m "feat(sample_permute): complete operator implementation"
```
