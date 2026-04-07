<!-- @platform: ascend910b -->
<!-- @topic: tiling -->
# Tiling Pitfalls (ascend910b / pipeline)

Source: `docs/knowledge/common_pitfalls.md` -- sections 3, 14, 21, 34.
Platform-adapted for ascend910b pipeline paradigm (`_tiling.cpp`).

---

<!-- @agents: impl,comp,val @topic: tiling @platform: ascend910b -->
<!-- @keywords: CeilDiv, RoundUp, 对齐, totalLength, blockDim, tiling, 不安全 -->
## 3. Tiling 陷阱

### 3.1 空 Tensor 处理

输入可能是空 Tensor（元素数为 0）或标量（shape 为空）：

```cpp
// 检查标量 shape
const gert::Shape g_vec_1_shape = {1};
if (shape.IsScalar()) {
    // 将标量视为 shape={1} 处理
    return g_vec_1_shape;
}

// 检查元素数为 0
int64_t totalElements = 1;
for (size_t i = 0; i < shape.GetDimNum(); i++) {
    totalElements *= shape.GetDim(i);
}
if (totalElements == 0) {
    // 特殊处理空 tensor
}
```

### 3.2 属性位置与 _def.cpp 一致

属性的读取位置（index）必须与 `_def.cpp` 中的**声明顺序**一致：

```cpp
// _def.cpp 中的顺序
this->Attr("alpha").AttrType(OPTIONAL).Float(1.0);      // 位置 0
this->Attr("scale").AttrType(OPTIONAL).Float(1.0);      // 位置 1
this->Attr("input_scale").AttrType(OPTIONAL).Float(1.0); // 位置 2

// _tiling.cpp 中按相同顺序读取
const float* alpha = attrs->GetAttrPointer<float>(0);  // 对应 alpha
const float* scale = attrs->GetAttrPointer<float>(1);  // 对应 scale
const float* inputScale = attrs->GetAttrPointer<float>(2);  // 对应 input_scale

// 错误：位置搞混会读到错误的值！
```

### 3.3 属性为 nullptr 的处理

OPTIONAL 属性可能未设置，指针可能为 nullptr：

```cpp
// 正确：设默认值 + 空指针检查
tiling->alpha = 1.0f;  // 先设默认值
const float* alphaPtr = attrs->GetAttrPointer<float>(0);
if (alphaPtr != nullptr) {
    tiling->alpha = *alphaPtr;  // 只在非空时覆盖
}

// 错误：不检查直接解引用
tiling->alpha = *attrs->GetAttrPointer<float>(0);  // 可能 crash!
```

### 3.4 框架 DoTiling 需要正确的参数

`ElewiseBaseTiling::DoTiling()` 需要正确的 tiling 参数，框架根据操作类型和数量来计算 UB 内存需求：

```cpp
// 正确：调用框架 tiling 自动计算分片策略（在 _tiling.cpp 中）
res = tiling.DoTiling(data.baseTiling);

// 根据 dtype 设置不同的 TilingKey
if (outputDtype == ge::DT_BF16) {
    tilingContext->SetTilingKey(TILING_KEY_BF16);
} else {
    tilingContext->SetTilingKey(TILING_KEY_OTHER);
}
```

<!-- /§3 -->

---

<!-- @agents: impl,comp @topic: tiling_api @platform: ascend910b -->
<!-- @keywords: TilingApi, context, GetInputShape, GetAttrs, SetBlockDim, SetTilingKey -->
## 14. Tiling API 正确用法

### 14.1 硬件参数获取方式

硬件参数（核数、UB 大小）应通过 `context->GetPlatformInfo()` 运行时获取，不应存储在自定义 CompileInfo 结构体中。

### 14.2 DoTiling 调用约定

对于 pipeline tiling，DoTiling 参数是 tiling data 引用。注意与 arch35 的区别：arch35 的 `ElewiseBaseTiling::DoTiling` 接受 `gert::TilingContext*`，而 pipeline 模式通常接受 tiling data struct 引用。

### 14.3 gert::RuntimeAttrs API

`gert::RuntimeAttrs` 没有 `GetAttrSize()` 方法。直接按索引读取已知属性。

### 14.4 gert API 不存在的方法

- `gert::Shape`: 没有 `GetStorageShape()` 方法。使用 `GetDimNum()` 和 `GetDim(i)`。
- `gert::RuntimeAttrs`: 没有 `GetArraySize()` 方法。直接按已知索引 `GetAttrPointer<T>(index)` 读取。

