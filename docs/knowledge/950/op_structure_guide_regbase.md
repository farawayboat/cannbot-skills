<!-- @file: op_structure_guide_regbase.md
     @topic: structure, directory, file_layout, template, regbase
     @agents: master_agent, implementer
     @platform: ascend950 -->
# 算子工程结构指南 (ascend950 regbase 模式)

本文档说明 ascend950 平台上 Ascend C 算子在 **regbase 编程模式** 下的完整工程结构、各文件职责和实现模板。
ascend950 regbase 使用 **arch35 架构**，核心文件为 `_apt.cpp` + `_regbase.h`，tiling 位于 `arch35/` 子目录。

<!-- @keywords: 目录布局, _apt.cpp, _regbase.h, _struct.h, arch35, op_host, op_kernel, CMakeLists, add_all_modules_sources, add_modules_sources -->
## 1. 目录结构

### 1.1 ops-math regbase 目录布局（ascend950 典型）

```
<category>/<op_name>/
├── CMakeLists.txt              # 构建配置
├── README.md                   # 算子文档
├── op_host/                    # Host 侧实现
│   ├── <op_name>_def.cpp       # 算子定义（输入/输出/属性/dtype）
│   ├── <op_name>_infershape.cpp # Shape 推导
│   ├── arch35/                 # 架构相关 tiling
│   │   ├── <op_name>_tiling_arch35.cpp  # Tiling 策略实现
│   │   └── <op_name>_tiling_arch35.h    # Tiling 类声明
│   └── config/                 # 二进制配置（可选，可自动生成）
│       └── ascend950/          # SoC 特定配置
├── op_kernel/                  # Kernel 侧实现
│   ├── <op_name>_apt.cpp       # 核函数入口（APT = Auto Pipeline Template）
│   ├── <op_name>_struct.h      # TilingData 结构体 + TilingKey 声明
│   └── arch35/                 # 架构相关 regbase kernel
│       └── <op_name>_regbase.h # regbase 计算实现
├── examples/                   # 使用示例
│   ├── test_aclnn_<op_name>.cpp # aclnn 接口调用示例
│   └── test_geir_<op_name>.cpp  # GE IR 图模式示例（可选）
└── tests/                      # 单元测试
    └── ut/
        ├── op_host_test/       # Tiling 测试
        └── op_kernel_test/     # Kernel 测试
```

> 实际文件路径因算子而异，可通过 `docs/operator_catalog.json` 中各算子的 `files` 字段查询精确路径。

### 1.2 关键文件名

| 文件 | regbase (ascend950) |
|------|-------------------|
| 核函数入口 | `<op>_apt.cpp` |
| Kernel 实现 | `arch35/<op>_regbase.h` |
| TilingData | `<op>_struct.h`（裸 struct） |
| Tiling 实现 | `op_host/arch35/<op>_tiling_arch35.cpp` |
| opFile.value | `"{op}_apt"` |
| AddConfig SoC | `"ascend950"` |

### 1.3 CMakeLists.txt（ops-math 仓库）

ops-math 仓库使用 `add_all_modules_sources()` 宏：

```cmake
set(SUPPORT_COMPUTE_UNIT "ascend950")
set(SUPPORT_TILING_DIR "arch35")
add_all_modules_sources(
    OPTYPE <op_name>
    ACLNNTYPE aclnn            # 新建自定义算子推荐 aclnn
    COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR}
    DISABLE_IN_OPP TRUE        # 自定义算子设置 TRUE
)
```

| 维度 | ops-math |
|------|----------|
| 构建宏 | `add_all_modules_sources()` |
| 调用位置 | 算子根目录 CMakeLists.txt |
| 类别发现 | 手动 `add_subdirectory` |
| 新增算子 | 需修改类别 CMakeLists |

> **致命陷阱**：`add_all_modules_sources()` 是 ops-math 专用宏。在 ops-nn / ops-cv / ops-transformer 仓库中**严禁使用**此宏，必须使用 `add_modules_sources()` 并传入 `HOSTNAME` 参数。混用会导致编译失败。

如果在 ops-nn 仓库中实现 ascend950 算子，使用 `add_modules_sources`：

