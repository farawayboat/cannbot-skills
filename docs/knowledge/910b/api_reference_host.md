<!-- @file: api_reference_host.md
     @topic: api, host, tiling, infershape, ascend910b
     @agents: implementer, compile_debugger
     @platform: ascend910b -->
# Host 侧 API 参考（ascend910b 专用副本）

> Host API 在 ascend950 和 ascend910b 上完全一致。本文件为 910b 专用副本。

> 本文件覆盖 tiling/infershape 阶段使用的 Host 侧 API。
> 消费者：implementer（所有算子必读）、compile_debugger

---

<!-- @keywords: op_def_registry.h, Input, Output, Attr, ParamType, DataType, Format, OpAICoreConfig, AddConfig, OP_ADD, 算子定义 -->
## §1 算子定义

```cpp
#include "register/op_def_registry.h"

// 输入定义
this->Input("name").ParamType(REQUIRED).DataType({...}).Format({...});

// 输出定义
this->Output("name").ParamType(REQUIRED).DataType({...}).Format({...});

// 属性定义
this->Attr("name").AttrType(OPTIONAL).Float(default_value);   // float
this->Attr("name").AttrType(REQUIRED).Int(default_value);      // int
this->Attr("name").AttrType(OPTIONAL).Bool(false);              // bool
this->Attr("name").AttrType(OPTIONAL).ListFloat({});            // float list
this->Attr("name").AttrType(OPTIONAL).ListInt({});              // int list
this->Attr("name").AttrType(OPTIONAL).String("default");        // string

// AI Core 配置
OpAICoreConfig config;
config.DynamicCompileStaticFlag(true)
    .DynamicFormatFlag(false)
    .DynamicRankSupportFlag(true)
    .DynamicShapeSupportFlag(true)
    .NeedCheckSupportFlag(false)
    .PrecisionReduceFlag(true)
    .ExtendCfgInfo("opFile.value", "kernel_file_name");
this->AICore().AddConfig("ascend950", config);

// 注册
OP_ADD(ClassName);
```

<!-- @keywords: IMPL_OP_INFERSHAPE, InferShape4Elewise, InferShape4Broadcast, op_impl_registry.h, shape推导 -->
## §2 InferShape 注册

```cpp
#include "register/op_impl_registry.h"

// 工具函数
IMPL_OP_INFERSHAPE(OpName).InferShape(InferShape4Elewise);    // elementwise
IMPL_OP_INFERSHAPE(OpName).InferShape(InferShape4Broadcast);  // broadcast

// 自定义
IMPL_OP_INFERSHAPE(OpName).InferShape(CustomInferShapeFunc);
```

<!-- @keywords: TilingContext, GetInputShape, GetOutputShape, GetAttrs, SetTilingKey, SetBlockDim, GetWorkspaceSizes, ElewiseBaseTiling, BroadcastBaseTiling, DoTiling, SetScalar, IMPL_OP_OPTILING -->
## §3 Tiling API

