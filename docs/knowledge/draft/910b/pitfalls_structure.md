# Structure / Build / CMake Pitfalls (ascend910b)

@platform: ascend910b
@topic: structure, build, cmake, binary

> Extracted from `common_pitfalls.md`. Original section numbers preserved for cross-reference.

---

<!-- @agents: impl,comp,val @topic: memory_alignment @platform: all -->
<!-- @keywords: 对齐, alignment, 32B, ALIGN_NUM, RoundUp, CeilDiv, UB -->
## 1. Memory Alignment

### 1.1 32-byte alignment requirement

UB memory access requires **32-byte alignment** (ONE_BLK_SIZE = 32). All DataCopy operations must satisfy this for both address and size. Ascend910B UB capacity is 192KB (see `hardware_spec.md` section 3).

```cpp
// Correct: align to 32 bytes
constexpr uint32_t BLOCK_SIZE = 32;
uint32_t alignedCount = (count * sizeof(T) + BLOCK_SIZE - 1) / BLOCK_SIZE * BLOCK_SIZE / sizeof(T);

// Common alignment macro
#define ALIGN_UP_32B_ELEMENTS(count, T) \
    (((count) * sizeof(T) + 31) / 32 * 32 / sizeof(T))
```

### 1.2 Alignment element counts per dtype

| dtype | bytes | min elements for 32B alignment |
|-------|-------|-------------------------------|
| float | 4 | 8 |
| half/bf16 | 2 | 16 |
| int8/uint8 | 1 | 32 |
| int32 | 4 | 8 |
| int64 | 8 | 4 |

### 1.3 Common errors

```cpp
// Error: DataCopy count not aligned
DataCopy(dstLocal, srcGm, rawCount);  // if rawCount * sizeof(T) is not a multiple of 32

// Correct: align first
uint32_t alignedCount = (rawCount + blockLen - 1) / blockLen * blockLen;
DataCopy(dstLocal, srcGm, alignedCount);
```

<!-- /SS1 -->

---

<!-- @agents: impl,comp,val,ttk @topic: example @platform: all -->
<!-- @keywords: example, test_aclnn, GetShapeSize, hostData, shape, 测试数据 -->
## 5. Example Pitfalls

### 5.1 Shape and data allocation must match exactly

The shape in `aclCreateTensor` determines device memory requirements. `hostData` size must match. Mismatch causes `aclrtMemcpy` to access out of bounds, triggering driver errors (e.g., `Get_user_pages_fast fail`, error 107017).

```cpp
// Error: shape needs 32768 elements but only 2048 allocated
std::vector<int64_t> shape = {128, 8, 8, 8};   // 128*8*8*8 = 32768
std::vector<float> hostData(2048, 1.0f);         // not enough!

// Correct: keep consistent
std::vector<int64_t> shape = {128, 8, 8, 8};
std::vector<float> hostData(32768, 1.0f);         // 128*8*8*8 = 32768
```

**Check**: After generating example, verify `GetShapeSize(shape) == hostData.size()`. Same for output tensors.

### 5.2 build.sh --run_example link issues

`compile_eager_example` may fail linking `-lnnopbase` due to transitive dependencies. Use manual g++ compilation with rpath:

```bash
g++ -std=c++17 -O2 \
    -I${ASCEND_HOME_PATH}/include \
    -I${ASCEND_HOME_PATH}/opp/vendors/<vendor>/op_api/include \
    -L${ASCEND_HOME_PATH}/lib64 \
    -L${ASCEND_HOME_PATH}/opp/vendors/<vendor>/op_api/lib \
    -Wl,-rpath=${ASCEND_HOME_PATH}/lib64 \
    test_aclnn_xxx.cpp \
    -lascendcl -lnnopbase -lopapi_<vendor> -o test_aclnn_xxx
```

The `-Wl,-rpath` parameter is critical -- without it the shared library may not be found at runtime.

### 5.3 Do not hardcode attribute enum values

`_def.cpp` and tiling must use **macro/enum names** for dtype enums (e.g., `ge::DT_FLOAT16`, `ge::DT_BF16`), never hardcoded numbers.

```cpp
// Error: hardcoded enum value
if (dstType == 28) {  // 28 is what? Actually 28 != DT_BF16!

// Correct: use ge:: namespace enums
if (dstType == ge::DT_BF16) {
```

**CANN DataType enum quick reference** (ge:: namespace):

