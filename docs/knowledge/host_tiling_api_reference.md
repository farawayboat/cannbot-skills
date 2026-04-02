# Host Tiling API 参考手册

本文档覆盖 Host 侧 Tiling 代码编写中的正确 API 用法，填补 `api_whitelist.md`（仅覆盖 kernel 侧）的空白。

<!-- @agents: impl,comp,val @topic: host_tiling_api @platform: all -->
## 1. TilingContext API（正确用法）

### 1.1 获取输入/输出 Shape

```cpp
// ✅ 正确：使用 GetInputShape / GetOutputShape
auto inputShape = context->GetInputShape(0);   // 返回 ge::Shape*
auto outputShape = context->GetOutputShape(0);

int64_t totalElements = inputShape->GetStorageShape().GetShapeSize();
int64_t dimNum = inputShape->GetDimNum();
int64_t dim0 = inputShape->GetDim(0);

// ❌ 错误：GetInputDesc 没有 GetStorageShape 方法（编译失败）
auto desc = context->GetInputDesc(0);
desc->GetStorageShape();  // 不存在！

// ✅ 正确：GetInputDesc 用于获取 dtype
auto inputDesc = context->GetInputDesc(0);
ge::DataType dtype = inputDesc->GetDataType();
```

**关键区分**：
| API | 返回类型 | 用途 | 常见方法 |
|-----|---------|------|---------|
| `GetInputShape(i)` | `ge::Shape*` | 获取 shape 信息 | `GetDimNum()`, `GetDim(i)`, `GetStorageShape()` |
| `GetInputDesc(i)` | `gert::TensorDesc*` | 获取 dtype 等描述信息 | `GetDataType()`, `GetFormat()` |
| `GetOutputShape(i)` | `ge::Shape*` | 获取输出 shape | 同 GetInputShape |
| `GetOutputDesc(i)` | `gert::TensorDesc*` | 获取输出描述 | 同 GetInputDesc |

### 1.2 GetStorageShape 用法

```cpp
// GetStorageShape() 返回实际存储布局的 shape（考虑 format 转换后的 shape）
auto storageShape = inputShape->GetStorageShape();
int64_t totalSize = storageShape.GetShapeSize();  // 总元素数

// GetDimNum 和 GetDim 也可用于 storageShape
size_t ndim = storageShape.GetDimNum();
int64_t lastDim = storageShape.GetDim(ndim - 1);
```

<!-- @agents: impl,comp @topic: host_tiling_api @platform: all -->
## 2. TilingData 宏系统

### 2.1 声明 TilingData 结构

```cpp
// op_host 侧（或 op_kernel 侧共享头文件）
#include "register/tilingdata_base.h"

namespace optiling {

BEGIN_TILING_DATA_DEF(MyOpTilingData)
    TILING_DATA_FIELD_DEF(int64_t, blockNum);
    TILING_DATA_FIELD_DEF(int64_t, tileLength);
    TILING_DATA_FIELD_DEF(int64_t, totalSize);
    TILING_DATA_FIELD_DEF(int32_t, usedCoreNum);
END_TILING_DATA_DEF;

REGISTER_TILING_DATA_CLASS(MyOp, MyOpTilingData);

}  // namespace optiling
```

### 2.2 字段访问（Host 侧必须用 setter/getter）

```cpp
// ✅ 正确：使用自动生成的 setter
auto* tiling = context->GetTilingData<MyOpTilingData>();
tiling->set_blockNum(coreNum);
tiling->set_tileLength(alignedLen);
tiling->set_totalSize(totalElements);

// ❌ 错误：直接赋值（BEGIN_TILING_DATA_DEF 生成的是 private 成员）
tiling->blockNum = coreNum;  // 编译错误！
```

### 2.3 数组字段