```cmake
set(SUPPORT_COMPUTE_UNIT "ascend950")
set(SUPPORT_TILING_DIR "arch35")
add_modules_sources(HOSTNAME ${OPHOST_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE <op_name> ACLNNTYPE aclnn COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR} DISABLE_IN_OPP TRUE)
```

<!-- @keywords: _def.cpp, _infershape.cpp, _tiling_arch35.cpp, _regbase.h, _apt.cpp, _struct.h, BEGIN_TILING_DATA_DEF, InferShape4Elewise, CompileInfo, TilingPrepare, graph/types.h禁止 -->
## 2. 各文件详解

### 2.1 op_host/<op_name>_def.cpp — 算子定义

**职责：** 声明算子的输入、输出、属性、支持的数据类型和硬件配置。

**模板：**

```cpp
#include "register/op_def_registry.h"

namespace ops {
class OpName : public OpDef {
public:
    explicit OpName(const char* name) : OpDef(name)
    {
        // === 输入定义 ===
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});

        // === 输出定义 ===
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});

        // === 属性定义（可选）===
        this->Attr("alpha").AttrType(OPTIONAL).Float(1.0);
        this->Attr("axis").AttrType(REQUIRED).Int(0);

        // === AI Core 配置（ascend950）===
        OpAICoreConfig aicoreConfig;
        aicoreConfig.DynamicCompileStaticFlag(true)
            .DynamicFormatFlag(false)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .NeedCheckSupportFlag(false)
            .PrecisionReduceFlag(true)
            .ExtendCfgInfo("opFile.value", "<op_name>_apt");  // 指向 _apt.cpp 入口
        this->AICore().AddConfig("ascend950", aicoreConfig);  // 注册 ascend950
    }
};

OP_ADD(OpName);
}  // namespace ops
```

**关键规则：**
- 类名采用 PascalCase（如 `LeakyRelu`），与算子名一致
- Input/Output 的 DataType 和 Format 数组**长度必须一一对应**
- `ExtendCfgInfo("opFile.value", "xxx_apt")` — ascend950 regbase 必须带 `_apt` 后缀
- `AddConfig("ascend950", ...)` — 注册 ascend950 SoC

### 2.2 op_host/<op_name>_infershape.cpp — Shape 推导

**职责：** 根据输入 shape 推导输出 shape。（与平台无关，共享逻辑）

**简单情况（elementwise，输出 shape = 输入 shape）：**

```cpp
#include "register/op_impl_registry.h"
#include "infershape_elewise_util.h"

using namespace ge;
using namespace Ops::Base;

namespace ops {
IMPL_OP_INFERSHAPE(OpName).InferShape(InferShape4Elewise);
}  // namespace ops
```

**自定义 shape 推导：**

```cpp
namespace ops {
static ge::graphStatus InferShapeForXxx(gert::InferShapeContext* context)
{
    auto inputShape = context->GetInputShape(0);
    auto outputShape = context->GetOutputShape(0);
    *outputShape = *inputShape;
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(OpName).InferShape(InferShapeForXxx);
}  // namespace ops
```

### 2.3 op_host/arch35/<op_name>_tiling_arch35.h — Tiling 类声明

**职责：** 声明 Tiling 类和编译期信息结构。

```cpp
#ifndef OPS_XXX_TILING_ARCH35_H
#define OPS_XXX_TILING_ARCH35_H

#include "register/tilingdata_base.h"
#include "../../op_kernel/<op_name>_struct.h"

using namespace XxxNs;

namespace optiling {

struct XxxCompileInfo {
    uint64_t coreNum = 0;
    uint64_t ubSize = 0;
};

class XxxTiling {
public:
    explicit XxxTiling(gert::TilingContext *context) : tilingContext(context) {};
    ge::graphStatus RunTiling();

protected:
    ge::graphStatus CalcOutputDtype();
    ge::graphStatus SetTilingData();

private:
    gert::TilingContext *tilingContext;
    ge::DataType outputDtype;
    XxxTilingData* tiling;
};

}  // namespace optiling
#endif
```

### 2.4 op_host/arch35/<op_name>_tiling_arch35.cpp — Tiling 策略实现

**职责：** 计算数据分片方式，决定多核并行度和内存使用。