| Enum | Value | ACL equivalent | Description |
|------|-------|---------------|-------------|
| `ge::DT_FLOAT` | 0 | `ACL_FLOAT` | float32 |
| `ge::DT_FLOAT16` | 1 | `ACL_FLOAT16` | half |
| `ge::DT_INT8` | 2 | `ACL_INT8` | int8 |
| `ge::DT_INT32` | 3 | `ACL_INT32` | int32 |
| `ge::DT_UINT8` | 4 | `ACL_UINT8` | uint8 |
| `ge::DT_INT16` | 6 | `ACL_INT16` | int16 |
| `ge::DT_UINT16` | 7 | `ACL_UINT16` | uint16 |
| `ge::DT_UINT32` | 8 | `ACL_UINT32` | uint32 |
| `ge::DT_INT64` | 9 | `ACL_INT64` | int64 |
| `ge::DT_UINT64` | 10 | `ACL_UINT64` | uint64 |
| `ge::DT_DOUBLE` | 11 | `ACL_DOUBLE` | double |
| `ge::DT_BOOL` | 12 | `ACL_BOOL` | bool |
| `ge::DT_BF16` | 27 | `ACL_BF16` | bfloat16 |
| `ge::DT_INT4` | 29 | `ACL_INT4` | int4 |
| `ge::DT_UINT1` | 30 | `ACL_UINT1` | uint1 |
| `ge::DT_COMPLEX64` | 32 | `ACL_COMPLEX64` | complex64 |
| `ge::DT_COMPLEX128` | 33 | `ACL_COMPLEX128` | complex128 |

**Principle**: Always use `ge::DT_*` enum macros, never guess numeric values.

<!-- /SS5 -->

---

<!-- @agents: impl,comp,val @topic: build @platform: all -->
<!-- @keywords: build, 编译, kernel binary, .o, build_out, 静默成功, 161001 -->
## 6. Build Pitfalls

### 6.0 Build system "silent success" trap

The build system reports `[SUCCESS] Build package success!` even when kernel binary (OPC) compilation fails. Host-side compilation success is sufficient for packaging; missing kernel binaries are marked `will ignore`.

**Symptom**:
```
[ERROR] [MyOp]build_binary_opc_gen_task failed with ErrorCode[2].
[ERROR] op:MyOp do not get the opc info from ...tmp.csv, will ignore
[SUCCESS] Build package success!   <-- misleading! kernel binary was NOT generated
```

**Prevention**:
1. After compilation, check kernel binary existence: `find build/ -name "*.o" | grep -i <op_name>`
2. If no `.o` files, check `[ERROR]` lines in build log
3. When debugging kernel compilation, **always clean build first**: `rm -rf build build_out`

### 6.1 ExtendCfgInfo filename

`_def.cpp` `ExtendCfgInfo("opFile.value", "xxx")` must point to an actual file under `op_kernel/` (without .cpp suffix):

```cpp
// _def.cpp
.ExtendCfgInfo("opFile.value", "leaky_relu");
// File op_kernel/leaky_relu.cpp must exist
```

### 6.2 CMakeLists OPTYPE

`OPTYPE` in CMakeLists.txt must match directory name and `OP_ADD()` class name (lowercased first letter):

```cmake
# Directory: leaky_relu/
# _def.cpp: OP_ADD(LeakyRelu);
# CMakeLists:
add_modules_sources(HOSTNAME ${HOSTNAME} OPTYPE leaky_relu ACLNNTYPE aclnn ...)
```

### 6.3 ops-nn op_host/CMakeLists.txt must not be omitted

ops-nn build entry is `op_host/CMakeLists.txt` (registers the operator via `add_modules_sources`). Missing it causes the build system to **silently skip** the operator.

```
<op_name>/
+-- CMakeLists.txt              # generic traversal (required)
+-- op_host/
    +-- CMakeLists.txt          # REQUIRED! operator registration entry
    +-- <op_name>_def.cpp
    +-- ...
```

`op_host/CMakeLists.txt` content:
```cmake
add_modules_sources(HOSTNAME ${OPHOST_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE <op_name> ACLNNTYPE aclnn)
```

Also ensure `config/<soc>/` has `_simplified_key.ini` -- easily overlooked.

### 6.4 New directories need parent CMakeLists update

New operator category directories require `add_subdirectory()` in the parent CMakeLists.txt.

### 6.6 CI operator registration list not updated

**Severity**: Compilation error (100% reproducible)

New operators must be registered in the CI build system's operator list file, otherwise `build.sh` reports `does not configed op: <op_name>`.

**Location**: `scripts/ci/<soc>/ops_<repo>_operator_list.yaml`

### 6.7 schMode bit width insufficient

**Severity**: Compilation error

`ASCENDC_TPL_UINT_DECL(schMode, N, ...)` bit width `N` must represent all possible schMode values.

| dtype count | max schMode value | required bits |
|------------|-------------------|---------------|
| 1-2 | 0-1 | 1 |
| 3-4 | 2-3 | 2 |
| 5-8 | 4-7 | 3 |

### 6.10 ASCENDC_TPL_ARGS_DECL full compilation trap (fatal)

**Severity**: Compilation error (all types fail)

`ASCENDC_TPL_ARGS_DECL` macro instantiates **all listed schMode values as separate template variants** at compile time. If any one schMode's template specialization fails to compile, **the entire operator compilation fails** -- even if other schMode types compile fine.

**Symptom**: Compile log shows type errors for one dtype (e.g., `the 1st parameter maybe need a type '__ubuf__ half *'`), but fp16, fp32 etc. are actually fine. Appears as "all types broken" when only the unsupported type caused the failure.

