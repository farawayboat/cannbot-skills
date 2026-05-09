# Add 310P3 Operator Test Cases

## Overview

This skill guides the process of adding test cases for new operators in the 310P3 architecture. The 310P3 test framework follows a similar structure to a2a3/a5, but with architecture-specific compilation options and dependencies.

## Key Differences Between 310P3 and a2a3/a5

### Compilation Options
- **310P3**: Uses `--cce-aicore-arch=dav-m200` with `-DREGISTER_BASE` flag
- **a2a3**: Uses `--cce-aicore-arch=dav-c220-vec` or `dav-c220-cube`
- **a5**: Uses `--cce-aicore-arch=dav-c220-mix` for mixed mode

### Header Dependencies
- **310P3**: Requires `#include "kernel_operator.h"` for AscendC support
- **a2a3/a5**: Standard PTO headers only

### Runtime Libraries
- **310P3 sim mode**: Links `runtime_camodel`
- **310P3 npu mode**: Links `ai_runtime` and `runtime`
- **a2a3/a5**: Standard runtime libraries

## Step-by-Step Process

### Step 1: Create Test Case Directory Structure

Create the test case directory under `tests/npu/310p3/src/st/testcase/<operator_name>/`:

```
tests/npu/310p3/src/st/testcase/<operator_name>/
├── CMakeLists.txt        # Build configuration
├── gen_data.py          # Golden data generation script
├── main.cpp             # Test harness with Google Test
└── <operator>_kernel.cpp # Operator kernel implementation
```

### Step 2: Create CMakeLists.txt

Create a minimal `CMakeLists.txt` in the test case directory. Choose the appropriate function based on operator type:

```cmake
# For vector operators (most common)
pto_vec_st(<operator_name>)

# For cube/matrix operators (like tmatmul)
pto_cube_st(<operator_name>)

# For mixed operators
pto_mix_st(<operator_name>)
```

**Example for tadd:**
```cmake
# --------------------------------------------------------------------------------
# Copyright (c) 2025 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# --------------------------------------------------------------------------------

pto_vec_st(tadd)
```

**Note**: Reference `tests/npu/a2a3/src/st/testcase/<operator_name>/CMakeLists.txt` for existing operators.

### Step 3: Create gen_data.py

Create a Python script to generate golden test data. The script should:

1. Define a parameter class with test case configurations
2. Implement golden data computation using NumPy
3. Save inputs and outputs to binary files
4. Follow the naming convention: `T<Operator>Test.case_<dtype>_<tile_shape>_<valid_shape>`

**Key Components:**
```python
class T<Operator>Params:
    def __init__(self, dtype, gm_row, gm_col, tile_row, tile_col, valid_row, valid_col):
        self.dtype = dtype
        self.tile_row = tile_row
        self.tile_col = tile_col
        self.valid_row = valid_row
        self.valid_col = valid_col

def gen_golden_data_<operator>(case_name, param):
    # Generate input data
    # Compute golden output
    # Save to binary files
    input1.tofile("input1.bin")
    input2.tofile("input2.bin")
    golden.tofile("golden.bin")
```

**Reference**: Copy from `tests/npu/a2a3/src/st/testcase/<operator_name>/gen_data.py` and adapt for 310P3 specific tile sizes if needed.

### Step 4: Create main.cpp

The main.cpp file implements the test harness using Google Test framework. Key structure:

1. **Test Fixture**: Define test class inheriting from `testing::Test`
2. **Helper Function**: Implement `GetGoldenDir()` to locate test data
3. **Launch Function Template**: Declare kernel launch function
4. **Test Function Template**: Implement generic test logic with ACL runtime
5. **Test Cases**: Define specific test instantiations

**Essential Code Structure:**
```cpp
#include "test_common.h"
#include "acl/acl.h"
#include <gtest/gtest.h>

using namespace std;
using namespace PtoTestCommon;

class T<OPERATOR>Test : public testing::Test {
protected:
    void SetUp() override {}
    void TearDown() override {}
};

std::string GetGoldenDir() {
    const testing::TestInfo *testInfo = testing::UnitTest::GetInstance()->current_test_info();
    const std::string caseName = testInfo->name();
    std::string suiteName = testInfo->test_suite_name();
    std::string fullPath = "../" + suiteName + "." + caseName;
    return fullPath;
}

template <typename T, int kTRows_, int kTCols_, int vRows, int vCols>
void LaunchT<OPERATOR>(T *out, T *src0, T *src1, void *stream);

template <typename T, int kTRows_, int kTCols_, int vRows, int vCols>
void test_<operator>() {
    // 1. Initialize ACL runtime
    aclInit(nullptr);
    aclrtSetDevice(0);
    aclrtStream stream;
    aclrtCreateStream(&stream);
    
    // 2. Allocate memory
    // 3. Load golden data
    // 4. Execute kernel
    // 5. Compare results
    // 6. Cleanup
}

TEST_F(T<OPERATOR>Test, case_<dtype>_<tile_shape>_<valid_shape>) {
    test_<operator><type, params...>();
}
```