```cpp
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"
#include "register/tilingdata_base.h"

// TilingContext 操作
auto inputDesc = context->GetInputDesc(0);       // 输入描述
auto outputDesc = context->GetOutputDesc(0);      // 输出描述
auto inputShape = context->GetInputShape(0);      // 输入 shape
auto outputShape = context->GetOutputShape(0);    // 输出 shape
auto attrs = context->GetAttrs();                  // 运行时属性
auto tiling = context->GetTilingData<T>();        // tiling 数据指针

context->SetTilingKey(key);                       // 设置 tiling key
context->SetBlockDim(blockDim);                   // 设置并行核数
size_t* ws = context->GetWorkspaceSizes(n);       // workspace 指针

// DataType / Shape 操作
ge::DataType dtype = desc->GetDataType();
const gert::Shape& shape = shapeRef->GetStorageShape();
int64_t dimSize = shape.GetDim(i);
size_t dimNum = shape.GetDimNum();
bool isScalar = shape.IsScalar();

// 属性读取
const float* val = attrs->GetAttrPointer<float>(position);
const int64_t* val = attrs->GetAttrPointer<int64_t>(position);

// 平台信息
auto platform = platform_ascendc::PlatformAscendC(platformInfo);
uint64_t coreNum = platform.GetCoreNumAiv();
platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

// Elementwise Tiling 工具
ElewiseBaseTiling elewiseTiling(context);
ge::graphStatus ret = elewiseTiling.DoTiling(tilingData.baseTiling);

// Broadcast Tiling 工具
BroadcastBaseTiling brcTiling(context);
ge::graphStatus ret = brcTiling.DoTiling();
uint64_t schMode = brcTiling.GetSchMode();

// 向 DAG 传递运行时标量参数（属性值、计算常量等）
// 必须在 DoTiling() 之前调用，按 DAG 中 Placeholder::Var 的声明顺序
elewiseTiling.SetScalar<float>(attrAlpha);      // 第 1 个 Var<float>
elewiseTiling.SetScalar<float>(attrScale);       // 第 2 个 Var<float>
elewiseTiling.SetScalar<uint64_t>(halfLength);   // 第 3 个 Var<uint64_t>

brcBaseTiling.SetScalar<float>(reduceMeanCof);   // BroadcastBaseTiling 同理
brcBaseTiling.SetScalar(sigma);                  // 模板参数可自动推导

// 注意：SetVar() 不存在！LLM 常幻觉为 SetVar，正确 API 是 SetScalar。
// 参考：clipped_swiglu、smooth_l1_loss_grad_v2 的 tiling 实现。

// Tiling 注册
IMPL_OP_OPTILING(OpName)
    .Tiling(TilingFunc)
    .TilingParse<CompileInfo>(TilingPrepareFunc);

// Tiling 模板注册（broadcast 等）
REGISTER_OPS_TILING_TEMPLATE(OpName, TilingClass, priority);
```

<!-- @keywords: BEGIN_TILING_DATA_DEF, END_TILING_DATA_DEF, TILING_DATA_FIELD_DEF, TILING_DATA_FIELD_DEF_ARR, REGISTER_TILING_DATA_CLASS, GET_TILING_DATA, GET_TILING_DATA_WITH_STRUCT, TilingData -->
## §4 TilingData 宏

```cpp
#include "register/tilingdata_base.h"

// ops-nn 风格（推荐）：宏定义 + 自动序列化
BEGIN_TILING_DATA_DEF(MyTilingData)
    TILING_DATA_FIELD_DEF(uint64_t, totalLength);
    TILING_DATA_FIELD_DEF(uint64_t, tileNum);
    TILING_DATA_FIELD_DEF(float, alpha);
    TILING_DATA_FIELD_DEF_ARR(uint64_t, 8, offsets);       // 数组字段
    TILING_DATA_FIELD_DEF_STRUCT(SubTiling, subData);       // 嵌套 struct
END_TILING_DATA_DEF;

REGISTER_TILING_DATA_CLASS(OpName, MyTilingData)

// ops-math 风格：裸 struct（字段需全为 POD 类型）
struct MyTilingData {
    EleBaseTilingData baseTiling;
    float alpha;
};

// Kernel 侧读取
GET_TILING_DATA(varName, tilingAddr);                          // ops-nn 宏定义方式
GET_TILING_DATA_WITH_STRUCT(Type, varName, tilingAddr);        // ops-math 裸 struct
GET_TILING_DATA_PTR_WITH_STRUCT(Type, varName, tilingAddr);    // 指针方式
```

<!-- @keywords: OP_CHECK_NULL_WITH_CONTEXT, OP_CHECK_IF, OP_LOGD, OP_LOGI, OP_LOGW, OP_LOGE, 错误检查 -->
## §5 错误检查宏

```cpp
OP_CHECK_NULL_WITH_CONTEXT(context, pointer);
OP_CHECK_IF(condition, OP_LOGE(context, "msg %d", val), return ge::GRAPH_FAILED);

OP_LOGD(context, "debug");
OP_LOGI(context, "info");
OP_LOGW(context, "warning");
OP_LOGE(context, "error");
```

<!-- @keywords: aclnn, GetWorkspaceSize, executor, stream, aclnnStatus, 用户接口 -->
## §6 aclnn 接口（用户调用端）