```cpp
#include "<op_name>_tiling_arch35.h"
#include <graph/utils/type_utils.h>
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"
#include "register/op_def_registry.h"
#include "register/tilingdata_base.h"
using namespace ge;
using namespace XxxNs;

namespace optiling {
constexpr uint64_t XXX_TILING_KEY = 101;
constexpr uint64_t XXX_WORKSPACE_RESERVE = 16777216; // 16MB

ge::graphStatus XxxTiling::RunTiling()
{
    CalcOutputDtype();
    tiling = tilingContext->GetTilingData<XxxTilingData>();

    // 手写 tiling 逻辑：计算 totalLength, tileLength, blockNum
    auto inputShape = tilingContext->GetInputShape(0);
    uint32_t totalLength = 1;
    for (size_t i = 0; i < inputShape->GetStorageShape().GetDimNum(); i++) {
        totalLength *= inputShape->GetStorageShape().GetDim(i);
    }

    auto compileInfo = tilingContext->GetCompiledInfo<XxxCompileInfo>();
    uint32_t blockNum = compileInfo->coreNum;
    uint32_t tileLength = totalLength / blockNum;

    tiling->totalLength = totalLength;
    tiling->tileLength = tileLength;
    tiling->blockNum = blockNum;

    auto attrs = tilingContext->GetAttrs();
    const float* alphaPtr = attrs->GetAttrPointer<float>(0);
    if (alphaPtr) tiling->alpha = *alphaPtr;

    SetTilingData();
    return ge::GRAPH_SUCCESS;
}

ge::graphStatus XxxTiling::SetTilingData()
{
    size_t* ws = tilingContext->GetWorkspaceSizes(1);
    ws[0] = XXX_WORKSPACE_RESERVE;
    tilingContext->SetTilingKey(XXX_TILING_KEY);
    tilingContext->SetBlockDim(tiling->blockNum);
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus TilingForXxx(gert::TilingContext *context)
{
    XxxTiling xxxTiling(context);
    return xxxTiling.RunTiling();
}

ge::graphStatus TilingPrepareForXxx(gert::TilingParseContext* context)
{
    auto info = context->GetCompiledInfo<XxxCompileInfo>();
    fe::PlatFormInfos* platInfo = context->GetPlatformInfo();
    auto platform = platform_ascendc::PlatformAscendC(platInfo);
    info->coreNum = platform.GetCoreNumAiv();
    platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, info->ubSize);
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_OPTILING(OpName)
    .Tiling(TilingForXxx)
    .TilingParse<XxxCompileInfo>(TilingPrepareForXxx);
}  // namespace optiling
```

### 2.5 op_kernel/<op_name>_struct.h — TilingData 结构 + TilingKey

**职责：** 定义 Host->Kernel 传递的数据结构。ascend950 regbase 使用 `BEGIN_TILING_DATA_DEF` 宏。

**elementwise 算子：**

```cpp
#ifndef XXX_STRUCT_H
#define XXX_STRUCT_H

#include "register/tilingdata_base.h"

namespace XxxNs {
BEGIN_TILING_DATA_DEF(XxxTilingData)
    TILING_DATA_FIELD_DEF(uint32_t, totalLength);
    TILING_DATA_FIELD_DEF(uint32_t, tileLength);
    TILING_DATA_FIELD_DEF(uint32_t, blockNum);
END_TILING_DATA_DEF;
}
#endif
```

**broadcast 算子（需要声明 TilingKey 字段）：**

```cpp
#ifndef XXX_STRUCT_H
#define XXX_STRUCT_H

#include "atvoss/broadcast/broadcast_base_struct.h"

ASCENDC_TPL_ARGS_DECL(OpName, BRC_TEMP_SCH_MODE_KEY_DECL(schMode));
ASCENDC_TPL_SEL(ASCENDC_TPL_ARGS_SEL(BRC_TEMP_SCH_MODE_KEY_SEL(schMode)));
#endif
```

### 2.5.1 Kernel 侧 vs Host 侧 TilingData 定义方式（致命陷阱）

**严重级别**：编译错误（100% 复现）

**ops-math regbase 模式**（推荐）：
- `op_kernel/<op>_struct.h` 使用 `BEGIN_TILING_DATA_DEF` 宏定义 tiling 结构
- 两侧共享同一个 struct 定义（host include kernel 的 struct 头文件）