```cpp
// Error: listed 7 schMode values, int16(4)/int64(6) unsupported for AscendC::Abs on ascend910b
ASCENDC_TPL_ARGS_DECL(Abs,
    ASCENDC_TPL_UINT_DECL(schMode, 3,
    ASCENDC_TPL_UI_LIST,
    0, 1, 2, 3, 4, 5, 6),);  // compiler instantiates ALL 7 templates

// Correct: only list hardware-supported types
ASCENDC_TPL_ARGS_DECL(Abs,
    ASCENDC_TPL_UINT_DECL(schMode, 2,
    ASCENDC_TPL_UI_LIST,
    0, 1, 2),);  // fp16=0, fp32=1, bf16=2, only 3 types
```

**Four-file consistency rule** (must synchronize):
```
tiling_key.h schMode list
  <-> consistent
binary.json dtype entries
  <-> consistent
tiling_pipeline.cpp supportedDtype set
  <-> consistent
kernel .cpp if constexpr branches
```

### 6.11 membase bf16 must use independent Cast class

**Severity**: Compilation error

On ascend910b membase, most unary vector APIs (e.g., `AscendC::Abs`, `AscendC::Floor`) **do not directly support bfloat16_t**. Must create an independent Bf16Op class implementing Cast bf16->fp32 -> compute -> Cast fp32->bf16.

```cpp
// Correct: independent Bf16 processing class
template <typename T>
class AbsBf16Op {
public:
    __aicore__ inline void Compute() {
        LocalTensor<bfloat16_t> xLocal = inputQueue.DeQue<bfloat16_t>();
        LocalTensor<float> tmpLocal = tmpBuf.Get<float>();
        LocalTensor<bfloat16_t> yLocal = outputQueue.AllocTensor<bfloat16_t>();

        Cast(tmpLocal, xLocal, RoundMode::CAST_NONE, dataLen);     // bf16 -> fp32
        Abs(tmpLocal, tmpLocal, dataLen);                           // fp32 domain
        Cast(yLocal, tmpLocal, RoundMode::CAST_RINT, dataLen);     // fp32 -> bf16
        outputQueue.EnQue(yLocal);
    }
private:
    TBuf<TPosition::VECCALC> tmpBuf;  // fp32 temp space
};
```

**Kernel entry dispatch**:
```cpp
if constexpr (TILING_KEY_IS(0)) {       // fp16
    AbsOp<half> op;
} else if constexpr (TILING_KEY_IS(1)) { // fp32
    AbsOp<float> op;
} else if constexpr (TILING_KEY_IS(2)) { // bf16
    AbsBf16Op<bfloat16_t> op;            // use independent class
}
```

**UB memory budget**: Bf16Op class needs extra fp32 tmpBuf, ~1.5-2x memory of normal types. Tiling must estimate separately for bf16 path.

### 6.8 binary.json missing attrs field causes parameter misalignment

**Severity**: Compilation error (OPC tool failure)

When `_def.cpp` declares `Attr()` (REQUIRED or OPTIONAL), `binary.json` must include matching `attrs` array. Otherwise OPC parameter passing is misaligned:

```
parameter[rows]'s type should be [<class 'int'>], but actually is [str]
```

### 6.9 Kernel entry function name must match operator name

**Severity**: Compilation error (kernel binary generation failure)

The kernel entry function name must be the **snake_case** form of the operator name. `opFile.value` specifies the **source filename**, but the build framework looks for the kernel entry function name matching the **operator name**.

```cpp
// Correct: function name = operator name (snake_case)
void leaky_relu(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling) { ... }
```

### 6.12 config/ directory must be under op_host/ (fatal)

**Severity**: Compilation error

`config/` directory (containing `_binary.json` and `_simplified_key.ini`) must be under `op_host/config/`, **not** the operator root directory.

```
# Correct:
<op_name>/
+-- op_host/
    +-- config/       <-- correct
    |   +-- ascend910b/
    |       +-- <op>_binary.json
    |       +-- <op>_simplified_key.ini
    +-- ...
```

### 6.13 Class name and directory name must match (OPC path resolution)

**Severity**: Compilation error (kernel binary generation failure)

OPC uses the **lowercase form of the class name** to derive the kernel source file path. `snake_case(ClassName)` must equal `op_name` (directory name).

### 6.14 -Werror: all parameters must be used

**Severity**: Compilation error

The build system uses `-Werror`. Most common violation is unused `context` parameter in `TilingParse`. Use `(void)context;` to suppress, or properly fill CompileInfo.

<!-- /SS6 -->

---

<!-- @agents: impl,comp @topic: host_includes @platform: ascend910b -->
<!-- @keywords: include, 头文件, aclnn, op_host, kernel_operator.h -->
## 9. Host Code Required Include Files

### 9.1 infershape.cpp required includes

```cpp
#include "register/op_def_registry.h"  // InferShape registration macros, Shape operations
```

Do not use `using namespace Ops::Base;` unless confirmed available via included headers.