**Reference**: Use `tests/npu/a2a3/src/st/testcase/<operator_name>/main.cpp` as template.

### Step 5: Create Kernel Implementation (<operator>_kernel.cpp)

This file contains the actual operator kernel implementation using PTO instructions.

**Critical for 310P3**: Must include AscendC header:
```cpp
// [AscendC Supported] Add AscendC Header.
#include "kernel_operator.h"
#include <pto/pto-inst.hpp>
#include <pto/common/constants.hpp>
#include "acl/acl.h"

using namespace pto;

template <typename T, int kTRows_, int kTCols_, int vRows, int vCols>
__global__ AICORE void runT<OPERATOR>(__gm__ T __out__ *out, __gm__ T __in__ *src0, __gm__ T __in__ *src1) {
    // Tile and GlobalTensor declarations
    // PTO instruction calls
    // Example:
    using TileData = Tile<TileType::Vec, T, kTRows_, kTCols_, BLayout::RowMajor, -1, -1>;
    using DynShapeDim5 = Shape<1, 1, 1, vRows, vCols>;
    using DynStridDim5 = Stride<1, 1, 1, kTCols_, 1>;
    using GlobalData = GlobalTensor<T, DynShapeDim5, DynStridDim5>;
    
    // Implement kernel logic using PTO instructions
}

template <typename T, int kTRows_, int kTCols_, int vRows, int vCols>
void LaunchT<OPERATOR>(T *out, T *src0, T *src1, void *stream) {
    // Handle aclFloat16 conversion
    if constexpr (std::is_same_v<T, aclFloat16>)
        runT<OPERATOR><half, kTRows_, kTCols_, vRows, vCols>
            <<<1, nullptr, stream>>>((half *)(out), (half *)(src0), (half *)(src1));
    else
        runT<OPERATOR><T, kTRows_, kTCols_, vRows, vCols><<<1, nullptr, stream>>>(out, src0, src1);
}

// Explicit template instantiations for each test case
template void LaunchT<OPERATOR><float, ...>(float *out, float *src0, float *src1, void *stream);
template void LaunchT<OPERATOR><int32_t, ...>(int32_t *out, int32_t *src0, int32_t *src1, void *stream);
// ... more instantiations
```

**Reference**: Use `tests/npu/a2a3/src/st/testcase/<operator_name>/<operator>_kernel.cpp` as template, but **ADD** the AscendC header.

### Step 6: Update testcase/CMakeLists.txt

Add the new operator to the `ALL_TESTCASES` list in `tests/npu/310p3/src/st/testcase/CMakeLists.txt`:

```cmake
set(ALL_TESTCASES
    tadd
    <new_operator>  # Add your new operator here
)
```

The list should be in alphabetical order for maintainability.

### Step 7: Update Build and Run Scripts (if needed)

The build and run scripts should already support 310P3 through the `-v 310p3` flag. Verify in:
- `tests/script/build_st.py`: Should have `310p3` case handling
- `tests/script/run_st.py`: Should have `310p3` case handling
- `tests/run_st.sh`: Should have `--310p3` option

### Step 8: Update Validation Scripts (if needed)

Add 310p3 support to validation scripts if not already present:
- `tests/validate_op_coverage.py`
- `tests/validate_testcase_names.py`

### Step 9: MUST Execute Hardware Testing

**CRITICAL REQUIREMENT**: After creating a new operator test case, you MUST execute the test on actual 310P3 hardware to validate correctness. This is mandatory, not optional.

**Testing Sequence (REQUIRED)**:
1. First test on simulator to verify basic functionality
2. Then MUST test on hardware (NPU) to ensure real-world correctness
3. All test cases must pass on both simulator and hardware

**Why Hardware Testing is Mandatory**:
- Simulator may not catch all hardware-specific issues
- Memory layout and timing differ between sim and hardware
- Certain hardware features only work correctly on actual NPU
- Validates that the operator works in production environment

## Testing the New Test Case