```cpp
BEGIN_TILING_DATA_DEF(BroadcastTilingData)
    TILING_DATA_FIELD_DEF(int64_t, totalSize);
    TILING_DATA_FIELD_DEF_ARR(int64_t, 8, inputDims);    // 数组：int64_t[8]
    TILING_DATA_FIELD_DEF_ARR(int64_t, 8, outputDims);
    TILING_DATA_FIELD_DEF_ARR(int64_t, 8, strides);
END_TILING_DATA_DEF;

// 设置数组值
int64_t dims[8] = {batch, seq, heads, dim, 1, 1, 1, 1};
tiling->set_inputDims(dims);  // 整个数组赋值
```

### 2.4 多 TilingKey 的 TilingData

```cpp
// 不同 dtype/模式使用不同 TilingData 结构
BEGIN_TILING_DATA_DEF(MyOpFp16TilingData)
    TILING_DATA_FIELD_DEF(int64_t, blockNum);
    TILING_DATA_FIELD_DEF(int64_t, tileLength);
END_TILING_DATA_DEF;

BEGIN_TILING_DATA_DEF(MyOpFp32TilingData)
    TILING_DATA_FIELD_DEF(int64_t, blockNum);
    TILING_DATA_FIELD_DEF(int64_t, tileLength);
    TILING_DATA_FIELD_DEF(int64_t, extraBuffer);
END_TILING_DATA_DEF;

// 每种变体注册独立 TilingKey
REGISTER_TILING_DATA_CLASS(MyOp_1001, MyOpFp16TilingData);  // TilingKey 1001 = fp16
REGISTER_TILING_DATA_CLASS(MyOp_2001, MyOpFp16TilingData);  // TilingKey 2001 = bf16
REGISTER_TILING_DATA_CLASS(MyOp_3001, MyOpFp32TilingData);  // TilingKey 3001 = fp32
```

<!-- @agents: impl,comp @topic: host_tiling_api @platform: all -->
## 3. Tiling 函数注册

### 3.1 IMPL_OP_OPTILING 宏

```cpp
// 标准注册模式
IMPL_OP_OPTILING(MyOp)
    .Tiling(TilingForMyOp)
    .TilingParse<MyOpCompileInfo>(TilingPrepareForMyOp);

// 如果不需要 CompileInfo
IMPL_OP_OPTILING(MyOp)
    .Tiling(TilingForMyOp)
    .TilingParse<EmptyCompileInfo>(EmptyTilingPrepare);

// TilingParse 可以为空实现
static ge::graphStatus TilingPrepareForMyOp(
    [[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}
```

### 3.2 Tiling 函数签名

```cpp
static ge::graphStatus TilingForMyOp(gert::TilingContext* context)
{
    // 1. 获取 shape 和 dtype
    auto inputShape = context->GetInputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputShape);
    auto inputDesc = context->GetInputDesc(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputDesc);
    ge::DataType dtype = inputDesc->GetDataType();

    int64_t totalSize = inputShape->GetStorageShape().GetShapeSize();

    // 2. 获取平台信息（核数、UB 大小）
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    uint32_t coreNum = ascendcPlatform.GetCoreNum();
    uint64_t ubSize = ascendcPlatform.GetUbSize();

    // 3. 计算 tiling 参数
    // ... 业务逻辑 ...

    // 4. 写入 TilingData
    auto* tiling = context->GetTilingData<MyOpTilingData>();
    OP_CHECK_NULL_WITH_CONTEXT(context, tiling);
    tiling->set_blockNum(coreNum);
    tiling->set_tileLength(tileLen);
    tiling->set_totalSize(totalSize);

    // 5. 设置 TilingKey
    context->SetTilingKey(tilingKey);

    // 6. 设置 BlockDim（核数）
    context->SetBlockDim(static_cast<uint32_t>(coreNum));

    // 7. 设置 Workspace（如需要）
    uint32_t sysWorkspace = ascendcPlatform.GetLibApiWorkSpaceSize();
    size_t* workspaces = context->GetWorkspaceSizes(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, workspaces);
    workspaces[0] = sysWorkspace;

    return ge::GRAPH_SUCCESS;
}
```

<!-- @agents: impl,comp @topic: host_tiling_api @platform: ascend950 -->
## 4. arch35 (ascend950) 专用 API

### 4.1 CeilAlign / CeilDiv 必须本地定义