### 9.3 pipeline tiling required includes

membase tiling mode's `_tiling_pipeline.h` must include `<cstdint>` to declare int64_t/uint64_t types.

The `_tiling.cpp` (pipeline) typically requires:

```cpp
#include "<op>_tiling.h"
#include "tiling/tiling_api.h"           // Tiling framework API
#include "tiling/platform/platform_ascendc.h"  // Platform info query
#include "register/op_def_registry.h"    // Registration macros
#include "register/tilingdata_base.h"    // TilingData base class
```

If using `ge::graphStatus`, `ge::TypeUtils`, also add `#include <graph/utils/type_utils.h>`.
If using `int64_t`, `uint64_t`, also add `#include <cstdint>`.

<!-- /SS9 -->

---

<!-- @agents: impl,comp,val @topic: cmake @platform: all -->
<!-- @keywords: CMakeLists, cmake, add_modules_sources, SUPPORT_COMPUTE_UNIT, AddConfig -->
## 10. CMakeLists.txt Build Specification

### 10.1 op_host/CMakeLists.txt required content

`op_host/CMakeLists.txt` must contain `add_modules_sources()` macro call, otherwise the operator is not recognized by the build system.

```cmake
add_modules_sources(
    HOSTNAME ${HOSTNAME}
    OPTYPE "MyOp"
    ACLNNTYPE "aclnn"
    COMPUTE_UNIT "ascend910b"
    TILING_DIR "pipeline"
    INFERSHAPE_FILES op_host/my_op_infershape.cpp
    TILING_FILES op_host/pipeline/my_op_tiling_pipeline.cpp
    CONFIG_FILES
        op_host/config/ascend910b/my_op_binary.json
)
```

### 10.2 CMakeLists.txt comment syntax

CMakeLists.txt uses `#` comments. **Never** use C/C++ style comments (`//` or `/* */`).

### 10.3 OPTYPE and ACLNNTYPE must correspond one-to-one

### 10.4 aclnn autogen file empty or missing (autogen failure)

**Severity**: Fatal compilation error

**Symptom**: `c++: fatal error: no input files` with target `autogen/aclnn_<op_name>.cpp.o`. The aclnn code generator failed to produce the aclnn interface wrapper.

**Prevention**:
- If `op_host/CMakeLists.txt` exists, its OPTYPE/ACLNNTYPE/COMPUTE_UNIT/TILING_DIR must be fully consistent with the root CMakeLists.txt, or delete `op_host/CMakeLists.txt` (let root manage everything)
- Avoid defining add_modules_sources in both root and op_host CMakeLists.txt

### 10.5 ops-nn / ops-cv / ops-transformer must not use `add_all_modules_sources`

**Severity**: Compilation error (100% reproducible)

`add_all_modules_sources()` is ops-math exclusive. Other repos must use `add_modules_sources()` with `HOSTNAME` parameter:

```cmake
# Error: in ops-nn
add_all_modules_sources(...)        # CMake error: unknown macro

# Correct: in ops-nn
add_modules_sources(
    HOSTNAME ${HOSTNAME}
    OPTYPE <OpName>
    ACLNNTYPE aclnn
)
```

<!-- /SS10 -->

---

<!-- @agents: impl,comp @topic: compile_isolation @platform: all -->
<!-- @keywords: 编译隔离, kernel, host, 同时编译, 交叉引用 -->
## 11. Kernel and Host Compilation Isolation

### 11.1 DAG headers should not use `using namespace AscendC`

DAG headers (`_dag.h`) may be included by host-side tiling code. Host side has no AscendC namespace. Use fully qualified names or `Vec::` prefix.

### 11.2 Never include host headers in kernel code (fatal)

**Severity**: Compilation error (237+ errors, 100% reproducible)

All files under `op_kernel/` (`.cpp`, `.h`, `_struct.h`, etc.) are compiled by ccec. **Forbidden** to include `graph/types.h`.

```cpp
// Error: in op_kernel/ file
#include "graph/types.h"          // Fatal!
if (dtype == ge::DT_FLOAT) ...    // compilation failure

// Correct: pass type identifiers through TilingData
// in op_host/ tiling code:
tilingData.dtype = static_cast<uint32_t>(inputDesc->GetDataType());
// in op_kernel/ use integer values:
if (tilingData.dtype == 0) { /* DT_FLOAT */ }
```

### 11.2b membase kernel headers must declare AscendC namespace

membase (ascend910b) kernel `.h` and `.cpp` files using `TPipe`, `TQue`, `TBuf`, `GlobalTensor` etc. must add `using namespace AscendC;` or use fully qualified names:

```cpp
#include "kernel_operator.h"
using namespace AscendC;  // required

class KernelMyOp {
private:
    TPipe pipe;           // OK with using declaration
    TQue<QuePosition::VECIN, 1> queIn;
    TBuf<QuePosition::VECCALC> tmpBuf;
    GlobalTensor<float> inputGlobal;
};
```

