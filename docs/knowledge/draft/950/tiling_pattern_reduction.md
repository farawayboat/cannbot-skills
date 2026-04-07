<!-- @file: tiling_pattern_reduction.md
     @topic: tiling, reduction, reduce_sum, reduce_max
     @agents: master_agent
     @platform: ascend950 -->
# Tiling Pattern: Reduction (ascend950)

<!-- @keywords: reduction, reduce_sum, reduce_max, reduce_min, reduce_mean, reduce_prod, 聚合, axes -->
## 1. 适用范围

### 算子特征识别
- 输入张量沿一个或多个轴聚合为标量或降维输出
- 数学形式: `y = reduce_op(x, axes)`，其中 reduce_op ∈ {sum, max, min, mean, prod}
- spec.json 中 `shape_constraint: "reduction"`

### 适用算子
reduce_sum, reduce_max, reduce_min, reduce_mean, reduce_prod, dot, l2_loss, square_sum_v2

### 复杂度
Level 4（复杂模式）：全局聚合，可能需要多遍遍历

---

<!-- @keywords: atvoss/reduce, Tiling4ReduceOp, ReduceSumOp, ReduceMaxOp, ReduceMinOp, argmax, 手写 -->
## 2. 框架 vs 手写决策

| 场景 | 方案 | 说明 |
|------|------|------|
| 标准 reduce 算子（单操作聚合） | `atvoss/reduce` 框架 | 使用 `Tiling4ReduceOp<OpDag>()` |
| 融合 reduce（如 loss+reduce） | 混合模式 | 框架 reduce + ElewiseBaseTiling，见 `tiling_pattern_loss.md` |
| 非标准 reduce（如 argmax） | 手写 tiling | 框架不支持 argmax 类索引归约 |

**决策规则**：如果算子的核心操作可以表达为 `Vec::ReduceSumOp` / `Vec::ReduceMaxOp` / `Vec::ReduceMinOp`，则使用框架。否则手写。

---

<!-- @keywords: PatternID, loopARCount, loopInnerARCount, GET_TPL_TILING_KEY, reduce_base_struct.h, ASCENDC_TPL_ARGS_DECL -->
## 3. Tiling 算法

### 3.1 框架自动分区

`atvoss/reduce` 框架根据输入 shape 和 reduce axes 自动选择最佳分区策略（pattern）。Host 端无需手写分区逻辑。

框架内部策略选择：
- **PatternID**：框架根据 axes 位置和 shape 大小自动选择
- **loopARCount**：外层循环次数
- **loopInnerARCount**：内层循环次数

### 3.2 UB 内存预算

由框架自动管理。Host 端只需提供 dtype-specific 的 `OpDag` 模板参数，框架根据 UB 大小计算分片。

### 3.3 TilingData 结构

框架自动填充，不需要手动定义 TilingData 字段。`_struct.h` 需要包含框架的 base struct：

```cpp
// op_kernel/_struct.h
#include "atvoss/reduce/reduce_base_struct.h"

// 声明 tiling key 模板参数
ASCENDC_TPL_ARGS_DECL(MyReduceOp, REDUCE_TPL_KEY_DECL());
```

### 3.4 TilingKey 编码

使用 3 参数编码宏：
```cpp
// Host 端（_tiling_arch35.cpp）
ReduceTilingKey key;
Tiling4ReduceOp<MyDag<float, float>::OpDag>(context, opInput, key);
uint64_t tilingKey = GET_TPL_TILING_KEY(key.patternID, key.loopARCount, key.loopInnerARCount);
context->SetTilingKey(tilingKey);
```

**注意**：由于框架生成的 tilingKey 值不可预知（取决于运行时 shape），`_binary.json` 的 `tilingKeyList` 需要特殊处理——通常由构建系统自动生成，或使用通配方式。

---

<!-- @keywords: ReduceOpInputParam, ReduceOpTmpl, GetInputParam, ReduceTilingKey, ReduceOpCompileInfo, DAGSch, arch35 -->
## 4. Host Tiling 实现模板