```cpp
#include "aclnnop/aclnn_<op_name>.h"

// 第一段：计算 workspace
aclnnStatus ret = aclnn<OpName>GetWorkspaceSize(
    inputTensor, outputTensor, &workspaceSize, &executor);

// 第二段：执行
aclnnStatus ret = aclnn<OpName>(
    workspaceAddr, workspaceSize, executor, stream);
```

---

<!-- @keywords: GetCurrentPlatformInfo, SocVersion, ASCEND910B, ASCEND910E, NpuArch, IsRegBase, GetSocVersion, op_api -->
## §7 GetCurrentPlatformInfo() + SocVersion 枚举

**用途**：在 `op_api/` 层（aclnn 接口实现侧）获取当前运行时平台信息，常用于按 SoC 版本选择不同实现路径。与 tiling 侧的 `context->GetPlatformInfo()` 不同，此函数无需 context 对象。

**平台**：both（ascend910b 和 ascend950 的 op_api 层均可用）

```cpp
#include "op_api/aclnn_base.h"  // 或通过算子 op_api 头文件间接引入

// 用法一：查询 NpuArch（区分 regbase/membase 架构）
#include "common/inc/op_api/aclnn_check.h"
static inline bool IsRegBase()
{
    const static std::set<NpuArch> regbaseArch = {NpuArch::DAV_3510};
    auto curArch = GetCurrentPlatformInfo().GetCurNpuArch();
    return regbaseArch.find(curArch) != regbaseArch.end();
}

// 用法二：按 SocVersion 区间选择 dtype 支持列表（ops-nn 典型用法）
static const std::initializer_list<DataType> GetDtypeSupportList()
{
    if (GetCurrentPlatformInfo().GetSocVersion() >= op::SocVersion::ASCEND910B &&
        GetCurrentPlatformInfo().GetSocVersion() <= op::SocVersion::ASCEND910E) {
        return ASCEND910B_DTYPE_SUPPORT_LIST;
    }
    return ASCEND_DTYPE_SUPPORT_LIST;
}

// 用法三：精确匹配 SocVersion 做路由（ops-math dsa_gen_bit_mask）
auto socVersion = GetCurrentPlatformInfo().GetSocVersion();
switch (socVersion) {
    case SocVersion::ASCEND910B:
    case SocVersion::ASCEND910_93: {
        // 910 系路径
        break;
    }
}
```

**SocVersion 枚举值**（来自 ops-nn 各算子实际使用）：

| 枚举值 | 说明 |
|--------|------|
| `SocVersion::ASCEND910` | 昇腾 910（旧版） |
| `SocVersion::ASCEND910B` | 昇腾 910B（membase 主力平台） |
| `SocVersion::ASCEND910_93` | 昇腾 910 系列变体 |
| `SocVersion::ASCEND910E` | 昇腾 910E（910 系列上限，用于区间比较） |
| `SocVersion::ASCEND310P` | 昇腾 310P（推理平台） |
| `SocVersion::KIRINX90` | 麒麟 X90 |
| `SocVersion::KIRIN9030` | 麒麟 9030 |
| `SocVersion::RESERVED_VERSION` | 哨兵值，表示未知/未初始化 |

- 来源文件：
  - `{workspace_root}/ops-nn/activation/erfinv/op_host/op_api/aclnn_erfinv.cpp`
  - `{workspace_root}/ops-math/common/inc/op_api/aclnn_check.h`
  - `{workspace_root}/ops-math/random/dsa_gen_bit_mask/op_host/op_api/aclnn_dropout.cpp`
  - `{workspace_root}/ops-nn/matmul/quant_batch_matmul_v3/op_host/op_tiling/quant_batch_matmul_v3_tiling_base.cpp`

---

<!-- @keywords: GetCoreNumAic, GetCoreNumAiv, GetCoreNumByType, PlatformAscendC, TilingPrepare, coreNum, 核数 -->
## §8 platform.GetCoreNumAic() / GetCoreNumAiv() / GetCoreNumByType()

**用途**：从 `PlatformAscendC` 对象查询 AI Core（矩阵单元）或 AI Vector（向量单元）的物理核数，用于 tiling 分块计算。

**平台**：both