### 11.3 `__CCE_KT_TEST__` conditional compilation isolation

When tiling code needs to include types from kernel headers, use `#ifdef __CCE_KT_TEST__` to isolate kernel-only code:
```cpp
#ifdef __CCE_KT_TEST__
// kernel-only code
#endif
```

### 11.4 Kernel-side TilingData must use plain struct (fatal)

**Severity**: Compilation error (100% reproducible)

`BEGIN_TILING_DATA_DEF` / `END_TILING_DATA_DEF` macros generate `private:` access specifiers and serialization methods that fail under ccec. **These macros are host-side only (`op_host/`).**

`op_kernel/` files (`_struct.h` or `_tiling_data.h`) must use plain C struct:

```cpp
// Error: in op_kernel/ using macros
BEGIN_TILING_DATA_DEF(MyTilingData)       // Fatal! ccec cannot compile

// Correct: in op_kernel/ using plain struct
struct MyTilingData {
    uint32_t totalLength;
    uint32_t tileNum;
    float alpha;
};
```

**Dual-file pattern** (Host and Kernel each define separately):
- `op_host/`: use `BEGIN_TILING_DATA_DEF` macros (for auto-serialization)
- `op_kernel/_struct.h`: use plain struct (field names and order must match)
- **Kernel-side struct name MUST differ from host-side** (e.g. `{ClassName}KernelTilingData`) to avoid redefinition conflict with `REGISTER_TILING_DATA_CLASS` (see §18)

### 11.5 OPC compilation staging breaks relative includes (fatal)

**Severity**: Compilation error (100% reproducible for ops-nn 910b)

OPC kernel compilation copies `op_kernel/` files to a staging directory (`build/tbe/ascendc/<op_name>/`). **Relative paths to `op_host/` (e.g. `#include "../../op_host/xxx_tiling.h"`) break** because the staging directory has no `../../op_host/` path.

```cpp
// Error: in op_kernel/xxx_tiling_data.h
#include "../../op_host/xxx_tiling.h"   // Fatal! Path invalid in staging dir

// Correct: define struct independently in op_kernel/_struct.h
struct XxxKernelTilingData { ... };      // No cross-directory includes
```

**OPC compilation chain** (ops-nn build system):
```
build.sh --soc=ascend910b
  → cmake (CMakeLists.txt)
    → Python compile_op()
      → copies op_kernel/*.{h,cpp} → build/tbe/ascendc/<op_name>/
      → ccec compiles from staging dir (op_host/ NOT in include path)
      → opc packages kernel binary
```

**Rule**: `op_kernel/` files must be self-contained. Never include `op_host/` headers. Use `GET_TILING_DATA_WITH_STRUCT` with a kernel-side struct instead.

### 11.6 CANN environment setup for OPC (fatal)

**Severity**: OPC failure ("Soc version is empty")

OPC kernel compilation requires full CANN environment variables. Use `set_env.sh` (root-level), NOT `bin/setenv.bash`:

```bash
# Read CANN path from config.yaml (cann.home field), then:
export ASCEND_HOME_PATH=<cann_home>
source "$ASCEND_HOME_PATH/set_env.sh"
```

`set_env.sh` sets: `ASCEND_HOME_PATH`, `ASCEND_OPP_PATH`, `TOOLCHAIN_HOME`, `PYTHONPATH`, `PATH`, `LD_LIBRARY_PATH`.

<!-- /SS11 -->

---

<!-- @agents: impl,comp,val @topic: binary_json @platform: all -->
<!-- @keywords: binary.json, tiling_key, 属性, attrs, schMode -->
## 13. binary.json Attribute Completeness

If `_def.cpp` defines attributes via `AddAttr()`, every compilation entry in `_binary.json` must include the attribute value. Otherwise: `Attr key:[xxx] is not exist in json`.

### 13.1 attrs field Schema (all platforms unified)

**Severity**: Compilation error (OPC tool failure)

binary.json attrs array must use **`dtype`** and **`value`** fields, **not** `type` and `defaultValue`. **Value must be a native JSON type**, not string-encoded.

```json
// Correct -- unified format for all platforms
"attrs": [
    {"name": "output_size", "dtype": "list_int", "value": []},
    {"name": "align_corners", "dtype": "bool", "value": false},
    {"name": "scales_h", "dtype": "float", "value": 0.0}
]
```

**Value must be native JSON type**:
| dtype | correct value | wrong value |
|-------|-------------|------------|
| `list_int` | `[]` or `[-1]` | `"[]"` or `"[-1]"` |
| `bool` | `false` / `true` | `"false"` / `"true"` |
| `float` | `0.0` | `"0.0"` |
| `int` | `0` | `"0"` |
| `string` | `"iof"` | (string type keeps quotes, no change needed) |

### 13.2 TilingData struct naming consistency (dual-platform operators)

**Severity**: CMake configuration error

Host-side and kernel-side TilingData struct names must match. CMake's `gen_ops_info.cmake` uses regex matching; mismatch causes regex parse failure.

<!-- /SS13 -->