### 14.6 SetVar 不存在 -- 使用 SetScalar 传递运行时参数

**严重级别**：编译错误

`ElewiseBaseTiling` 和 `BroadcastBaseTiling` **没有** `SetVar()` 方法。向 tiling 传递运行时标量参数（属性值、计算常量）的正确 API 是 `SetScalar<T>(value)`。

```cpp
// 错误：SetVar 不存在
brcBaseTiling.SetVar(0, this->beta_);           // 编译错误！

// 正确：使用 SetScalar
brcBaseTiling.SetScalar<float>(this->beta_);     // 第 1 个 Var<float>
```

<!-- /§14 -->

---

<!-- @agents: impl,comp @topic: tiling_namespace @platform: ascend910b -->
<!-- @keywords: GET_TILING_DATA_WITH_STRUCT, namespace, 限定, 编译错误 -->
## 21. GET_TILING_DATA_WITH_STRUCT 不支持 namespace 限定

**严重级别**：编译/验证错误

`GET_TILING_DATA_WITH_STRUCT(Type, buf)` 宏内部使用正则解析类型名。如果传入 namespace 限定的类型名（如 `MyNs::MyTilingData`），解析会失败。

```cpp
// 错误
GET_TILING_DATA_WITH_STRUCT(L2LossNs::L2LossTilingData, tilingBuf)  // 正则解析失败

// 正确：直接使用类型名（不带 namespace）
GET_TILING_DATA_WITH_STRUCT(L2LossTilingData, tilingBuf)
```

<!-- /§21 -->

---

<!-- @agents: impl,comp @topic: host_tiling_api @platform: ascend910b -->
<!-- @keywords: Host Tiling API, GetAllInputShapes, GetAttr, softmax, 编译修复 -->
## 34. Host Tiling API 误用（编译修复经验）

以下 5 条经验涉及 host 侧 tiling 代码（`_tiling.cpp`）和 `_binary.json` 配置的常见错误。

### 34.1 RunTiling() 不存在

**错误**: `has no member named 'RunTiling'; did you mean 'DoTiling'?`

**根因**: `TilingBaseClass` 提供的接口是 `DoTiling()`，不是 `RunTiling()`。

**修复**: 使用 `DoTiling()` -- 它内部调用 `IsCapable()` 判断可行性，再调用 `CalcTilingParams()` 计算参数。

```cpp
// 错误
tilingObj.RunTiling();

// 正确
ge::graphStatus ret = tilingObj.DoTiling();
if (ret == ge::GRAPH_SUCCESS) {
    return ret;
}
```

### 34.2 IsCapable() 是 protected

**错误**: `'virtual bool IsCapable()' is protected within this context`

**根因**: `IsCapable()` 是 `TilingBaseClass` 的 protected 方法，不能从外部调用。

**修复**: 不要直接调用 `IsCapable()`，改用 `DoTiling()` 让框架内部判断。

```cpp
// 错误 -- 外部调用 protected 方法
if (tilingObj.IsCapable()) { ... }

// 正确 -- 框架内部调用
ge::graphStatus ret = tilingObj.DoTiling();
```

### 34.3 RuntimeAttrs::GetArraySize() 不存在

**错误**: `'const class gert::RuntimeAttrs' has no member named 'GetArraySize'`

**修复**: 用 `GetAttrPointer<T>(index)` 获取指针，通过 nullptr 检查代替数组大小查询。

```cpp
// 错误
const int64_t* axesPtr = attrs->GetAttrPointer<int64_t>(0);
size_t axesNum = attrs->GetArraySize(0);  // 不存在

// 正确
const int64_t* axesPtr = attrs->GetAttrPointer<int64_t>(0);
if (axesPtr != nullptr) {
    int64_t axisVal = *axesPtr;
    // ...
}
```

### 34.4 ops::CeilDiv 是 \_\_aicore\_\_ 限定

**错误**: `'ops' has not been declared`（在 host 侧 `_tiling.cpp` 中）

**根因**: `ops::CeilDiv` 定义在 kernel 头文件中，带 `__aicore__` 属性，不能在 host 侧（g++ 编译）使用。

**修复**: 自定义 host 侧辅助函数。