```cpp
#include "tiling/platform/platform_ascendc.h"

// 标准用法：在 TilingPrepare 阶段获取核数后写入 compileInfo
ge::graphStatus TilingPrepareForSinh(gert::TilingParseContext* context)
{
    auto compileInfoPtr = context->GetCompiledInfo<SinhCompileInfo>();
    OP_CHECK_NULL_WITH_CONTEXT(context, compileInfoPtr);
    auto platformInfo = context->GetPlatformInfo();
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
    compileInfoPtr->coreNum = ascendcPlatform.GetCoreNumAiv();   // AIV 核数（向量）
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, compileInfoPtr->ubSize);
    return ge::GRAPH_SUCCESS;
}

// AIC 核数用法（ops-nn single_layer_lstm_grad）
auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
uint32_t aicCoreNum = ascendcPlatform.GetCoreNumAic();   // AIC 核数（矩阵）

// 通过 PlatformAscendCManager 全局单例（ops-nn matmul cmct 工具层）
auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
if (ascendcPlatform != nullptr) {
    int64_t coreNum = ascendcPlatform->GetCoreNumAic();
}

// 旧式 fe::PlatFormInfos 接口（ops-nn dynamic_rnn，较少使用）
rnnParams.sysAicCoreNum = context->GetPlatformInfo()->GetCoreNumByType("AiCore");
// 注意：GetCoreNumByType("AiCore") 是 fe::PlatFormInfos 的方法，
// 新代码优先用 PlatformAscendC::GetCoreNumAic()
```

- 来源文件：
  - `{workspace_root}/ops-math/math/sinh/op_host/arch35/sinh_tiling_arch35.cpp`（行 103-114）
  - `{workspace_root}/ops-nn/rnn/single_layer_lstm_grad/op_host/single_layer_lstm_grad_tiling.cpp`（行 534-537）
  - `{workspace_root}/ops-nn/matmul/common/cmct/utils/host_utils.h`（行 24-33）
  - `{workspace_root}/ops-nn/rnn/dynamic_rnn/op_host/dynamic_lstm_tiling.cpp`（行 65-71）

---

<!-- @keywords: GetSocVersion, PlatformAscendC, SocVersion, RESERVED_VERSION, tiling侧, compileInfo -->
## §9 platform.GetSocVersion()

**用途**：在 tiling 函数内（`TilingContext` 或模板层）获取当前 SoC 版本，用于选择不同代码路径或写入 compileInfo 缓存。注意与 op_api 层的 `GetCurrentPlatformInfo().GetSocVersion()` 的使用场景区别：前者在 tiling 侧，后者在 aclnn 接口侧。

**平台**：both

```cpp
#include "tiling/platform/platform_ascendc.h"

// 典型用法：在模板注册层缓存 SocVersion（ops-math tiling_templates_registry）
auto platformInfoPtr = context->GetPlatformInfo();
if (platformInfoPtr == nullptr) {
    // fallback：从 compileInfo 读取缓存值
    auto compileInfoPtr = reinterpret_cast<const CompileInfoCommon*>(context->GetCompileInfo());
    soc_version = compileInfoPtr->socVersion;
} else {
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfoPtr);
    soc_version = static_cast<int32_t>(ascendcPlatform.GetSocVersion());
    OP_LOGD(context, "soc version is %d", soc_version);
    if (soc_version == (int32_t)platform_ascendc::SocVersion::RESERVED_VERSION) {
        OP_LOGE(op_type, "Do op tiling failed, cannot find soc version.");
        return ge::GRAPH_FAILED;
    }
}

// 在 tiling 函数中直接比较（ops-nn norm/masked_softmax）
platform_ascendc::SocVersion socVersion{platform_ascendc::SocVersion::RESERVED_VERSION};
auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
socVersion = ascendcPlatform.GetSocVersion();
if (socVersion == platform_ascendc::SocVersion::ASCEND910B) {
    // 910B 专用路径
}
```

- 来源文件：
  - `{workspace_root}/ops-math/common/inc/op_host/tiling_templates_registry.h`（行 100-114）
  - `{workspace_root}/ops-nn/norm/masked_softmax_with_rel_pos_bias/op_host/masked_softmax_with_rel_pos_bias_tiling.cpp`（行 184）

---

<!-- @keywords: CoreMemType, GetCoreMemSize, UB, L1, L2, L0_A, L0_B, L0_C, BT, FB, GetCoreMemBw -->
## §10 CoreMemType 枚举完整列表