---

<!-- @agents: impl,comp @topic: tiling_register @platform: all -->
<!-- @keywords: REGISTER_TILING_DATA_CLASS, 自动生成, tiling_data, 冲突 -->
## 18. REGISTER_TILING_DATA_CLASS Auto-Generation Conflict (Fatal)

**Severity**: Compilation error (redefinition, 100% reproducible)

When host-side tiling code uses `REGISTER_TILING_DATA_CLASS(OpName, TilingDataType)`, CANN build system **auto-generates** a same-named TilingData header for kernel compilation. If you also manually define a same-named struct in `op_kernel/`, you get a redefinition error.

```cpp
// Error: manual + auto dual definition
// op_host/<op>_tiling.cpp:
REGISTER_TILING_DATA_CLASS(L2Loss, L2LossTilingData)  // -> auto-generates kernel header

// op_kernel/l2loss_tiling_data.h:
struct L2LossTilingData { ... };  // -> conflicts with auto-generated!

// Correct: when using REGISTER_TILING_DATA_CLASS, do NOT manually define same-named struct in op_kernel/
// Kernel code uses GET_TILING_DATA(tilingData, tilingBuf) to access
```

**Rule**: If host-side uses `REGISTER_TILING_DATA_CLASS(OpName, OpNameTilingData)`, kernel-side struct must use a **different name** (e.g. `OpNameKernelTilingData`). Then use `GET_TILING_DATA_WITH_STRUCT(OpNameKernelTilingData, var, buf)` in kernel entry.

```cpp
// Correct pattern:
// op_host/xxx_tiling.h:
REGISTER_TILING_DATA_CLASS(Xxx, XxxTilingData)       // host-side name

// op_kernel/xxx_struct.h:
struct XxxKernelTilingData { ... };                    // different name!

// op_kernel/xxx.cpp:
GET_TILING_DATA_WITH_STRUCT(XxxKernelTilingData, tilingData, tiling);
```

<!-- /SS18 -->

---

<!-- @agents: impl,comp,val @topic: naming_convention @platform: all -->
<!-- @keywords: CamelCase, snake_case, 类名, 目录名, 映射 -->
## 19. CamelCase Class Name to snake_case Directory Name Mapping

**Rule**: See section 6.13. Supplementary cases:

```
# Case 1: L2Loss -> snake_case = l2_loss, but directory is l2loss
# Class name should be L2loss (not L2Loss) so snake_case(L2loss) = l2loss

# Case 2: ApplyTopKTopPWithSorted -> snake_case = apply_top_k_top_p_with_sorted
# But directory is apply_top_ktop_pwith_sorted
# Class name should be ApplyTopKtopPwithSorted to match directory
```

<!-- /SS19 -->

---

<!-- @agents: impl,comp,val @topic: cmake_modules @platform: all -->
<!-- @keywords: add_modules_sources, ops-math, ops-nn, ops-cv, 参数不同, 致命 -->
## 20. add_modules_sources Parameters Differ by Repository (Fatal)

**Severity**: Compilation error (CMake config failure, 100% reproducible)

`add_modules_sources()` has **completely different** parameter signatures across repositories.

**Valid parameters per repository** (verified from cmake source):

| Repository | Valid parameters |
|-----------|----------------|
| ops-math | `OPTYPE`, `ACLNNTYPE` (only these two!) |
| **ops-nn** | `HOSTNAME`, `DIR`, `OPTYPE`, `ACLNNTYPE`, `COMPUTE_UNIT`, `TILING_DIR`, `INFERSHAPE_FILES`, `TILING_FILES`, `CONFIG_FILES`, `DISABLE_IN_OPP` |
| ops-transformer | `OPTYPE`, `ACLNNTYPE`, `ACLNN_EXTRA_VERSION`, `OP_API_INDEPENDENT`, `OP_API_DIR`, `OP_MC2_ENABLE` |

```cmake
# Correct (ops-math):
add_modules_sources(
    OPTYPE my_op
    ACLNNTYPE aclnn
)

# Correct (ops-nn):
add_modules_sources(
    HOSTNAME ${HOSTNAME}
    OPTYPE my_op
    ACLNNTYPE aclnn
    INFERSHAPE_FILES op_host/my_op_infershape.cpp
    TILING_FILES op_host/pipeline/my_op_tiling_pipeline.cpp
    CONFIG_FILES op_host/config/ascend910b/my_op_binary.json
)

# Correct (ops-transformer):
add_modules_sources(
    OPTYPE my_op
    ACLNNTYPE aclnn
)
```

**Key rule**: Before generating CMakeLists.txt, confirm the target repository. Reference **same-repository reference operators** for the `op_host/CMakeLists.txt` format. Never copy CMakeLists templates across repositories.

<!-- /SS20 -->

---

<!-- @agents: impl,comp,val @topic: simplified_key @platform: all -->
<!-- @keywords: simplified_key.ini, 非空, 空文件, 静默失败 -->
## 30. simplified_key.ini Must Be Non-Empty (Fatal Silent Failure)