### 4.1 arch35 (ascend950) — `_tiling_arch35.cpp`

```cpp
#include <vector>
#include "register/op_impl_registry.h"
#include "atvoss/reduce/reduce_tiling.h"
#include "atvoss/reduce/reduce_tiling_data.h"
#include "<category>/<op_name>/op_kernel/arch35/<op_name>_dag.h"
#include "<category>/<op_name>/op_kernel/arch35/<op_name>_tiling_key.h"

using namespace Ops::Base;

namespace optiling {

// 按 dtype 大小分发到不同的 OpDag 实例
static ge::graphStatus DoTiling(gert::TilingContext* context, ReduceOpInputParam& opInput, ReduceTilingKey& key)
{
    ge::graphStatus status = ge::GRAPH_FAILED;
    if (ge::GetSizeByDataType(opInput.inputDtype) == 4) {
        // float32
        status = Tiling4ReduceOp<MyReduceOp::MyDag<float, float>::OpDag>(context, opInput, key);
    } else if (ge::GetSizeByDataType(opInput.inputDtype) == 2) {
        // float16 / bf16 -> 提升到 float 计算
        status = Tiling4ReduceOp<MyReduceOp::MyDag<half, float>::OpDag>(context, opInput, key);
    }
    return status;
}

static ge::graphStatus TilingForMyReduceOp(gert::TilingContext* context)
{
    auto compileInfo = reinterpret_cast<const ReduceOpCompileInfo*>(context->GetCompileInfo());
    OP_CHECK_NULL_WITH_CONTEXT(context, compileInfo);

    // 获取输入参数（shape, dtype, axes）
    ReduceOpInputParam opInput;
    OP_CHECK_IF(
        (ReduceOpTmpl::GetInputParam(context, opInput, 0, -1, 0) == ge::GRAPH_FAILED),
        OP_LOGE(context->GetNodeName(), "get input param failed"), return ge::GRAPH_FAILED);

    // 如果 axes 为空（全 reduce），填充所有维度
    if (opInput.axes.empty()) {
        auto attrs = context->GetAttrs();
        OP_CHECK_NULL_WITH_CONTEXT(context, attrs);
        const int64_t* axesData = attrs->GetAttrPointer<int64_t>(0);
        size_t axesNum = attrs->GetAttrSize(0);
        if (axesNum == 0 || axesData == nullptr) {
            opInput.axes.resize(opInput.shape.size());
            for (size_t i = 0; i < opInput.shape.size(); i++) {
                opInput.axes[i] = static_cast<int64_t>(i);
            }
        } else {
            for (size_t i = 0; i < axesNum; i++) {
                opInput.axes.push_back(axesData[i]);
            }
        }
    }

    // 执行框架 tiling
    ReduceTilingKey key;
    OP_CHECK_IF(
        (DoTiling(context, opInput, key) == ge::GRAPH_FAILED),
        OP_LOGE(context->GetNodeName(), "DoTiling Failed"), return ge::GRAPH_FAILED);

    // 编码并设置 TilingKey
    const uint64_t tilingKey = GET_TPL_TILING_KEY(key.patternID, key.loopARCount, key.loopInnerARCount);
    context->SetTilingKey(tilingKey);
    return ge::GRAPH_SUCCESS;
}

// TilingPrepare 为空（框架内部处理）
static ge::graphStatus TilingPrepareForMyReduceOp(gert::TilingParseContext* context)
{
    (void)context;
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_OPTILING(MyReduceOp).Tiling(TilingForMyReduceOp).TilingParse<ReduceOpCompileInfo>(TilingPrepareForMyReduceOp);
} // namespace optiling
```

### 4.2 DAG 定义模板 — `op_kernel/arch35/<op_name>_dag.h`

