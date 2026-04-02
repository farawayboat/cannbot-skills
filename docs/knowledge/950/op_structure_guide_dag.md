<!-- @file: op_structure_guide_dag.md
     @topic: structure, directory, file_layout, template, dag
     @agents: master_agent, implementer
     @platform: ascend950 -->
# 算子工程结构指南 (ascend950 DAG 模式)

本文档说明 ascend950 平台上 Ascend C 算子在 **DAG 编程模式** 下的工程结构、各文件职责和实现模板。
ascend950 DAG 模式使用 **arch35 架构**，核心文件为 `_apt.cpp` + `_dag.h`，tiling 位于 `arch35/` 子目录。

> **注意**：共享的通用知识（_def.cpp, _infershape.cpp, CMakeLists, examples, CI 注册等）参见 `op_structure_guide_regbase.md`。

<!-- @keywords: 目录布局, _apt.cpp, _dag.h, _struct.h, arch35, op_host, op_kernel, CMakeLists, DAG -->
## 1. 目录结构

### 1.1 ops-math DAG 目录布局（ascend950 典型）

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
│   └── arch35/                 # 架构相关 DAG kernel
│       └── <op_name>_dag.h     # DAG 计算实现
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

| 文件 | DAG (ascend950) |
|------|-------------------|
| 核函数入口 | `<op>_apt.cpp` |
| Kernel 实现 | `arch35/<op>_dag.h` |
| TilingData | `<op>_struct.h`（裸 struct） |
| Tiling 实现 | `op_host/arch35/<op>_tiling_arch35.cpp` |
| opFile.value | `"{op}_apt"` |
| AddConfig SoC | `"ascend950"` |

<!-- @keywords: ElewiseBaseTiling, EleBaseTilingData, ElementwiseSch, elewise_sch.h, DoTiling, CompileInfo, TilingPrepare, KERNEL_TASK_TYPE_DEFAULT, TILING_KEY_IS, graph/types.h禁止 -->
## 2. DAG 模式文件详解

### 2.1 op_host/arch35/<op_name>_tiling_arch35.h — Tiling 类声明

**职责：** 声明 Tiling 类和编译期信息结构。

```cpp
#ifndef OPS_XXX_TILING_ARCH35_H
#define OPS_XXX_TILING_ARCH35_H

#include "register/tilingdata_base.h"
#include "atvoss/elewise/elewise_tiling.h"   // elementwise DAG 基类
#include "../../op_kernel/<op_name>_struct.h"

using namespace XxxNs;

namespace optiling {
using namespace Ops::Base;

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

### 2.2 op_host/arch35/<op_name>_tiling_arch35.cpp — Tiling 策略实现

**职责：** 计算数据分片方式，决定多核并行度和内存使用。DAG 模式使用 `ElewiseBaseTiling::DoTiling` 自动计算分片。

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
    ElewiseBaseTiling elewiseBaseTiling(tilingContext);
    CalcOutputDtype();
    tiling = tilingContext->GetTilingData<XxxTilingData>();
    ge::graphStatus res = elewiseBaseTiling.DoTiling(tiling->baseTiling);

    auto attrs = tilingContext->GetAttrs();
    const float* alphaPtr = attrs->GetAttrPointer<float>(0);
    if (alphaPtr) tiling->alpha = *alphaPtr;

    SetTilingData();
    return res;
}

ge::graphStatus XxxTiling::SetTilingData()
{
    size_t* ws = tilingContext->GetWorkspaceSizes(1);
    ws[0] = XXX_WORKSPACE_RESERVE;
    tilingContext->SetTilingKey(XXX_TILING_KEY);
    tilingContext->SetBlockDim(tiling->baseTiling.blockNum);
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

### 2.3 op_kernel/<op_name>_struct.h — TilingData 结构 + TilingKey

**职责：** 定义 Host->Kernel 传递的数据结构。DAG 模式使用 plain C struct + `EleBaseTilingData`。

**elementwise 算子：**

```cpp
#ifndef XXX_STRUCT_H
#define XXX_STRUCT_H

#include "atvoss/elewise/elewise_base_struct.h"

using namespace Ops::Base;