### 30.1 Symptom

`build.sh` returns 0 (success), but no kernel binary (`.o` files missing) in `build_out/`.
Operator deployment reports `STC_OPERATOR_NOT_FOUND` or `kernel not found`.

### 30.2 Root cause

When `op_host/config/{soc}/{op}_simplified_key.ini` is empty, OPC gets an empty mapping table during tiling key parsing, considers "no kernels to compile", and **silently skips** kernel compilation.

### 30.3 Correct format

```ini
[ClassName]
default=0
```

`ClassName` must exactly match `OP_ADD(ClassName)` in `_def.cpp` (PascalCase).

**对于大多数自定义算子，`default=0` 即可**。此处的值是 simplified_key_mode（OPC 编译模式），不是运行时的 TilingKey 值。

Multiple keys example (少见，仅当不同 dtype 组合需要独立编译二进制时):

```ini
[Gelu]
default=0
1=1
2=2
```

### 30.4 Diagnosis

```bash
# Check if ini file is empty
wc -c op_host/config/ascend910b/*_simplified_key.ini
# If 0 bytes -> this is the issue

# Auto-fix
python scripts/fusion_ops/validate_op.py <op_dir> --auto-fix
```

### 30.5 Rule

**Forbidden**: generating empty `simplified_key.ini` files. Must contain at least `[ClassName]\ndefault=0`.

<!-- /SS30 -->

---

<!-- @agents: impl,comp,val @topic: silent_build_failure @platform: all -->
<!-- @keywords: kernel binary, .o, 编译成功, 静默, build_out, missing -->
## 32. Kernel Binary Missing != Compilation Success (Silent Success Diagnosis)

### 32.1 Symptom

`build.sh --pkg --soc=ascend910b --ops=<op> -j16` returns 0, no errors in log,
but no kernel `.o` files in `build_out/`. Post-deployment reports `STC_OPERATOR_NOT_FOUND`.

### 32.2 Root cause

`build.sh` return code only reflects host compilation (g++) success. Kernel compilation (ccec) failures are silently swallowed by:
1. **simplified_key.ini is empty** (SS30) -> OPC thinks no kernels to compile
2. **binary.json dtype mismatch with _def.cpp** -> OPC finds no matching dispatch entry
3. **CMakeLists.txt SUPPORT_COMPUTE_UNIT missing target SoC** -> that SoC's kernels not compiled

### 32.3 Diagnosis

Post-compilation must verify artifacts exist:

```bash
# 1. Check build_out/ for kernel binary
find build_out/ -name "*.o" -path "*<op_name>*" | head -5

# 2. If empty, check three root causes
# Root cause 1: simplified_key.ini
wc -c op_host/config/ascend910b/*_simplified_key.ini

# Root cause 2: binary.json dtype vs _def.cpp
grep -o '"dtype": "[^"]*"' op_host/config/ascend910b/*_binary.json | sort -u
grep 'ge::DT_' op_host/*_def.cpp

# Root cause 3: CMakeLists COMPUTE_UNIT
grep 'SUPPORT_COMPUTE_UNIT' CMakeLists.txt op_host/CMakeLists.txt 2>/dev/null
```

### 32.4 Rule

**Forbidden**: assuming compilation succeeded based solely on `build.sh` return code 0.
**Required**: post-compilation check for kernel binary (`.o` or `.ko`) in `build_out/`.

<!-- /SS32 -->

---

<!-- @agents: impl,comp,val @topic: build @platform: ascend910b -->
<!-- @keywords: OPC, 静默失败, Build binary, Build package, kernel binary, 未更新, cast -->
## 35. OPC 编译静默失败

### 35.1 现象

`build.sh` 输出 `Build package success` 但 kernel binary 未更新（时间戳和文件大小未变）。算子运行时行为不变，修改的 kernel 代码未生效。

### 35.2 与 §6.0 的区别

§6.0 描述的是 OPC 完全失败（无 `.o` 文件生成）的场景。本节描述的是 **OPC 失败但旧的 kernel binary 仍然存在**的场景——build.sh 仍然报 `Build package success`（因为 host 编译成功且旧 binary 可打包），但 kernel 代码修改未生效。

### 35.3 检测方法

必须同时确认两条日志：
```
[SUCCESS] Build binary success!    ← kernel binary（OPC）编译成功
[SUCCESS] Build package success!   ← 打包成功（仅此条不足以确认 kernel 更新）
```

只有 `Build package success` 而没有 `Build binary success` 时，说明 OPC 编译失败，kernel binary 未更新。

补充检测：
```bash
# 对比 kernel .o 文件时间戳和大小
ls -la build_out/op_kernel/*.o
# 如果时间戳早于本次编译时间 → kernel binary 未更新
```

### 35.4 常见触发原因

1. **kernel 代码中有 AICore 不支持的语法**：如 `static_cast<uint32_t>(floatVar)`（float↔uint 的 static_cast 在 ccec 下不合法）
2. **ccec 编译器不支持的 C++ 特性**：部分 C++17 特性在 ccec 下不可用
3. **头文件依赖缺失**：OPC staging 目录中缺少所需头文件（见 §11.5）