**用途**：传给 `platform.GetCoreMemSize()` 查询各级片上存储的字节容量。ascend910b（membase）常用 UB/L1/L0；ascend950（regbase/arch35）额外使用 BT 和 FB。

**平台**：both（BT/FB 仅 ascend950 arch35 有效）

```cpp
#include "tiling/platform/platform_ascendc.h"

// 常用枚举值
platform_ascendc::CoreMemType::UB     // Unified Buffer（向量计算主存，两平台均有）
platform_ascendc::CoreMemType::L1     // L1 Buffer（片上 L1 缓存）
platform_ascendc::CoreMemType::L2     // L2 Buffer（片上 L2 缓存）
platform_ascendc::CoreMemType::L0_A   // L0_A Buffer（矩阵运算输入 A）
platform_ascendc::CoreMemType::L0_B   // L0_B Buffer（矩阵运算输入 B）
platform_ascendc::CoreMemType::L0_C   // L0_C Buffer（矩阵运算输出）
platform_ascendc::CoreMemType::BT     // BT Buffer（ascend950 arch35 专用）
platform_ascendc::CoreMemType::FB     // FB Buffer（ascend950 arch35 专用）

// arch35（ascend950）完整查询示例（ops-nn conv2d_v2_base_tiling）
ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L0_B, opInfo_->l0bSize);
ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L0_C, opInfo_->l0cSize);
ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB,   opInfo_->ubSize);
ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::BT,   opInfo_->btSize);
ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::FB,   opInfo_->fbSize);

// conv3d_v2（同时包含 L2 带宽查询）
ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::BT, compileInfoPtr->btSize);
ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::L2, compileInfoPtr->l2Size);
ascendcPlatform.GetCoreMemBw(platform_ascendc::CoreMemType::L2, compileInfoPtr->l2Rate);
```

- 来源文件：
  - `{workspace_root}/ops-nn/conv/conv2d_v2/op_host/op_tiling/arch35/conv2d_v2_base_tiling.cpp`（行 43-47）
  - `{workspace_root}/ops-nn/conv/conv3d_v2/op_host/op_tiling/conv3d_tiling.cpp`（行 58-64）

---

<!-- @keywords: GetOptionalInputTensor, GetOptionalInputDesc, OPTIONAL, nullptr, 可选输入, mask, bias -->
## §11 context->GetOptionalInputTensor() / GetOptionalInputTensorSize()

**用途**：获取可选输入张量的指针（若该输入未传入则返回 `nullptr`）。常用于有可选 mask/bias 输入的算子。`GetOptionalInputTensorSize()` 不是 TilingContext 的成员，而是各算子自行封装的工具函数。

**平台**：both

```cpp
// GetOptionalInputTensor：TilingContext 成员方法
// 返回类型：const gert::Tensor*（为 nullptr 表示该可选输入未提供）

// 用法一：检查可选输入是否存在（ops-nn init_embedding_hash_table arch35）
auto *sampledValuesTensor = context->GetOptionalInputTensor(OPTIONAL_INPUT_SAMPLED_VALUES_IDX);
auto sampledValuesDescPtr = context->GetOptionalInputDesc(OPTIONAL_INPUT_SAMPLED_VALUES_IDX);
if (sampledValuesTensor != nullptr) {
    OP_CHECK_IF((sampledValuesDescPtr != nullptr) &&
                (sampledValuesDescPtr->GetDataType() != ge::DT_FLOAT),
                OP_LOGE(context, "sampledValues dtype must be float"), return ge::GRAPH_FAILED);
}

// 用法二：直接获取 shape（ops-nn fused_linear_cross_entropy_loss_grad）
auto softmaxShape = context->GetOptionalInputTensor(INDEX_7)->GetOriginShape();

// 用法三：带 nullptr 保护的可选输入分支（同一文件，更安全）
auto softmax = context->GetOptionalInputTensor(INDEX_7);
if (softmax == nullptr) {
    OP_LOGD(context->GetNodeName(), "Entering MemFriendlyTilingFunc.");
    // 走不含该可选输入的路径
}

// 用法四：ops-nn masked_softmax_with_rel_pos_bias（可选 mask）
auto attenMaskTensor = context_->GetOptionalInputTensor(1);
existAtten = false;
if (attenMaskTensor != nullptr) {
    existAtten = true;
}
```