namespace XxxNs {
struct XxxTilingData {
    EleBaseTilingData baseTiling;
    float alpha;                   // 自定义属性（可选）
};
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

### 2.3.1 Kernel 侧 vs Host 侧 TilingData 定义方式（致命陷阱）

**严重级别**：编译错误（100% 复现）

**DAG 模式**：
- `op_kernel/<op>_struct.h` 定义 plain struct
- 两侧共享同一个 struct 定义（host include kernel 的 struct 头文件）

```cpp
// 正确：op_kernel/ 下使用 plain C struct
namespace MyOpNs {
struct MyOpTilingData {
    EleBaseTilingData baseTiling;
    uint64_t bigCoreDataNum;       // 直接 public 成员
    uint64_t smallCoreDataNum;
};
}
```

**禁止**：在 op_kernel/ 的 _dag.h 或 _apt.cpp 中直接访问 `BEGIN_TILING_DATA_DEF` 生成的字段名（它们是 private 的）。

### 2.3.2 Kernel 代码禁止包含 Host 头文件（致命陷阱）

**严重级别**：编译错误（237 个 expected identifier 错误）

op_kernel/ 目录下的文件**绝对禁止**包含以下 host 侧头文件：

```cpp
// 错误：op_kernel/<op>.cpp 或 _dag.h 中
#include "graph/types.h"      // host 头文件，定义 DT_ 枚举与 kernel 冲突

// 正确：op_kernel/ 中只包含
#include "kernel_operator.h"
#include "<op>_struct.h"       // 自己的 struct
```

### 2.4 op_kernel/arch35/<op_name>_dag.h — DAG 计算实现

**职责：** 使用 DAG 调度模式 + `ElementwiseSch` 模板实现计算逻辑。

参见 `implementer.md` 中的 ascend950 实现模板（DAG）节。

### 2.5 op_kernel/<op_name>_apt.cpp — 核函数入口

**职责：** 核函数入口点，解析 tiling，根据 TilingKey 分发到不同的 kernel 实现。DAG 模式包含 `atvoss/elewise/elewise_sch.h`，使用 `ElementwiseSch` 模板。

```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "atvoss/elewise/elewise_sch.h"
#include "arch35/<op_name>_dag.h"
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
        XxxDag<DTYPE_X> op;
        op.Init(x, y, &tilingData);
        op.Process();
    }
}
```

<!-- @keywords: elementwise, broadcast, 带属性算子, BroadcastBaseTiling, ASCENDC_TPL_ARGS_DECL, schMode -->
## 3. 不同算子类型的文件差异

### 3.1 一元 elementwise（如 abs, relu, exp）

| 组件 | 特点 |
|------|------|
| _def.cpp | 1 个 Input + 1 个 Output |
| _infershape.cpp | 使用 `InferShape4Elewise` |
| _tiling_arch35.cpp | 使用 `ElewiseBaseTiling::DoTiling` 自动分片 |
| _struct.h | 包含 `EleBaseTilingData baseTiling`（plain struct） |
| _dag.h | DAG 模式 + `ElementwiseSch` 模板（Load -> Compute -> Store） |
| _apt.cpp | 包含 `elewise_sch.h`，TILING_KEY_IS 分发到 DAG kernel |

### 3.2 二元 broadcast（如 add, sub, mul）

| 组件 | 特点 |
|------|------|
| _def.cpp | 2 个 Input + 1 个 Output，dtype 组合更多 |
| _infershape.cpp | 需要 broadcast shape 推导 |
| _tiling_arch35.cpp | 使用 `BroadcastBaseTiling`，需处理 mixed dtype |
| _struct.h | 使用 `ASCENDC_TPL_ARGS_DECL` 声明 schMode |
| _dag.h | DAG 模式双输入计算（Load x2 -> Compute -> Store） |
| _apt.cpp | 包含 `elewise_sch.h`，TILING_KEY_IS 分发到 DAG kernel |

### 3.3 带属性的算子（如 elu, leaky_relu）

| 组件 | 特点 |
|------|------|
| _def.cpp | 增加 `this->Attr("alpha").AttrType(OPTIONAL).Float(1.0)` |
| _tiling_arch35.cpp | 通过 `GetAttrs()->GetAttrPointer<float>(pos)` 读取属性，写入 TilingData |
| _struct.h | TilingData 增加自定义字段（如 `float alpha`） |
| _dag.h | 从 TilingData 读取属性字段在 DAG 计算中使用 |
| _apt.cpp | 通过 TilingData 传入属性值 |

<!-- @keywords: coding_conventions, 命名规范 -->
## 4. 命名规范

命名规范详见 `coding_conventions.md`。

<!-- @keywords: include, kernel_operator.h, register/op_def_registry.h, tiling_api.h, platform_ascendc.h, elewise_tiling.h, elewise_sch.h -->
## 5. Include 路径惯例

```cpp
// Host 侧 includes
#include "register/op_def_registry.h"       // _def.cpp
#include "register/op_impl_registry.h"      // _infershape.cpp, _tiling.cpp
#include "register/tilingdata_base.h"       // _tiling.cpp
#include "tiling/tiling_api.h"              // _tiling.cpp
#include "tiling/platform/platform_ascendc.h"  // _tiling.cpp (获取平台信息)
#include "infershape_elewise_util.h"        // _infershape.cpp (elementwise)
#include "atvoss/elewise/elewise_tiling.h"  // _tiling.h (DAG elementwise tiling)

// Kernel 侧 includes
#include "kernel_operator.h"                // _apt.cpp (核心头文件)
#include "kernel_tiling/kernel_tiling.h"    // _apt.cpp
#include "atvoss/elewise/elewise_sch.h"     // _apt.cpp (DAG elementwise scheduler)

// 交叉引用
#include "../../op_kernel/arch35/<op_name>_dag.h"      // kernel 头文件引用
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
