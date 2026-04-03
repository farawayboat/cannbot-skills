<!-- @file: op_structure_guide.md
     @topic: structure, directory, file_layout, template
     @agents: master_agent, implementer
     @platform: ascend910b -->
# 算子工程结构指南 (ascend910b membase)

本文档说明 ascend910b 平台上 Ascend C 算子的完整工程结构、各文件职责和实现模板。
ascend910b 使用 **membase 编程范式**（membase API），核心文件为 `<op>.cpp` + `<op>.h`，tiling 位于 `op_host/` 直接下或 `pipeline/` 子目录。

<!-- @keywords: op_host, op_kernel, op_graph, framework, examples, CMakeLists.txt, _def.cpp, _infershape.cpp, _tiling.cpp, 目录布局 -->
## 1. 目录结构

### 1.1 ops-nn membase 目录布局（ascend910b 典型）

```
<category>/<op_name>/                     # 例如 norm/rms_norm/
├── CMakeLists.txt                        # 子目录遍历 或 直接 add_modules_sources
├── README.md
├── op_host/                              # Host 侧
│   ├── CMakeLists.txt                    # add_modules_sources（模式 B 时存在）
│   ├── <op_name>_def.cpp                 # 算子定义
│   ├── <op_name>_infershape.cpp          # Shape 推导
│   ├── <op_name>_tiling.cpp              # Tiling 实现（直接在 op_host/ 下）
│   ├── <op_name>_tiling.h                # Tiling 头文件
│   └── config/                           # SoC 特定配置
│       └── ascend910b/
│           └── <op_name>_binary.json
├── op_kernel/                            # Kernel 侧
│   ├── <op_name>.cpp                     # 核函数入口（无 _apt 后缀）
│   ├── <op_name>.h                       # Kernel 类实现（membase）
│   ├── <op_name>_base.h                  # 基类（可选，多变体算子）
│   ├── <op_name>_split_d.h              # 变体子类（可选）
│   ├── <op_name>_tiling_data.h           # TilingData（BEGIN_TILING_DATA_DEF 风格）
│   └── (无 arch35/ 子目录)
├── op_graph/                             # 图融合（可选）
│   ├── CMakeLists.txt                    # add_graph_plugin_sources()
│   └── <op_name>_proto.h
├── framework/                            # ONNX 插件（可选）
│   ├── CMakeLists.txt                    # add_onnx_plugin_sources()
│   └── npu_<op_name>_onnx_plugin.cpp
├── op_api/                               # 自定义 aclnn 接口（可选）
│   └── aclnn_<op_name>.cpp
├── examples/
│   └── test_aclnn_<op_name>.cpp
└── tests/
    ├── st/                               # 系统测试
    │   └── aclnn<OpName>/
    └── ut/                               # 单元测试
```

### 1.2 关键文件名

| 文件 | membase (ascend910b) |
|------|---------------------|
| 核函数入口 | `<op>.cpp` |
| Kernel 实现 | `<op>.h` |
| TilingData | `<op>_tiling_data.h`（BEGIN_TILING_DATA_DEF 宏） |
| Tiling 实现 | `op_host/<op>_tiling.cpp` 或 `op_host/pipeline/<op>_tiling_pipeline.cpp` |
| opFile.value | `"{op}"`（无 _apt 后缀） |
| AddConfig SoC | `"ascend910b"` |

### 1.3 CMakeLists.txt（ops-nn / ops-transformer 仓库）

ops-nn 仓库使用 `add_modules_sources()` 宏（两种模式）：

```cmake
# 模式 A：算子根目录直接调用（简单算子）
set(SUPPORT_COMPUTE_UNIT "ascend910b")
add_modules_sources(HOSTNAME ${OPHOST_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE <op_name> ACLNNTYPE aclnn COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    DISABLE_IN_OPP TRUE)

# 模式 B：op_host/CMakeLists.txt 调用（复杂算子，根 CMakeLists 只做子目录遍历）
add_modules_sources(HOSTNAME ${OPHOST_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE <op_name> ACLNNTYPE aclnn DEPENDENCIES <dep_if_any>)
```

| 维度 | ops-nn / ops-transformer |
|------|------------------------|
| 构建宏 | `add_modules_sources()` |
| 调用位置 | 算子根目录或 op_host/ |
| 类别发现 | `file(GLOB)` 自动发现 |
| 子模块管理 | op_host/op_graph/framework 各有 CMakeLists |
| 新增算子 | 无需修改（自动发现） |

> **致命陷阱**：`add_all_modules_sources()` 是 ops-math 专用宏。在 ops-nn / ops-cv / ops-transformer 仓库中**严禁使用**此宏。混用会导致编译失败（CMake 找不到宏定义）。`validate_op.py` 已将此检测为 error 级别。

