<!-- @file: tiling_checklist.md
     @topic: tiling, checklist, compile_error
     @agents: master_agent, implementer
     @platform: ascend950 -->
# Tiling 机械错误检查清单

本文档列出 Tiling 实现中最常见的 6 类机械错误。这些错误占 tiling 编译失败的 **80%+**，是确定性可消除的。

**使用方式**：implementer 和 compile_debugger 在生成/修复 tiling 代码时逐项核对。

---

<!-- @keywords: include, tilingdata_base.h, kernel_operator.h, tiling_api.h, platform_ascendc.h, elewise_tiling.h, 头文件缺失, 编译错误 -->
## 1. Include 验证（失败占比 ~50%）

每种文件类型有固定的必需头文件。缺失任何一个都会导致编译错误。

### 1.1 arch35 `_tiling_arch35.h`（Host Tiling 头文件）

```cpp
#include "register/tilingdata_base.h"
#include "../../op_kernel/<op_name>_struct.h"           // TilingData 结构引用

// 框架 tiling（根据使用的框架选其一）：
#include "atvoss/elewise/elewise_tiling.h"              // ElewiseBaseTiling
#include "atvoss/broadcast/broadcast_tiling.h"          // BroadcastBaseTiling
#include "atvoss/reduce/reduce_tiling.h"                // ReduceOpTiling（reduction 算子）

// 如需自定义 tiling，无需框架头文件，但仍需 tilingdata_base.h
```

### 1.2 arch35 `_tiling_arch35.cpp`（Host Tiling 实现）

```cpp
#include "<op_name>_tiling_arch35.h"                    // 自己的头文件
#include <graph/utils/type_utils.h>                     // TypeUtils::GetDataTypeLength
#include "tiling/tiling_api.h"                          // TilingContext, SetBlockDim, SetTilingKey
#include "tiling/platform/platform_ascendc.h"           // GetCoreNum, GetCoreMemSize
#include "register/op_def_registry.h"                   // IMPL_OP 宏
#include "register/tilingdata_base.h"                   // TilingDataBase

using namespace ge;
```

### 1.3 arch35 `_apt.cpp`（Kernel 入口）

```cpp
#include "kernel_operator.h"                            // AscendC 核心头文件
#include "kernel_tiling/kernel_tiling.h"                // GET_TILING_DATA
#include "arch35/<op_name>_regbase.h"                   // kernel_mode=="regbase" 时
// 或 #include "arch35/<op_name>_dag.h"                 // kernel_mode=="dag" 时
// 或 #include "atvoss/elewise/elewise_sch.h"           // kernel_mode=="dag" 时额外需要
#include "<op_name>_struct.h"                           // TilingData 结构

using namespace AscendC;
```

### 1.4 arch35 `_regbase.h`（Kernel 实现）

```cpp
#include "kernel_operator.h"                            // AscendC 核心头文件

// 如果使用 GetVRegSize() / GetUbBlockSize() 等平台查询：
#include "op_kernel/platform_util.h"
using namespace Ops::Base;

// 禁止包含：
// #include "graph/types.h"          <- Host 头文件，会导致 DT_ 枚举冲突
// #include "register/xxx.h"        <- Host 注册头文件，kernel 不可用
```

### 1.5 `_struct.h`（TilingData 结构 - Kernel 侧）

```cpp
// op_kernel/_struct.h 只需要：
#include "atvoss/elewise/elewise_base_struct.h"         // ElewiseBaseTiling 结构
// 或
#include "atvoss/broadcast/broadcast_base_struct.h"     // BroadcastBaseTiling 结构
// 或
#include "atvoss/reduce/reduce_base_struct.h"           // ReduceOpTiling 结构
// 或 无框架依赖（plain struct）
```

---

<!-- @keywords: GetStorageShape, GetInputShape, GetDim, GetDimNum, ShapeHolder, OriginShape, shape API -->
## 2. StorageShape API 正确用法（失败占比 ~16%）

### 正确用法

```cpp
// 获取输入 shape（带 format padding 的实际存储 shape）
const gert::Shape& shape = context->GetInputShape(0)->GetStorageShape();
int64_t dimCount = shape.GetDimNum();
int64_t dim0 = shape.GetDim(0);

// 计算总元素数
int64_t totalLength = 1;
for (size_t i = 0; i < dimCount; ++i) {
    totalLength *= shape.GetDim(i);
}
```

### 常见错误

```cpp
// 错误 1：直接在 ShapeHolder 上调用 GetDim（ShapeHolder 没有此方法）
int64_t dim0 = context->GetInputShape(0)->GetDim(0);         // X 编译错误

// 错误 2：忘记调用 GetStorageShape()
auto* shapeHolder = context->GetInputShape(0);
int64_t n = shapeHolder->GetDimNum();                        // X 这是 ShapeHolder 的方法，返回的可能不对

// 错误 3：混用 OriginShape 和 StorageShape
const auto& shape = context->GetInputShape(0)->GetOriginShape();  // X OriginShape 不含 format padding
```

### 规则