```cpp
// 正确：op_kernel/ 下使用 BEGIN_TILING_DATA_DEF 宏
namespace MyOpNs {
BEGIN_TILING_DATA_DEF(MyOpTilingData)
    TILING_DATA_FIELD_DEF(uint32_t, totalLength);
    TILING_DATA_FIELD_DEF(uint32_t, tileLength);
    TILING_DATA_FIELD_DEF(uint32_t, blockNum);
END_TILING_DATA_DEF;
}
```

### 2.5.2 Kernel 代码禁止包含 Host 头文件（致命陷阱）

**严重级别**：编译错误（237 个 expected identifier 错误）

op_kernel/ 目录下的文件**绝对禁止**包含以下 host 侧头文件：

```cpp
// 错误：op_kernel/<op>.cpp 或 _regbase.h 中
#include "graph/types.h"      // host 头文件，定义 DT_ 枚举与 kernel 冲突

// 正确：op_kernel/ 中只包含
#include "kernel_operator.h"
#include "<op>_struct.h"       // 自己的 struct
```

### 2.6 op_kernel/arch35/<op_name>_regbase.h — regbase 计算实现

**职责：** 使用 MicroAPI 命令式实现计算逻辑，在 `__VEC_SCOPE__` 内操作 RegTensor/MaskReg。

参见 `implementer.md` 中的 ascend950 实现模板（regbase）节。

### 2.7 op_kernel/<op_name>_apt.cpp — 核函数入口

**职责：** 核函数入口点，解析 tiling，根据 TilingKey 分发到不同的 kernel 实现。

```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "arch35/<op_name>_regbase.h"
#include "<op_name>_struct.h"

using namespace AscendC;
using namespace XxxNs;

extern "C" __global__ __aicore__ void op_name(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(XxxTilingData);
    GET_TILING_DATA_WITH_STRUCT(XxxTilingData, tilingData, tiling);

    TPipe pipe;
    if (TILING_KEY_IS(101UL)) {
        XxxRegbase<DTYPE_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    }
}
```

### 2.8 examples/test_aclnn_<op_name>.cpp — 使用示例

标准模板（关键流程）：

```cpp
int main() {
    aclInit(nullptr);
    aclrtSetDevice(0);
    aclrtCreateStream(&stream);

    CreateAclTensor(hostData, shape, &deviceAddr, ACL_FLOAT, &tensor);

    aclnnXxxGetWorkspaceSize(input, output, &workspaceSize, &executor);
    aclrtMalloc(&workspaceAddr, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
    aclnnXxx(workspaceAddr, workspaceSize, executor, stream);

    aclrtSynchronizeStream(stream);
    aclrtMemcpy(result, ..., ACL_MEMCPY_DEVICE_TO_HOST);

    aclDestroyTensor(...);
    aclrtFree(...);
    aclrtDestroyStream(stream);
    aclFinalize();
}
```

<!-- @keywords: elementwise, broadcast, 带属性算子, BroadcastBaseTiling, ASCENDC_TPL_ARGS_DECL, MicroAPI -->
## 3. 不同算子类型的文件差异

### 3.1 一元 elementwise（如 abs, relu, exp）

| 组件 | 特点 |
|------|------|
| _def.cpp | 1 个 Input + 1 个 Output |
| _infershape.cpp | 使用 `InferShape4Elewise` |
| _tiling_arch35.cpp | 手写 tiling 逻辑（计算 totalLength / tileLength / blockNum） |
| _struct.h | 手写 tiling 结构（`BEGIN_TILING_DATA_DEF` 宏） |
| _regbase.h | MicroAPI 单输入计算（Load -> Compute -> Store） |
| _apt.cpp | TILING_KEY_IS 分发到 regbase kernel |

### 3.2 二元 broadcast（如 add, sub, mul）

| 组件 | 特点 |
|------|------|
| _def.cpp | 2 个 Input + 1 个 Output，dtype 组合更多 |
| _infershape.cpp | 需要 broadcast shape 推导 |
| _tiling_arch35.cpp | 使用 `BroadcastBaseTiling`，需处理 mixed dtype |
| _struct.h | 使用 `ASCENDC_TPL_ARGS_DECL` 声明 schMode |
| _regbase.h | MicroAPI 双输入计算（Load x2 -> Compute -> Store） |
| _apt.cpp | TILING_KEY_IS 分发到 regbase kernel |