- 来源文件：
  - `{workspace_root}/ops-nn/hash/init_embedding_hash_table/op_host/arch35/init_embedding_hash_table_tiling_arch35.cpp`（行 54-57）
  - `{workspace_root}/ops-nn/matmul/fused_linear_cross_entropy_loss_grad/op_host/fused_linear_cross_entropy_loss_grad_tiling.cpp`（行 33、582-584）
  - `{workspace_root}/ops-nn/norm/masked_softmax_with_rel_pos_bias/op_host/masked_softmax_with_rel_pos_bias_tiling.cpp`（行 360-363）

---

<!-- @keywords: GetCompiledInfo, GetCompileInfo, TilingParseContext, TilingContext, reinterpret_cast, 编译期, 运行时 -->
## §12 GetCompiledInfo() vs GetCompileInfo()

**区别总结**：这是两个不同 context 上的同名近似方法，极易混淆。

| 方法 | 所属 context | 调用时机 | 返回类型 |
|------|-------------|---------|---------|
| `context->GetCompiledInfo<T>()` | `gert::TilingParseContext*` | TilingParse 阶段（compile 时） | `T*`（类型安全模板） |
| `context->GetCompileInfo()` | `gert::TilingContext*` | Tiling 运行时（runtime 时） | `const void*`（需手动 reinterpret_cast） |

```cpp
// GetCompiledInfo<T>()：在 TilingPrepare 函数中使用（compile 阶段写入）
// 来源：ops-math math/sinh/op_host/arch35/sinh_tiling_arch35.cpp
ge::graphStatus TilingPrepareForSinh(gert::TilingParseContext* context)
{
    auto compileInfoPtr = context->GetCompiledInfo<SinhCompileInfo>();
    OP_CHECK_NULL_WITH_CONTEXT(context, compileInfoPtr);
    auto platformInfo = context->GetPlatformInfo();
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
    compileInfoPtr->coreNum = ascendcPlatform.GetCoreNumAiv();
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, compileInfoPtr->ubSize);
    return ge::GRAPH_SUCCESS;
}

// GetCompileInfo()：在 Tiling 函数中使用（runtime 阶段读取）
// 来源：ops-math math/minimum/op_host/arch35/minimum_tiling_arch35.cpp
ge::graphStatus TilingForMinimum(gert::TilingContext* context)
{
    auto compileInfo = reinterpret_cast<const BroadcastCompileInfo*>(context->GetCompileInfo());
    OP_CHECK_NULL_WITH_CONTEXT(context, compileInfo);
    return TilingRegistry::GetInstance().DoTilingImpl(context);
}

// 文档示例（ops-math aicore_develop_guide.md）
// auto compileInfo = context->GetCompiledInfo<CompileInfo>();   // TilingParse 侧
// OP_CHECK_NULL_WITH_CONTEXT(context, compileInfo);
```

- 来源文件：
  - `{workspace_root}/ops-math/math/sinh/op_host/arch35/sinh_tiling_arch35.cpp`（行 101-111）
  - `{workspace_root}/ops-math/math/minimum/op_host/arch35/minimum_tiling_arch35.cpp`（行 140-153）
  - `{workspace_root}/ops-math/docs/zh/develop/aicore_develop_guide.md`（行 128-133）

---

<!-- @keywords: GetOptionalInputShape, ShapeAndRange, GetStorageShape, nullptr, 可选输入shape -->
## §13 GetOptionalInputShape() 返回类型

**用途**：获取可选输入的 shape 描述指针，若可选输入未传入则返回 `nullptr`。返回类型为 `const gert::ShapeAndRange*`（指向 shape + range 联合描述对象）。

**平台**：both