- **始终用 `GetStorageShape()`**，除非明确知道要用 OriginShape
- 先取 `const gert::Shape&` 引用，再调用 `GetDim()` / `GetDimNum()`
- 空指针检查：`context->GetInputShape(idx)` 可能返回 nullptr（OPTIONAL 输入时）

---

<!-- @keywords: TilingKey, SetTilingKey, TILING_KEY_IS, _binary.json, tilingKeyList, GET_TPL_TILING_KEY, UL后缀 -->
## 3. TilingKey 一致性（失败占比 ~30%）

TilingKey 必须在三处保持完全一致：

### 三处定义位置

| 位置 | 设置方式 | 示例 |
|------|---------|------|
| `_tiling_arch35.cpp` | `tilingContext->SetTilingKey(101)` | Host 设置 |
| `_apt.cpp` | `TILING_KEY_IS(101UL)` / `if constexpr` | Kernel 分发 |
| `_binary.json` | `"tilingKeyList": ["101", "102"]` | 编译注册 |

### 检查规则

```cpp
// _tiling_arch35.cpp 中的所有 SetTilingKey 值
tilingContext->SetTilingKey(101);  // bf16 路径
tilingContext->SetTilingKey(102);  // 其他路径

// _apt.cpp 中必须有对应的分支
if (TILING_KEY_IS(101UL)) {
    // bf16 kernel
} else if (TILING_KEY_IS(102UL)) {
    // 其他 kernel
}

// _binary.json 中必须列出所有 key
{
  "tilingKeyList": ["101", "102"]   // 字符串格式，必须覆盖所有 key
}
```

### 常见错误

```cpp
// 错误 1：tiling 设置了 key 但 binary.json 遗漏
// _tiling_arch35.cpp: SetTilingKey(103)  -> binary.json 没有 "103"
// 结果：编译通过但运行时 key 不匹配，kernel 不执行

// 错误 2：kernel 分支遗漏某个 key
// _tiling_arch35.cpp 设置了 101/102/103
// _apt.cpp 只处理了 101/102 -> key=103 时无 kernel 被调用

// 错误 3：key 类型不匹配
tilingContext->SetTilingKey(101);   // int
TILING_KEY_IS(101UL);              // O 必须用 UL 后缀
TILING_KEY_IS(101);                // X 可能导致类型比较警告
```

### ReduceOp 特殊编码

Reduction 算子使用 `GET_TPL_TILING_KEY` 宏编码：
```cpp
// 3 参数编码（patternID, loopARCount, loopInnerARCount）
tilingKey = GET_TPL_TILING_KEY(key.patternID, key.loopARCount, key.loopInnerARCount);
tilingContext->SetTilingKey(tilingKey);
// 对应的 binary.json tilingKeyList 由框架自动生成或需手动枚举所有可能组合
```

---

<!-- @keywords: namespace, ops, optiling, AscendC, using namespace, _def.cpp, _struct.h, _regbase.h -->
## 4. Namespace 规则（失败占比 ~10%）

### 各文件类型的 namespace 规则

| 文件 | namespace | 说明 |
|------|-----------|------|
| `_def.cpp` | `namespace ops { class OpName : public OpDef ... }` | 必须在 `ops` namespace |
| `_infershape.cpp` | 无 namespace 或 `using namespace ge;` | 全局注册函数 |
| `_tiling_arch35.h` | `namespace XxxNs { ... }` | 自定义算子 namespace（可选） |
| `_tiling_arch35.cpp` | `using namespace ge; using namespace XxxNs;` | 引用 namespace |
| `_struct.h` | `namespace XxxNs { struct TilingData ... }` | 与 _tiling.h 一致 |
| `_apt.cpp` | `using namespace AscendC; using namespace XxxNs;` | Kernel 入口 |
| `_regbase.h` | `using namespace AscendC;` | Kernel 实现 |

### 关键规则

- `_regbase.h` 中引用 TilingData 时，namespace 必须与 `_struct.h` 中声明的一致
- 如果 `_struct.h` 用了 `namespace FooNs`，则 `_regbase.h` 必须 `using namespace FooNs;` 或用全限定名 `FooNs::TilingData`
- `_def.cpp` 的类名必须在 `namespace ops` 内

---

<!-- @keywords: TilingPrepare, TilingParseContext, TilingContext, 编译期, 运行期, GetCompileInfo, shape不可用 -->
## 5. TilingPrepare vs Tiling 阶段区分（失败占比 ~20%）

### 两阶段对比

| | TilingPrepare | Tiling |
|---|---|---|
| **执行时机** | 编译期（图编译阶段） | 运行期（每次推理） |
| **注册宏** | `IMPL_OP_OPTILING_PREPARE(OpName, ...)` | `IMPL_OP_OPTILING(OpName, ...)` |
| **可用信息** | 平台信息（核数、UB 大小）| 平台信息 + 实际 shape + dtype |
| **不可用信息** | 实际 shape、dtype | — |
| **典型操作** | `SetCompileInfo(coreNum, ubSize)` | 计算 tiling 参数、SetBlockDim、SetTilingKey |

### 常见错误

