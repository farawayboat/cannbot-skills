# SIMT 工程开发规范指南

## SIMT Kernel 开发规范

### 关键规范（10 条）

1. `__simt_vf__` 修饰的函数内所调用的自定义子函数必须带 `__simt_callee__` 修饰
2. `__global__ __aicore__` 标识的算子 kernel 入口函数入参需包含 `_def.cpp` 中定义的 Input 和 Output，且顺序保持一致，不能包含定义的 attr
3. 若 `_def.cpp` 中 Input 和 Output 存在字段重复（inplace 算子），kernel 入口函数中 Output 对应参数添加 `_out`
4. kernel 内 tilingkey 相关的注册必须使用 `ASCENDC_TPL_ARGS_DECL`、`ASCENDC_TPL_SEL`
5. kernel 内禁止对 tilingdata 成员赋值
6. DCache 一致性：Scalar 单元写 GM 后需 `DataCacheCleanAndInvalid` 刷新
7. 线程数必须是 `constexpr` 编译期常量
8. `LAUNCH_BOUND` 与 `Simt::Dim3` 必须使用同一个常量
9. 纯 SIMT 算子直接使用 `GM_ADDR` 参数，避免 GlobalTensor 中转
10. 单函数体不超过 50 行，超出则拆分子函数

### kernel 入口模板

```cpp
#include "arch35/{op_name}_simt.h"

enum class {OpName}TilingKey : uint32_t {
    TILING_KEY_FP32 = 0,
    TILING_KEY_FP16 = 1,
};

template <uint32_t schMode>
__global__ __aicore__ void {op_name}(GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT({OpName}TilingData);
    GET_TILING_DATA_WITH_STRUCT({OpName}TilingData, tilingData, tiling);

    if constexpr (schMode == static_cast<uint32_t>({OpName}TilingKey::TILING_KEY_FP32)) {
        Ns{OpName}::Process<float>(x, y, &tilingData);
    }
}
```

### SIMT kernel 模板

```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "{op_name}_tiling_data.h"
#include "{op_name}_tiling_key.h"

namespace Ns{OpName} {
using namespace AscendC;

constexpr uint32_t THREAD_NUM = 1024;

template <typename T>
__simt_vf__ __aicore__ LAUNCH_BOUND(THREAD_NUM)
inline void Op{OpName}Simt(...) {
    // SIMT kernel 实现
}

template <typename T>
__aicore__ inline void Process(GM_ADDR x, GM_ADDR y, const {OpName}TilingData* tilingData) {
    AscendC::Simt::VF_CALL<Op{OpName}Simt<T>>(AscendC::Simt::Dim3(THREAD_NUM), ...);
}

} // namespace Ns{OpName}
```

---

## SIMT Tiling 开发规范

### 开发步骤

1. 定义 Tiling 数据结构（`*_tiling_data.h`）
2. 实现 Tiling 函数（`*_tiling.cpp`）
3. 设置核数（通过 `SetBlockDim`）
4. 定义 DCACHE_SIZE 为 128KB，使用 `SetLocalMemorySize` 设置参数为 `ubsize - DCACHE_SIZE`
5. 代码文件头部 License 声明中时间修改为实际年份

### VF 线程数不在 tiling 侧设置

- 线程数是 kernel 侧的编译期常量（`constexpr`）
- TilingData 结构体中**禁止包含** `threadNum`/`blockDimX`/`blockDimY` 等线程数相关字段

### Tiling 注册三段式（R15 FAIL 检查项）

```cpp
// TilingParse 回调函数（不可省略）
static ge::graphStatus TilingParseFor{OpName}([[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}

// tiling 注册入口（必须同时包含 .Tiling() 和 .TilingParse<>()）
IMPL_OP_OPTILING({OpName}).Tiling({OpName}TilingFunc).TilingParse<{OpName}CompileInfo>(TilingParseFor{OpName});
```

### 核数设置

```cpp
context->SetBlockDim(needCoreNum);
```

### LocalMemory 设置

SIMT 算子需要为 DCache 保留空间，通过 `SetLocalMemorySize` 将 UB 可用空间设置为 `ubsize - DCACHE_SIZE`：

```cpp
constexpr uint64_t DCACHE_SIZE = 128 * 1024;
uint64_t ubsize = 256 * 1024;
context->SetLocalMemorySize(ubsize - DCACHE_SIZE);
```

### Workspace 设置（多核交换数据时）

```cpp
context->SetScheduleMode(1);  // 同步模式
size_t workspaceSize = ...;
context->SetWorkspaceSize(workspaceSize);
```