```cpp
// 在 _tiling.cpp 顶部 namespace 内定义
static inline int64_t CeilDiv(int64_t a, int64_t b) {
    return (a + b - 1) / b;
}
static inline int64_t AlignUp(int64_t value, int64_t align) {
    return (value + align - 1) / align * align;
}
```

### 34.5 \_binary.json attrs 字段名错误

**错误**: `Attr key:[dtype] is not exist in json`

**根因**: 使用了 `"type"` 而非 `"dtype"`，`"defaultValue"` 而非 `"value"`。

**修复**: attrs 使用正确的字段名（`"dtype"` + `"value"`）。

```json
// 错误（旧文档格式，本项目中不适用）
{"name": "axes", "type": "list_int", "defaultValue": "-1"}

// 正确（本项目惯例）
{"name": "axes", "dtype": "list_int", "value": []}
```

**注意**: `value` 必须是原生 JSON 类型（`bool` -> `false`，`int` -> `0`，`list_int` -> `[]`），
不能是字符串编码。参见 implementer 规则 54。

### 34.6 Tiling 代码使用 OP\_LOGD / OP\_CHECK 宏编译失败

**错误**: `'OP_CHECK_NULL_WITH_CONTEXT' was not declared in this scope` 或 `'OP_LOGD' was not declared in this scope`

**根因**: `_tiling.cpp` 中使用了 `OP_LOGD()`、`OP_LOGE()`、`OP_CHECK_NULL_WITH_CONTEXT()` 等宏，但缺少头文件。

**修复**: 在 `_tiling.cpp` 的 include 区域添加：
```cpp
#include "log/log.h"
```
该头文件定义了 `OP_LOGD`、`OP_LOGE`、`OP_LOGW`、`OP_CHECK_NULL_WITH_CONTEXT`、`OP_CHECK_IF` 等宏。参考已有算子（如 add_layer_norm）的 tiling 文件 include 列表。

<!-- /§34 -->

---

<!-- @agents: impl,comp @topic: tiling_api @platform: ascend910b -->
<!-- @keywords: CompileInfo, nullptr, nnopbase, TilingPrepare, TilingParse, coreNum, ubSize, GetPlatformInfo -->
## 35. CompileInfo 在 nnopbase 路径下为 nullptr

### 35.1 现象

Tiling 函数中调用 `context->GetCompileInfo()` 返回 nullptr，后续解引用导致 segfault 或获取到的硬件参数（coreNum、ubSize）为 0。

### 35.2 根因

`IMPL_OP_OPTILING` 注册的 TilingParse 回调（即 `TilingPrepare` 函数）在 nnopbase aclnn 路径下**不一定被调用**。这是因为 nnopbase 框架可能跳过 CompileInfo 的解析阶段，直接调用 tiling 函数。此时 `context->GetCompileInfo()` 返回 nullptr。

### 35.3 错误写法

```cpp
ge::graphStatus TilingFunc(gert::TilingContext* context) {
    // 错误：直接使用 CompileInfo，不检查 nullptr
    auto compileInfo = context->GetCompileInfo<MyCompileInfo>();
    uint32_t coreNum = compileInfo->coreNum;      // segfault if nullptr!
    uint32_t ubSize = compileInfo->ubSize;
    // ...
}
```

### 35.4 正确写法

```cpp
ge::graphStatus TilingFunc(gert::TilingContext* context) {
    uint32_t coreNum = 0;
    uint32_t ubSize = 0;

    // 尝试从 CompileInfo 获取
    auto compileInfo = context->GetCompileInfo<MyCompileInfo>();
    if (compileInfo != nullptr) {
        coreNum = compileInfo->coreNum;
        ubSize = compileInfo->ubSize;
    }

    // Fallback：CompileInfo 为 null 时，通过 PlatformInfo 直接获取
    if (coreNum == 0 || ubSize == 0) {
        auto platformInfo = context->GetPlatformInfo();
        auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
        uint64_t ubSizeVal = 0;
        ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSizeVal);
        ubSize = static_cast<uint32_t>(ubSizeVal);
        coreNum = ascendcPlatform.GetCoreNum();
    }

    // 使用 coreNum 和 ubSize 继续 tiling 计算
    // ...
}
```

### 35.5 规则

**禁止**：假定 `context->GetCompileInfo()` 一定返回非空指针。
**必须**：在 tiling 函数中加 nullptr 检查和 fallback 路径，通过 `context->GetPlatformInfo()` + `PlatformAscendC` 直接获取 coreNum 和 ubSize。

<!-- /§35 -->