```cpp
// 返回类型：const gert::ShapeAndRange*（nullptr 表示未提供该可选输入）
// 通过 ->GetStorageShape() 获取 gert::Shape 引用

// 来源：ops-nn rnn/dynamic_rnnv2/op_host/dynamic_rnnv2_tiling.cpp
bool DynamicRNNV2Tiling::CheckInitParamsShape(gert::TilingContext* context) {
    auto bInput    = context->GetOptionalInputShape(3);  // const gert::ShapeAndRange*
    auto seqInput  = context->GetOptionalInputShape(4);
    auto inithInput = context->GetOptionalInputShape(5);
    auto initcInput = context->GetOptionalInputShape(6);

    if (bInput != nullptr) {
        auto bShape = bInput->GetStorageShape();  // gert::Shape
        // 使用 bShape.GetDim(i), bShape.GetDimNum() 等
    }
    biasShape != nullptr ? dynamicRnnParams.isBias = 1 : dynamicRnnParams.isBias = 0;
}
```

- 来源文件：`{workspace_root}/ops-nn/rnn/dynamic_rnnv2/op_host/dynamic_rnnv2_tiling.cpp`（行 54-62）

---

<!-- @keywords: KERNEL_TYPE_AIV_ONLY, KERNEL_TYPE_AIC_ONLY, KERNEL_TYPE_MIX_AIV_1_0, KERNEL_TYPE_MIX_AIC_1_2, KERNEL_TASK_TYPE_DEFAULT, 核类型 -->
## §14 KERNEL_TYPE 枚举完整列表

**用途**：在 kernel 入口函数（`_apt.cpp` 或 `_regbase.h`）中通过 `KERNEL_TASK_TYPE_DEFAULT(type)` 宏声明本 kernel 的 AICore/AIV 使用模式，影响调度器的核分配方式。

**平台**：ascend950（arch35 regbase 范式）

```cpp
// 声明方式
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);    // 纯向量核（最常用）
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIC_ONLY);    // 纯矩阵核（matmul 类）
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0); // 混合：1 AIV + 0 AIC（nll_loss_grad 等）
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2); // 混合：1 AIC + 2 AIV（sparse matmul 等）
```

| 枚举值 | 含义 | 典型算子 |
|--------|------|---------|
| `KERNEL_TYPE_AIV_ONLY` | 仅使用 AIV（向量）核 | leaky_relu、relu、gelu 等大多数激活函数 |
| `KERNEL_TYPE_AIC_ONLY` | 仅使用 AIC（矩阵）核 | gemm_v3、batch_mat_mul_v3、transpose_batch_mat_mul |
| `KERNEL_TYPE_MIX_AIV_1_0` | 1 AIV + 0 AIC 混合调度 | nll_loss_grad、dynamic_mx_quant、dynamic_quant_v2 |
| `KERNEL_TYPE_MIX_AIC_1_2` | 1 AIC + 2 AIV 混合调度 | sparse4to2quant_matmul、transpose_quant_batch_mat_mul、fused_linear_online_max_sum |

```cpp
// 示例：激活函数（ops-nn activation/leaky_relu/op_kernel/leaky_relu_apt.cpp）
__global__ __aicore__ void leaky_relu_apt(...)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(LeakyReluTilingData);
    // ...
}

// 示例：矩阵算子（ops-nn matmul/batch_mat_mul_v3/op_kernel/batch_mat_mul_v3_apt.cpp）
__global__ __aicore__ void batch_mat_mul_v3_apt(...)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIC_ONLY);
    // ...
}

// 示例：1 AIC + 2 AIV（ops-nn matmul/sparse4to2quant_matmul）
__global__ __aicore__ void sparse4to2quant_matmul_apt(...)
{
    GET_TILING_DATA_WITH_STRUCT(SparseQmm::Sparse4to2QuantMatmulTilingData, tilingData, tiling);
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
    // ...
}
```

- 来源文件：
  - `{workspace_root}/ops-nn/activation/leaky_relu/op_kernel/leaky_relu_apt.cpp`
  - `{workspace_root}/ops-nn/matmul/batch_mat_mul_v3/op_kernel/batch_mat_mul_v3_apt.cpp`
  - `{workspace_root}/ops-nn/matmul/sparse4to2quant_matmul/op_kernel/sparse4to2quant_matmul.cpp`
  - `{workspace_root}/ops-nn/loss/nll_loss_grad/op_kernel/nll_loss_grad_apt.cpp`
  - `{workspace_root}/ops-nn/matmul/fused_linear_online_max_sum/op_kernel/fused_linear_online_max_sum.cpp`