```cpp
#include "atvoss/util/elems.h"
#include "atvoss/util/dag.h"
#include "atvoss/util/vec.h"
#include "atvoss/util/placeholder.h"
#include "atvoss/reduce/reduce_operator.h"

namespace MyReduceOp {
using namespace AscendC;
using namespace Ops::Base;

template <typename T, typename PromoteT>
struct MyDag {
    using OpCopyIn0 = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using Cast0 = Bind<Vec::Cast<PromoteT, T, 0>, OpCopyIn0>;
    using ReduceOp0 = Bind<Vec::ReduceSumOp<PromoteT>, Cast0>;  // 或 ReduceMaxOp / ReduceMinOp
    using Cast1 = Bind<Vec::Cast<T, PromoteT, 1>, ReduceOp0>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Cast1>;
    using Outputs = Elems<OpCopyOut>;
    using MemCfg = MemOptCfg<MemLevel::LEVEL_2>;
    using OpDag = DAGSch<Outputs, void, MemCfg>;
};
}
```

### 4.3 TilingKey 声明 — `op_kernel/arch35/<op_name>_tiling_key.h`

```cpp
#include "atvoss/reduce/reduce_tiling_key_decl.h"
#include "atvoss/reduce/reduce_tiling_key_sel.h"

ASCENDC_TPL_ARGS_DECL(MyReduceOp, REDUCE_TPL_KEY_DECL());
```

---

<!-- @keywords: reduce_sum_v2, reduce_max_v2, ops-math, 参考算子 -->
## 5. 标杆参考算子

### 主参考：reduce_sum_v2
- **路径**: `{workspace_root}/ops-math/math/reduce_sum_v2/`
- **阅读要点**:
  - `op_host/arch35/reduce_sum_v2_tiling_arch35.cpp` — 框架 tiling 调用模式
  - `op_kernel/arch35/reduce_sum_v2_dag.h` — DAG 结构定义
  - `op_kernel/arch35/reduce_sum_v2_tiling_key.h` — TilingKey 声明

### 辅参考：reduce_max_v2
- **路径**: `{workspace_root}/ops-math/math/reduce_max_v2/`（如存在）
- **差异点**: `ReduceMaxOp` 替代 `ReduceSumOp`，其余结构相同

---

<!-- @keywords: dtype分发, bf16, fp16, axes处理, 负数axis, TilingKey不可硬编码, ReduceOpCompileInfo, blockDim禁止手动设置 -->
## 6. 模式专属陷阱

### 6.1 dtype 分发必须覆盖所有支持类型
框架按 dtype 字节大小分发，但 BF16 和 FP16 都是 2 字节。如果需要区分 BF16 的计算路径，需在 DoTiling 中额外检查 `opInput.inputDtype`。

### 6.2 axes 处理
- `axes` 可能从 attr 读取，也可能从第二个输入 tensor 读取（取决于算子定义）
- 空 axes 表示全 reduce（所有维度）
- 负数 axis 需要转换为正数：`axis < 0 ? axis + dimNum : axis`

### 6.3 TilingKey 值不可硬编码
框架生成的 `GET_TPL_TILING_KEY` 值取决于运行时 shape，不能在 `_binary.json` 中硬编码。使用框架自动注册机制或在 `_tiling_key.h` 中通过 `REDUCE_TPL_KEY_DECL()` 宏声明。

### 6.4 ReduceOpCompileInfo 必须作为 TilingParse 模板参数
```cpp
// 正确
IMPL_OP_OPTILING(MyOp).Tiling(TilingFunc).TilingParse<ReduceOpCompileInfo>(PrepareFunc);
// 错误：忘记 TilingParse 或用错类型
IMPL_OP_OPTILING(MyOp).Tiling(TilingFunc);  // 缺少 TilingParse
```

### 6.5 不要在 Reduction 中手动计算 blockDim
框架 `Tiling4ReduceOp` 内部会设置 blockDim。手动调用 `context->SetBlockDim()` 会覆盖框架设置，导致多核分配错误。