### 35.5 规则

**禁止**：仅凭 `Build package success` 判定编译成功。
**必须**：确认 `Build binary success` 出现在日志中，或对比 kernel `.o` 文件时间戳验证更新。

<!-- /SS35 -->

---

<!-- @agents: impl,comp,val @topic: def_cpp @platform: ascend910b -->
<!-- @keywords: _def.cpp, DataType, 数组长度, 不一致, invalid data_type key, FE -->
## 36. _def.cpp DataType 数组长度一致性

### 36.1 现象

算子注册时 FE（Frontend Engine）报错：
```
invalid data_type key
```
或运行时选择了错误的 kernel binary。

### 36.2 根因

`_def.cpp` 中所有 `Input()` 和 `Output()` 的 `.DataType({...})` 数组**条目数必须相同**。每个条目对应一种 dtype 配置组合，框架按索引逐列匹配所有输入输出的 dtype。

### 36.3 错误写法

```cpp
// 错误：主输入有 3 种 dtype，辅助输入只有 1 种
this->Input("x")
    .DataType({ge::DT_BF16, ge::DT_FLOAT16, ge::DT_FLOAT});  // 3 条
this->Input("paddings")
    .DataType({ge::DT_INT32});                                  // 1 条 → 不一致！
this->Output("y")
    .DataType({ge::DT_BF16, ge::DT_FLOAT16, ge::DT_FLOAT});  // 3 条
```

### 36.4 正确写法

```cpp
// 正确：所有输入输出的 DataType 数组条目数一致（都是 3 条）
this->Input("x")
    .DataType({ge::DT_BF16, ge::DT_FLOAT16, ge::DT_FLOAT});  // 3 条
this->Input("paddings")
    .DataType({ge::DT_INT32, ge::DT_INT32, ge::DT_INT32});    // 3 条（都是相同的 dtype）
this->Output("y")
    .DataType({ge::DT_BF16, ge::DT_FLOAT16, ge::DT_FLOAT});  // 3 条
```

### 36.5 规则

**所有 Input/Output 的 DataType 数组条目数必须相同。** 如果某个输入/输出只支持一种 dtype（如辅助输入固定为 int32），需要将该 dtype 重复 N 次以匹配其他输入/输出的条目数。

<!-- /SS36 -->

---

<!-- @agents: impl,comp,val @topic: def_cpp @platform: ascend910b -->
<!-- @keywords: OPTIONAL, 输入, simplifiedKey, hash, nnopbase, vendor, TilingInputsDataDependency -->
## 37. OPTIONAL 输入注意事项

### 37.1 simplifiedKey 中 OPTIONAL 输入不参与 hash

nnopbase 框架生成 simplified_key 时，**OPTIONAL 输入不参与 hash 计算**。这意味着如果两个不同 dtype 配置仅在 OPTIONAL 输入的 dtype 上有差异，它们会生成相同的 simplified_key，导致框架无法区分不同的 kernel binary。

### 37.2 TilingInputsDataDependency 兼容问题

`TilingInputsDataDependency` 与 OPTIONAL 输入组合在 vendor 算子 single-op 路径下可能存在兼容问题：框架在调用 tiling 函数前尝试获取 OPTIONAL 输入的数据依赖，但该输入可能未提供，导致异常。

### 37.3 建议

1. **REQUIRED 输入放在 input[0]**：确保第一个输入是 REQUIRED 的，框架依赖 input[0] 做很多默认行为
2. **尽量避免 OPTIONAL 输入**：如果输入总是存在，声明为 REQUIRED
3. **如果必须用 OPTIONAL**：确保 REQUIRED 输入的 dtype 组合能唯一区分不同的 kernel binary 配置，不要依赖 OPTIONAL 输入的 dtype 来区分

```cpp
// 不推荐：仅靠 OPTIONAL 输入的 dtype 区分配置
this->Input("x").DataType({ge::DT_FLOAT}).ParamType(REQUIRED);
this->Input("bias").DataType({ge::DT_FLOAT, ge::DT_FLOAT16}).ParamType(OPTIONAL);
// → simplified_key 无法区分 bias=fp32 和 bias=fp16 的情况

// 推荐：REQUIRED 输入的 dtype 能区分所有配置
this->Input("x").DataType({ge::DT_FLOAT, ge::DT_FLOAT16}).ParamType(REQUIRED);
this->Input("bias").DataType({ge::DT_FLOAT, ge::DT_FLOAT16}).ParamType(OPTIONAL);
// → x 的 dtype 变化使 simplified_key 不同
```

### 37.4 规则

**避免**：仅通过 OPTIONAL 输入的 dtype 差异来区分不同的 kernel binary 配置。
**确保**：REQUIRED 输入（尤其是 input[0]）的 dtype 组合足以唯一标识每种编译配置。

<!-- /SS37 -->