### Generate Golden Data
```bash
cd tests/npu/310p3/src/st/testcase/<operator_name>
python3 gen_data.py

# Verify generated data files exist
ls TADDSTest.case1/
# Should see: input.bin, divider.bin, golden.bin
```

### Build the Test
```bash
# From repository root
python3 tests/script/build_st.py -r sim -v 310p3 -t <operator_name>

# Verify build artifacts
ls tests/npu/310p3/src/st/build/bin/
ls tests/npu/310p3/src/st/build/lib/
```

### Run on Simulator (Required First Step)
```bash
# Run all test cases for the operator
python3 tests/script/run_st.py -r sim -v 310p3 -t <operator_name>

# Run specific test case
python3 tests/script/run_st.py -r sim -v 310p3 -t <operator_name> -g T<OPERATOR>Test.case_<dtype>_<shape>
```

### Run on Hardware (MANDATORY Second Step)
```bash
# MUST run on actual 310P3 hardware
python3 tests/script/run_st.py -r npu -v 310p3 -t <operator_name>

# MUST run all test cases on hardware
python3 tests/script/run_st.py -r npu -v 310p3 -t <operator_name> -g T<OPERATOR>Test.case*

# Verify all tests pass with exit code 0
echo $?  # Should output 0
```

**Hardware Testing Requirements**:
- Ensure 310P3 device is available and properly configured
- Set `ASCEND_HOME_PATH` environment variable correctly
- Verify device status with `npu-smi info` command
- All test cases must pass on hardware before considering the operator complete

## Common Pitfalls

1. **Missing AscendC Header**: 310P3 requires `#include "kernel_operator.h"` in kernel files
2. **Wrong Compilation Arch**: Must use `dav-m200` for 310P3, not `dav-c220-*`
3. **Missing REGISTER_BASE**: Must include `-DREGISTER_BASE` flag
4. **Wrong Test Case Name**: Must match `T<OPERATOR>Test.case_*` pattern
5. **Incorrect Tile Sizes**: Verify tile sizes are supported by 310P3 hardware

## Verification Checklist

- [ ] Created test case directory structure
- [ ] CMakeLists.txt uses correct function (pto_vec_st/pto_cube_st/pto_mix_st)
- [ ] gen_data.py generates correct golden data
- [ ] main.cpp follows Google Test pattern
- [ ] Kernel file includes AscendC header
- [ ] Template instantiations match test cases
- [ ] Added to ALL_TESTCASES in testcase/CMakeLists.txt
- [ ] Generated golden data files exist in all test case directories
- [ ] Build succeeds on simulator
- [ ] **[MANDATORY] Tests pass on simulator**
- [ ] **[MANDATORY] Tests pass on 310P3 hardware (NOT optional)**
- [ ] All test cases pass on both simulator and hardware
- [ ] No runtime errors or warnings on hardware execution

## Reference Files

- **310P3 Example**: `tests/npu/310p3/src/st/testcase/tadd/`
- **a2a3 Reference**: `tests/npu/a2a3/src/st/testcase/<operator_name>/`
- **Build Scripts**: `tests/script/build_st.py`, `tests/script/run_st.py`
- **CMakeLists Reference**: `tests/npu/310p3/src/st/CMakeLists.txt`, `tests/npu/310p3/src/st/testcase/CMakeLists.txt`

## Additional Notes

- Always test on CPU simulator first before running on 310P3
- Use `--clean` flag when building to ensure fresh compilation
- Check `ASCEND_HOME_PATH` environment variable is set correctly
- For operators with multiple variants (vec/cube/mix), create separate test directories if needed
- Follow naming convention: `t<operator>` for PTO operators (e.g., `tadd`, `tmatmul`, `tload`)

## Summary of Key Findings from Commit 5b7ea937

Through analyzing commit 5b7ea937 (新增310P3 TAdd测试框架及用例), we identified these core points:

1. **Directory structure** is identical to a2a3 (4 files: CMakeLists.txt, gen_data.py, main.cpp, kernel.cpp)
2. **File content** can be copied from a2a3, but must add `#include "kernel_operator.h"` to kernel.cpp
3. **Compilation options** must use 310P3-specific `dav-m200` and `REGISTER_BASE`
4. **CMakeLists functions** uniformly use `pto_vec_st/pto_cube_st/pto_mix_st`
5. **Test execution** uses `-v 310p3` parameter to distinguish architecture

Recommended implementation flow:
1. Copy the same operator directory from a2a3
2. Add AscendC header file to kernel.cpp
3. Update testcase list in testcase/CMakeLists.txt
4. Test and validate