```cpp
// 错误 1：在 TilingPrepare 中访问 shape（编译期没有 shape）
ge::graphStatus TilingPrepareForMyOp(gert::TilingParseContext* context) {
    auto* shape = context->GetInputShape(0);   // X TilingPrepare 没有此 API
}

// 错误 2：在 Tiling 中重新获取平台信息（应从 CompileInfo 读取）
ge::graphStatus TilingForMyOp(gert::TilingContext* context) {
    platform_ascendc::PlatformAscendC platform;
    platform.GetCoreNum();   // X 虽然可以，但应该从 CompileInfo 读取
}

// 正确模式：
// TilingPrepare 存储平台信息
ge::graphStatus TilingPrepareForMyOp(gert::TilingParseContext* context) {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    uint32_t coreNum = ascendcPlatform.GetCoreNum();
    uint64_t ubSize = ascendcPlatform.GetCoreMemSize();
    // 存入 CompileInfo ...
}

// Tiling 使用 CompileInfo
ge::graphStatus TilingForMyOp(gert::TilingContext* context) {
    auto* compileInfo = context->GetCompileInfo<MyCompileInfo>();
    uint32_t coreNum = compileInfo->coreNum;
    // 读取实际 shape
    const auto& shape = context->GetInputShape(0)->GetStorageShape();
    // 计算 tiling ...
}
```

### 框架 Tiling 简化模式

使用 `ElewiseBaseTiling` / `BroadcastBaseTiling` 时，框架自动处理两阶段：
```cpp
// TilingPrepare
IMPL_OP_OPTILING_PREPARE(MyOp, context) {
    ElewiseBaseTiling<MyDag::OpDag> tiling(context);
    return tiling.DoTilingPrepare(context);  // 框架自动获取平台信息
}

// Tiling
IMPL_OP_OPTILING(MyOp, context) {
    ElewiseBaseTiling<MyDag::OpDag> tiling(context);
    tiling.DoTiling(data.baseTiling);        // 框架自动计算分片
    tilingContext->SetTilingKey(key);         // 仍需手动设置 key
}
```

---

<!-- @keywords: BEGIN_TILING_DATA_DEF, plain struct, op_host, op_kernel, ccec, 字段顺序, 名称一致, private成员 -->
## 6. BEGIN_TILING_DATA_DEF 宏使用规则

### Host 侧 vs Kernel 侧

| 位置 | 用法 | 原因 |
|------|------|------|
| `op_host/` | `BEGIN_TILING_DATA_DEF` 宏 | 需要序列化传输到 kernel |
| `op_kernel/` | **plain struct** | ccec 编译器不支持宏生成的 private 成员 |

### 正确的双文件模式

```cpp
// op_host/_tiling_arch35.h（或 _tiling.h）—— 使用宏
BEGIN_TILING_DATA_DEF(MyOpTilingData)
    TILING_DATA_FIELD_DEF(uint32_t, totalLength);
    TILING_DATA_FIELD_DEF(uint32_t, tileLength);
    TILING_DATA_FIELD_DEF(float, alpha);
END_TILING_DATA_DEF;

// op_kernel/_struct.h —— 使用 plain struct
struct MyOpTilingData {
    uint32_t totalLength;
    uint32_t tileLength;
    float alpha;
};
```

### 关键约束

- 两处的**字段名、类型、顺序必须完全一致**
- **结构体名称必须一致**（CMake 的 `gen_ops_info.cmake` 通过 regex 匹配名称）
- 如果使用框架 tiling（如 ElewiseBaseTiling），`_struct.h` 需继承框架的 base struct：
  ```cpp
  #include "atvoss/elewise/elewise_base_struct.h"
  // 不需要手动定义 baseTiling 字段，框架已包含
  ```

### 常见错误

```cpp
// 错误 1：在 op_kernel/ 中使用宏
BEGIN_TILING_DATA_DEF(MyTilingData)    // X ccec 编译错误

// 错误 2：字段顺序不一致
// op_host: totalLength, tileLength, alpha
// op_kernel: tileLength, totalLength, alpha   // X 序列化字节偏移错位

// 错误 3：名称不一致
// op_host: BEGIN_TILING_DATA_DEF(MyOpTilingData)
// op_kernel: struct MyOpPipelineTilingData     // X CMake regex 匹配失败
```

---

## 快速自查流程

生成或修复 tiling 代码后，按以下顺序检查：

1. **Include 完整性**：对照 S1 检查每个文件的 `#include` 列表
2. **StorageShape 用法**：搜索所有 `GetInputShape` / `GetOutputShape` 调用，确认走 `GetStorageShape()` 路径
3. **TilingKey 三端一致**：列出 `_tiling.cpp` 中所有 `SetTilingKey` 值，逐一检查 `_apt.cpp` 分支和 `_binary.json` tilingKeyList
4. **Namespace 一致**：检查 `_struct.h` 的 namespace 与 `_tiling.h` / `_regbase.h` 的 `using namespace` 一致
5. **两阶段正确性**：确认 shape 访问只在 Tiling（不在 TilingPrepare）中
6. **宏 vs struct**：确认 `op_host/` 用宏、`op_kernel/` 用 plain struct，名称和字段顺序一致