<!-- @keywords: _def.cpp, _infershape.cpp, _tiling.h, _tiling.cpp, _tiling_data.h, .cpp, .h, BEGIN_TILING_DATA_DEF, GET_TILING_DATA, 算子定义, Shape推导, 核函数入口 -->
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

        // === AI Core 配置（ascend910b）===
        OpAICoreConfig aicoreConfig;
        aicoreConfig.DynamicCompileStaticFlag(true)
            .DynamicFormatFlag(false)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .NeedCheckSupportFlag(false)
            .PrecisionReduceFlag(true)
            .ExtendCfgInfo("opFile.value", "<op_name>");  // 无 _apt 后缀
        this->AICore().AddConfig("ascend910b", aicoreConfig);  // 注册 ascend910b
    }
};

OP_ADD(OpName);
}  // namespace ops
```

**关键规则：**
- 类名采用 PascalCase（如 `LeakyRelu`），与算子名一致
- Input/Output 的 DataType 和 Format 数组**长度必须一一对应**
- `ExtendCfgInfo("opFile.value", "xxx")` — ascend910b membase **无** `_apt` 后缀
- `AddConfig("ascend910b", ...)` — 注册 ascend910b SoC

### 2.2 op_host/<op_name>_infershape.cpp — Shape 推导

**职责：** 根据输入 shape 推导输出 shape。（与平台无关，共享逻辑）

```cpp
#include "register/op_impl_registry.h"
#include "infershape_elewise_util.h"

using namespace ge;
using namespace Ops::Base;

namespace ops {
IMPL_OP_INFERSHAPE(OpName).InferShape(InferShape4Elewise);
}  // namespace ops
```

### 2.3 op_host/<op_name>_tiling.h — Tiling 头文件

**职责：** 声明 TilingData 和 tiling 相关常量。membase 使用 `BEGIN_TILING_DATA_DEF` 宏。

```cpp
#ifndef OPS_XXX_TILING_H
#define OPS_XXX_TILING_H

#include "register/tilingdata_base.h"

BEGIN_TILING_DATA_DEF(XxxTilingData)
    TILING_DATA_FIELD_DEF(uint64_t, totalLength);
    TILING_DATA_FIELD_DEF(uint64_t, tileNum);
    TILING_DATA_FIELD_DEF(float, alpha);
END_TILING_DATA_DEF;

#endif
```

### 2.4 op_host/<op_name>_tiling.cpp — Tiling 策略实现

**职责：** 计算数据分片方式，决定多核并行度和内存使用。

```cpp
#include "<op_name>_tiling.h"
#include "register/op_impl_registry.h"
#include "tiling/tiling_api.h"
#include "tiling/platform/platform_ascendc.h"
using namespace ge;

namespace optiling {

static ge::graphStatus TilingForXxx(gert::TilingContext *context)
{
    // 1. 获取平台信息
    auto platformInfo = context->GetPlatformInfo();
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfo);
    uint32_t coreNum = ascendcPlatform.GetCoreNum();
    uint64_t ubSize;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

    // 2. 获取 shape
    auto inputShape = context->GetInputShape(0);
    uint64_t totalLength = inputShape->GetStorageShape().GetShapeSize();

    // 3. 计算分片
    uint32_t useCoreNum = std::min(coreNum, (uint32_t)totalLength);
    uint64_t tileNum = (totalLength + useCoreNum - 1) / useCoreNum;

    // 4. 填充 TilingData
    auto* tilingData = context->GetTilingData<XxxTilingData>();
    tilingData->set_totalLength(totalLength);
    tilingData->set_tileNum(tileNum);

    // 5. 读取属性（如有）
    auto attrs = context->GetAttrs();
    const float* alphaPtr = attrs->GetAttrPointer<float>(0);
    if (alphaPtr) tilingData->set_alpha(*alphaPtr);

    // 6. 设置运行时参数
    context->SetBlockDim(useCoreNum);
    size_t* ws = context->GetWorkspaceSizes(1);
    ws[0] = 16 * 1024 * 1024;

    return ge::GRAPH_SUCCESS;
}

ge::graphStatus TilingPrepareForXxx(gert::TilingParseContext* context)
{
    (void)context;
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_OPTILING(OpName)
    .Tiling(TilingForXxx)
    .TilingParse<void>(TilingPrepareForXxx);
}  // namespace optiling
```

### 2.5 op_kernel/<op_name>_tiling_data.h — TilingData（membase 风格）

**职责：** 定义 Host->Kernel 传递的数据结构。membase 使用 `BEGIN_TILING_DATA_DEF` 宏。

```cpp
#ifndef XXX_TILING_DATA_H
#define XXX_TILING_DATA_H

#include "register/tilingdata_base.h"

BEGIN_TILING_DATA_DEF(XxxTilingData)
    TILING_DATA_FIELD_DEF(uint64_t, totalLength);
    TILING_DATA_FIELD_DEF(uint64_t, tileNum);
    TILING_DATA_FIELD_DEF(float, alpha);
END_TILING_DATA_DEF;