arch35 tiling 代码中**没有**全局可用的 `CeilAlign` 或 `CeilDiv`。必须自行定义：

```cpp
// ✅ 正确：在 tiling 头文件或 cpp 中本地定义
namespace {
inline int64_t CeilDiv(int64_t a, int64_t b) {
    return (a + b - 1) / b;
}
inline int64_t CeilAlign(int64_t a, int64_t align) {
    return CeilDiv(a, align) * align;
}
}  // namespace

// ❌ 错误：假设存在全局 CeilAlign
Ops::Base::CeilAlign(x, 32);  // 编译错误！arch35 tiling 中不存在
```

### 4.2 CompileInfo 结构字段类型限制

```cpp
// CompileInfo 结构只允许以下基础类型
struct MyOpCompileInfo {
    int64_t ubSize;
    int64_t coreNum;
    int32_t flags;
    // ✅ 允许的类型：int32_t, int64_t, uint32_t, uint64_t, float, double, bool

    // ❌ 禁止：SocVersion、string、指针等运行时类型
    // platform_ascendc::SocVersion socVersion;  // 编译错误！
    // std::string socName;                       // 不合法！
};
```

### 4.3 Kernel 侧 struct（plain C struct，直接访问）

```cpp
// op_kernel/<op>_struct.h — kernel 侧用 plain C struct
struct MyOpTilingData {
    int64_t blockNum;
    int64_t tileLength;
    int64_t totalSize;
};

// kernel 中直接访问字段
void Process() {
    int64_t tileLen = tilingData->tileLength;  // ✅ 直接访问
}
```

**规则**：host 侧 BEGIN_TILING_DATA_DEF → setter/getter 访问；kernel 侧 plain struct → 直接字段访问。

<!-- @agents: impl,comp @topic: host_tiling_api @platform: all -->
## 5. InferShape 函数

### 5.1 标准 InferShape 模板

```cpp
#include "op_host/op_def.h"

static ge::graphStatus InferShapeForMyOp(gert::InferShapeContext* context)
{
    auto inputShape = context->GetInputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputShape);
    auto outputShape = context->GetOutputShape(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, outputShape);

    // 输出 shape = 输入 shape（elementwise 算子）
    *outputShape = *inputShape;
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(MyOp).InferShape(InferShapeForMyOp);
```

### 5.2 InferShape 中 GetInputShape 与 Tiling 中的区别

| 场景 | Context 类型 | 获取 Shape 的 API |
|------|-------------|-------------------|
| InferShape | `gert::InferShapeContext*` | `context->GetInputShape(i)` |
| Tiling | `gert::TilingContext*` | `context->GetInputShape(i)` |
| TilingParse | `gert::TilingParseContext*` | 无直接 shape 获取 |

两者的 `GetInputShape()` 返回值类型相同（`ge::Shape*`），但 TilingContext 额外提供 `GetInputDesc()` 用于获取 dtype。

<!-- @agents: impl,comp @topic: host_tiling_api @platform: all -->
## 6. 常见错误速查表

| 错误写法 | 正确写法 | 说明 |
|---------|---------|------|
| `context->GetInputDesc(0)->GetStorageShape()` | `context->GetInputShape(0)->GetStorageShape()` | GetInputDesc 没有 GetStorageShape 方法 |
| `Ops::Base::CeilAlign(x, 32)` | 本地定义 `CeilDiv`/`CeilAlign` 函数 | arch35 tiling 中不存在全局 CeilAlign |
| `tiling->blockNum = val;` | `tiling->set_blockNum(val);` | BEGIN_TILING_DATA_DEF 生成 private 成员 |
| `platform_ascendc::SocVersion soc;` 作为 CompileInfo 字段 | 使用 int32_t 编码 | CompileInfo 不支持复杂类型 |
| `REGISTER_TILING(MyOp, func)` | `IMPL_OP_OPTILING(MyOp).Tiling(func)` | REGISTER_TILING 不是正确的注册宏 |
| `context->GetAttr("name")` | 使用 `_def.cpp` 中的 attribute 顺序 | TilingContext 按位置获取 attr |