### 3.3 带属性的算子（如 elu, leaky_relu）

| 组件 | 特点 |
|------|------|
| _def.cpp | 增加 `this->Attr("alpha").AttrType(OPTIONAL).Float(1.0)` |
| _tiling_arch35.cpp | 通过 `GetAttrs()->GetAttrPointer<float>(pos)` 读取属性，写入 TilingData |
| _struct.h | TilingData 增加自定义字段（如 `float alpha`） |
| _regbase.h | 从 TilingData 读取属性字段在 MicroAPI 计算中使用 |
| _apt.cpp | 通过 TilingData 传入属性值 |

<!-- @keywords: coding_conventions, 命名规范 -->
## 4. 命名规范

命名规范详见 `coding_conventions.md`。

<!-- @keywords: include, kernel_operator.h, register/op_def_registry.h, tiling_api.h, platform_ascendc.h, kernel_tiling.h -->
## 5. Include 路径惯例

```cpp
// Host 侧 includes
#include "register/op_def_registry.h"       // _def.cpp
#include "register/op_impl_registry.h"      // _infershape.cpp, _tiling.cpp
#include "register/tilingdata_base.h"       // _tiling.cpp
#include "tiling/tiling_api.h"              // _tiling.cpp
#include "tiling/platform/platform_ascendc.h"  // _tiling.cpp (获取平台信息)
#include "infershape_elewise_util.h"        // _infershape.cpp (elementwise)

// Kernel 侧 includes
#include "kernel_operator.h"                // _apt.cpp (核心头文件)
#include "kernel_tiling/kernel_tiling.h"    // _apt.cpp

// 交叉引用
#include "../../op_kernel/arch35/<op_name>_regbase.h"  // kernel 头文件引用
#include "../../op_kernel/<op_name>_struct.h"            // _tiling.h 中引用
```

<!-- @keywords: dependency_parser, OPTYPE, add_subdirectory, is not exists, 算子注册, 构建系统 -->
## 6. 仓库级算子注册与 dependency_parser 可发现性

**重要**：算子代码目录创建后，必须确保该算子能被仓库的构建系统发现。ops-nn / ops-transformer 等仓库使用 `scripts/util/dependency_parser.py` 解析算子依赖关系。

**如果 dependency_parser 找不到你的算子**，编译会在最早期就失败，报错：`<op_name> is not exists, please check.`

**确保可发现性的检查清单**：
1. 算子目录必须位于正确的 category 子目录下
2. 算子根 CMakeLists.txt 中的 `OPTYPE` 值必须与目录名一致
3. 如果仓库有中央注册文件，新算子必须被添加到该列表中
4. 不要在 `op_host/CMakeLists.txt` 中写 'NOTE: not used' 注释
5. 编译前可用以下命令预验证：
   ```bash
   cd {workspace_root}/<repo> && python scripts/util/dependency_parser.py --ops <op_name>
   ```

<!-- @keywords: operator_list.yaml, CI, does not configed op, scripts/ci, 算子注册, build.sh -->
## 7. CI 构建系统算子注册（operator_list.yaml）

**重要**：新算子代码写入目标仓库后，还需注册到 CI 构建配置文件中。

### 7.1 注册必要性

未注册时 `build.sh` 报错：`ERROR: does not configed op: <op_name>`

### 7.2 注册文件路径

```
<repo>/scripts/ci/ascend950/ops_<repo-suffix>_operator_list.yaml
```

常见路径：

| 仓库 | 路径 |
|------|------|
| ops-math | `scripts/ci/ascend950/ops_math_operator_list.yaml` |
| ops-nn | `scripts/ci/ascend950/ops_nn_operator_list.yaml` |
| ops-transformer | `scripts/ci/ascend950/ops_transformer_operator_list.yaml` |

### 7.3 注册规则

1. 使用 snake_case 算子名（与目录名一致）
2. 按字母序插入
3. YAML 格式：通常是 `- op_name` 格式

### 7.4 关系图

```
新算子代码目录创建
     |
dependency_parser 注册（§6）  <->  CI operator_list.yaml 注册（§7）
     |                                       |
build.sh 能发现算子               build.sh 能编译算子
```

两个注册都必须完成，缺一不可。