---

## SIMT Include 路径规范

### op_kernel/*.cpp

```cpp
#include "arch35/{op_name}_simt.h"  // 必须包含，会级联包含 tiling_data.h 和 tiling_key.h
```

- 必须使用 `"arch35/xxx.h"` 格式
- 禁止使用 `"xxx.h"` 格式（编译找不到）

### op_kernel/arch35/*_simt.h

```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "{op_name}_tiling_data.h"
#include "{op_name}_tiling_key.h"
```

- 同目录下的 `.h` 文件直接使用文件名
- `kernel_operator.h` 和 `kernel_tiling.h` 从 CANN 环境获取

### 常见错误

| 错误 | 正确 |
|------|------|
| `#include "trilu_simt.h"` | `#include "arch35/trilu_simt.h"` |
| `#include "trilu_tiling_data.h"` (在 apt.cpp 中) | `#include "arch35/trilu_simt.h"` (simt.h 已级联包含) |

---

## SIMT 编译排错

### 常见错误及解决方案

| 错误类型 | 可能原因 | 解决方案 |
|---------|---------|---------|
| 找不到头文件 | include 路径错误 | 检查 CMakeLists.txt，使用 `"arch35/xxx.h"` 格式 |
| 语法错误 | SIMT 语法不规范 | 参考 SIMT 编程规范 |
| 链接错误 | 符号未定义 | 检查函数声明和实现 |
| 类型不匹配 | TilingData 结构体命名不一致 | 检查 tiling_data.h 中的命名 |

### 排查步骤

1. **检查目录结构**：所有 `.h` 文件必须在 `op_kernel/arch35/` 目录下
2. **检查 include 路径**：必须使用 `"arch35/xxx.h"` 格式
3. **检查必要头文件**：`op_kernel/{op_name}_apt.cpp` 必须包含 `{op_name}_simt.h`
4. **参考正确实现**：参考 `references/examples/add_example/` 中的代码

### 精度调试技巧

| 位置 | 方法 | 代码 |
|------|------|------|
| Tiling 侧 | `std::cout` | `std::cout << "val: " << val << std::endl;` |
| SIMT VF 内部 | `AscendC::Simt::printf` | `AscendC::Simt::printf("simt value %ld", value);` |
| SIMT VF 外部 | `PRINTF` 宏 | `PRINTF("simt value %ld", value);` |

---

## SIMT Linter 规则

### SIMT 相关检查规则

| 规则 | 检查内容 | 级别 |
|------|----------|------|
| R01 | 目录结构完整性（arch35/ 必需文件） | FAIL |
| R02 | .h 文件必须在 arch35/ 下 | FAIL |
| R03 | Include 路径必须用 "arch35/xxx.h" 格式 | FAIL |
| R06 | SIMT kernel 属性（__simt_vf__ __aicore__ LAUNCH_BOUND） | FAIL |
| R07 | 必须使用 VF_CALL | FAIL |
| R08 | 必需宏（REGISTER_TILING_DEFAULT + GET_TILING_DATA_WITH_STRUCT） | FAIL |
| R09 | TilingKey 枚举（enum class XxxTilingKey : uint32_t） | FAIL |
| R10 | 头文件 includes（kernel_operator.h, kernel_tiling.h, tiling_data/key.h） | FAIL |
| R11 | Namespace 命名（建议 Ns{OpName}） | WARN |
| R12 | 线程遍历（GetThreadIdx + GetThreadNum） | WARN |
| R13 | kernel 入口函数（__global__ __aicore__ void {op_name}） | FAIL |
| R14 | LAUNCH_BOUND 范围（32~2048，建议 32 倍数） | FAIL |
| R15 | Tiling 注册（IMPL_OP_OPTILING + .Tiling() + .TilingParse<>()） | FAIL |
| R16 | 禁止项（cce_parallel、参数传结构体） | FAIL |
| R17 | simt_callee 属性 | FAIL |
| R18 | 函数体行数（单函数不超过 50 行） | FAIL |
| R19 | Dim3 编译期常量（禁止从 tiling 获取） | FAIL |

### 通过标准

- **FAIL 项必须为 0** 才能进入编译
- WARN 项为建议，不阻塞编译
- SKIP 项表示无法检查，需人工确认

### FAIL 项修复流程

1. 查看 linter 输出中的提示行，包含具体修复方案和正确代码示例
2. 根据提示定位到具体文件和行号进行修改
3. 重新运行 linter 检查直到全部 FAIL 清零