#endif
```

> **注意**：`BEGIN_TILING_DATA_DEF` 宏生成的字段是 private 的（带 `_` 后缀），通过 getter/setter 访问。Kernel 侧通过 `GET_TILING_DATA` 宏读取。

### 2.5.1 Kernel 侧 vs Host 侧 TilingData 定义方式（致命陷阱）

**严重级别**：编译错误（100% 复现）

**ops-nn 模式**（membase 算子）：
- `op_kernel/<op>_tiling_data.h` 使用 `BEGIN_TILING_DATA_DEF` 宏（仅 host 侧使用）
- kernel 侧通过 `GET_TILING_DATA` 宏读取（宏内部处理序列化）

```cpp
// 错误：在 kernel 代码中直接访问 BEGIN_TILING_DATA_DEF 生成的字段
// tilingData.totalLength_  // private 字段，编译报错

// 正确：使用 GET_TILING_DATA 宏
GET_TILING_DATA(tilingData, tiling);
uint64_t len = tilingData.totalLength;  // 宏处理后可直接访问
```

### 2.5.2 Kernel 代码禁止包含 Host 头文件（致命陷阱）

**严重级别**：编译错误（237 个 expected identifier 错误）

op_kernel/ 目录下的文件**绝对禁止**包含以下 host 侧头文件：

```cpp
// 错误：op_kernel/<op>.cpp 或 .h 中
#include "graph/types.h"      // host 头文件，定义 DT_ 枚举与 kernel 冲突

// 正确：op_kernel/ 中只包含
#include "kernel_operator.h"
#include "<op>_tiling_data.h"  // 自己的 tiling data
```

### 2.6 op_kernel/<op_name>.h — membase 计算实现

**职责：** 使用 membase API 实现（CopyIn -> Compute -> CopyOut）计算逻辑。

Kernel 类通过 `Init()` -> `Process()` 接口实现，内部使用 `TPipe`、`TQue`、`TBuf` 等 membase 原语管理数据搬运和计算流水。

### 2.7 op_kernel/<op_name>.cpp — 核函数入口

**职责：** 核函数入口点（无 `_apt` 后缀）。

```cpp
#include "kernel_operator.h"
#include "<op_name>.h"

using namespace AscendC;

extern "C" __global__ __aicore__ void op_name(
    GM_ADDR x, GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    GET_TILING_DATA(tilingData, tiling);

    XxxKernel op;
    op.Init(x, y, tilingData);
    op.Process();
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

<!-- @keywords: elementwise, broadcast, 一元, 二元, 属性, InferShape4Elewise, 带属性算子 -->
## 3. 不同算子类型的文件差异

### 3.1 一元 elementwise（如 abs, relu, exp）

| 组件 | 特点 |
|------|------|
| _def.cpp | 1 个 Input + 1 个 Output，AddConfig("ascend910b") |
| _infershape.cpp | 使用 `InferShape4Elewise` |
| _tiling.cpp | 手写或使用简单分片逻辑 |
| _tiling_data.h | BEGIN_TILING_DATA_DEF 宏 |
| .h | membase（CopyIn -> Compute -> CopyOut） |
| .cpp | 核函数入口，GET_TILING_DATA |

### 3.2 二元 broadcast（如 add, sub, mul）

| 组件 | 特点 |
|------|------|
| _def.cpp | 2 个 Input + 1 个 Output |
| _infershape.cpp | 需要 broadcast shape 推导 |
| _tiling.cpp | 需处理 broadcast 逻辑 |
| .h | membase 双输入计算 |

### 3.3 带属性的算子（如 elu, leaky_relu）

| 组件 | 特点 |
|------|------|
| _def.cpp | 增加 Attr 定义 |
| _tiling.cpp | 通过 `GetAttrs()` 读取属性，`set_xxx()` 写入 TilingData |
| _tiling_data.h | TilingData 增加自定义字段 |
| .h | 从 TilingData 读取属性字段 |

<!-- @keywords: 命名规范, coding_conventions.md -->
## 4. 命名规范

命名规范详见 `coding_conventions.md`。

<!-- @keywords: include, op_def_registry.h, op_impl_registry.h, kernel_operator.h, tilingdata_base.h, tiling_api.h -->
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
#include "kernel_operator.h"                // .cpp (核心头文件)
#include "<op_name>.h"                      // .cpp (kernel 类实现)
```

<!-- @keywords: dependency_parser, OPTYPE, add_modules_sources, add_all_modules_sources, 注册, 可发现性, ops-nn, ops-math -->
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

<!-- @keywords: operator_list.yaml, CI, build.sh, 注册, does not configed op, scripts/ci -->
## 7. CI 构建系统算子注册（operator_list.yaml）

**重要**：新算子代码写入目标仓库后，还需注册到 CI 构建配置文件中。

### 7.1 注册必要性

未注册时 `build.sh` 报错：`ERROR: does not configed op: <op_name>`

### 7.2 注册文件路径

```
<repo>/scripts/ci/ascend910b/ops_<repo-suffix>_operator_list.yaml
```

常见路径：

| 仓库 | 路径 |
|------|------|
| ops-nn | `scripts/ci/ascend910b/ops_nn_operator_list.yaml` |
| ops-math | `scripts/ci/ascend910b/ops_math_operator_list.yaml` |
| ops-transformer | `scripts/ci/ascend910b/ops_transformer_operator_list.yaml` |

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
