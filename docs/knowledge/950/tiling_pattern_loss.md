<!-- @file: tiling_pattern_loss.md
     @topic: tiling, loss, smooth_l1, cross_entropy
     @agents: master_agent
     @platform: ascend950 -->
# Tiling Pattern: Loss (ascend950)

<!-- @keywords: loss, smooth_l1, cross_entropy, mse_loss, kl_div, reduction, elementwise, reduce -->
## 1. 适用范围

### 算子特征识别
- 计算损失函数：先做逐元素运算，再根据 `reduction` 属性决定是否聚合
- 数学形式: `loss = reduce(elementwise_loss(predict, label), reduction)`
- **混合模式**：elementwise + reduction 的组合，不是纯 elementwise 也不是纯 reduction

### 适用算子
smooth_l1_loss, l1_loss, mse_loss, cross_entropy_loss, kl_div, binary_cross_entropy, soft_margin_loss

### 复杂度
- `reduction="none"` -> Level 1（纯 elementwise，简单）
- `reduction="sum"/"mean"` -> Level 3-4（需要 reduce，复杂）

---

<!-- @keywords: reduction, none, sum, mean, ElewiseBaseTiling, Tiling4ReduceOp, 双框架组合 -->
## 2. 框架 vs 手写决策

**关键决策**：Loss 算子的 tiling 策略由 `reduction` 属性决定。

| reduction | Tiling 策略 | 说明 |
|-----------|------------|------|
| `none` | `ElewiseBaseTiling` | 纯逐元素，输出 shape = 输入 shape |
| `sum` | `ElewiseBaseTiling` + `Tiling4ReduceOp` | 先 elementwise 计算，再 reduce sum |
| `mean` | `ElewiseBaseTiling` + `Tiling4ReduceOp` | 先 elementwise 计算，再 reduce mean |

**这就是 loss 算子成功率低的核心原因**：agent 不知道如何组合两种 tiling 框架。

---

<!-- @keywords: 双DAG, ElewiseOpDag, ReduceSumOp, ReduceMeanOp, GET_TPL_TILING_KEY, EleBaseTilingData, ReduceOpTilingData -->
## 3. Tiling 算法

### 3.1 双 DAG 架构

Loss 算子需要定义两类 DAG：

1. **Elementwise DAG**（用于 `reduction="none"` 路径和 reduce 路径的逐元素部分）
2. **Reduce DAG**（用于 `reduction="sum"/"mean"` 路径的聚合部分）

```cpp
// elementwise DAG（none 路径）
template <typename T>
struct SmoothL1LossV2OpDag {
    using OpCopyIn0 = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using OpCopyIn1 = Bind<Vec::CopyIn<T>, Placeholder::In1<T>>;
    // ... elementwise 计算节点 ...
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, LastCompute>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};

// reduce sum DAG（sum 路径：elementwise + ReduceSumOp）
template <typename T, typename PromoteT>
struct SmoothL1LossV2SumDag {
    using OpCopyIn0 = Bind<Vec::CopyIn<T>, Placeholder::In0<T>>;
    using OpCopyIn1 = Bind<Vec::CopyIn<T>, Placeholder::In1<T>>;
    // ... elementwise 计算节点 ...
    using ReduceOp = Bind<Vec::ReduceSumOp<PromoteT>, LastCompute>;
    using Cast1 = Bind<Vec::Cast<T, PromoteT, 1>, ReduceOp>;
    using OpCopyOut = Bind<Vec::CopyOut<T>, Placeholder::Out0<T>, Cast1>;
    using Outputs = Elems<OpCopyOut>;
    using OpDag = DAGSch<Outputs>;
};
```

### 3.2 Tiling 流程

```
读取 reduction 属性（"none" / "sum" / "mean"）
  |-- "none"
  |   +-- ElewiseBaseTiling -> DoTiling<ElewiseOpDag>()
  |       -> SetTilingKey(reduction=0, dtype=10/20/30)
  |       -> SetBlockDim(baseTiling.blockNum)
  |
  |-- "sum"
  |   +-- ReduceOpTmpl::GetInputParam() -> Tiling4ReduceOp<SumDag>()
  |       -> GET_TPL_TILING_KEY(patternID, loopAR, loopInnerAR, reduction=1, dtype)
  |       -> blockDim 由框架设置
  |
  +-- "mean"
      +-- ReduceOpTmpl::GetInputParam() -> Tiling4ReduceOp<MeanDag>()
          -> GET_TPL_TILING_KEY(patternID, loopAR, loopInnerAR, reduction=2, dtype)
          -> blockDim 由框架设置
```

### 3.3 TilingData 结构

Loss 算子的 TilingData 包含两部分：elementwise tiling 数据 + reduce tiling 数据 + 算子特有参数。

ascend950 regbase 使用 plain C struct（host 侧通过 include kernel struct）：

```cpp
// op_kernel/_struct.h
struct SmoothL1LossV2TilingData {
    EleBaseTilingData baseTiling;          // none 路径
    ReduceOpTilingData reduceTiling;       // sum/mean 路径
    float Sigma;
    float MultiplyValue;
    float AddsValue;
};
```

### 3.4 TilingKey 编码

Loss 算子使用 **5 参数** `GET_TPL_TILING_KEY` 编码（比纯 reduce 的 3 参数多了 reduction 和 dtype）：

```cpp
const uint64_t tilingKey = GET_TPL_TILING_KEY(
    key.ReduceTiling.patternID,
    key.ReduceTiling.loopARCount,
    key.ReduceTiling.loopInnerARCount,
    key.Reduction,      // 0=none, 1=sum, 2=mean
    key.Dtype            // 10=fp16, 20=fp32, 30=bf16
);

struct SmoothL1LossV2TilingKey {
    ReduceTilingKey ReduceTiling;
    uint32_t Reduction;
    uint32_t Dtype;
};
```

---

<!-- @keywords: TilingEle, TilingReduce, ReduceOpInputParam, ReduceOpTmpl, Tiling4ReduceOp, DTYPE_2_INT_KEY, arch35 -->
## 4. Host Tiling 实现模板

### 4.1 arch35 (ascend950) — 核心模式

```cpp
#include "register/op_impl_registry.h"
#include <graph/utils/type_utils.h>
#include "tiling/tiling_api.h"
#include "platform/platform_ascendc.h"
#include "<category>/<op_name>/op_kernel/arch35/<op_name>_dag.h"
#include "<category>/<op_name>/op_kernel/arch35/<op_name>_tiling_key.h"
#include "<op_name>_tiling_arch35.h"

namespace optiling {

// dtype 到 key offset 映射
static const map<ge::DataType, uint32_t> DTYPE_2_INT_KEY{
    {ge::DT_FLOAT16, 10}, {ge::DT_FLOAT, 20}, {ge::DT_BF16, 30}
};

class MyLossTiling {
public:
    ge::graphStatus RunTiling(gert::TilingContext* context)
    {
        // 1. 读取 reduction 属性
        auto attrs = context->GetAttrs();
        const string reductionStr = string(attrs->GetAttrPointer<char>(REDUCTION_ATTR_IDX));

        // 2. 根据 reduction 选择路径
        if (reductionStr == "none") {
            return TilingEle(context);
        } else if (reductionStr == "sum" || reductionStr == "mean") {
            return TilingReduce(context);
        }
        return ge::GRAPH_FAILED;
    }

private:
    ge::graphStatus TilingEle(gert::TilingContext* context)
    {
        ElewiseBaseTiling eleBaseTiling(context);
        key.Dtype = DTYPE_2_INT_KEY.at(outputDtype);
        key.Reduction = 0;

        if (outputDtype == ge::DT_FLOAT) {
            eleBaseTiling.DoTiling<MyLoss::ElewiseOpDag<float>::OpDag>(tiling->baseTiling);
        } else {
            eleBaseTiling.DoTiling<MyLoss::ElewiseOpDag<half>::OpDag>(tiling->baseTiling);
        }

        size_t* ws = context->GetWorkspaceSizes(1);
        ws[0] = 16 * 1024 * 1024;
        context->SetBlockDim(tiling->baseTiling.blockNum);
        return SetTilingData(context);
    }

    ge::graphStatus TilingReduce(gert::TilingContext* context)
    {
        Ops::Base::ReduceOpInputParam opInput;
        Ops::Base::ReduceOpTmpl::GetInputParam(context, opInput, 0);

        // 全 reduce：所有轴
        opInput.axes.resize(opInput.shape.size());
        for (size_t i = 0; i < opInput.shape.size(); i++) {
            opInput.axes[i] = i;
        }

        auto compileInfo = reinterpret_cast<const MyLossCompileInfo*>(context->GetCompileInfo());

        if (outputDtype == ge::DT_FLOAT) {
            if (reduction == 1) {
                Tiling4ReduceOp<MyLoss::SumDag<float, float>::OpDag>(
                    context, opInput, key.ReduceTiling, &compileInfo->opInfo, &(tiling->reduceTiling));
            } else {
                Tiling4ReduceOp<MyLoss::MeanDag<float, float>::OpDag>(
                    context, opInput, key.ReduceTiling, &compileInfo->opInfo, &(tiling->reduceTiling));
            }
        } else {
            if (reduction == 1) {
                Tiling4ReduceOp<MyLoss::SumDag<half, float>::OpDag>(
                    context, opInput, key.ReduceTiling, &compileInfo->opInfo, &(tiling->reduceTiling));
            } else {
                Tiling4ReduceOp<MyLoss::MeanDag<half, float>::OpDag>(
                    context, opInput, key.ReduceTiling, &compileInfo->opInfo, &(tiling->reduceTiling));
            }
        }
        return SetTilingData(context);
    }

    ge::graphStatus SetTilingData(gert::TilingContext* context)
    {
        const uint64_t tilingKey = GET_TPL_TILING_KEY(
            key.ReduceTiling.patternID, key.ReduceTiling.loopARCount,
            key.ReduceTiling.loopInnerARCount, key.Reduction, key.Dtype);
        context->SetTilingKey(tilingKey);
        return ge::GRAPH_SUCCESS;
    }

    MyLossTilingKey key;
    MyLossTilingData* tiling;
    ge::DataType outputDtype;
    uint32_t reduction;
};

} // namespace optiling
```

---

<!-- @keywords: smooth_l1_loss_v2, mse_loss_v2, l2_loss, ops-nn, 参考算子 -->
## 5. 标杆参考算子

### 主参考：smooth_l1_loss_v2
- **路径**: `{workspace_root}/ops-nn/loss/smooth_l1_loss_v2/`
- **阅读要点**:
  - `op_host/arch35/smooth_l1_loss_v2_tiling_arch35.cpp` — TilingEle + TilingReduce 双路径
  - `op_host/arch35/smooth_l1_loss_v2_tiling_arch35.h` — TilingData 和 TilingKey 结构
  - `op_kernel/arch35/smooth_l1_loss_v2_dag.h` — 三套 DAG（none/sum/mean）
  - `op_kernel/arch35/smooth_l1_loss_v2_tiling_key.h` — 5 参数 TilingKey 声明

### 辅参考：mse_loss_v2
- **路径**: `{workspace_root}/ops-nn/loss/mse_loss_v2/`
- **差异点**: elementwise 部分是 `(x-y)^2` 而非 smooth_l1 公式，其余 tiling 结构相同

### 辅参考：l2_loss
- **路径**: `{workspace_root}/ops-nn/loss/l2_loss/`（或 `ops-math/math/l2_loss/`）
- **差异点**: 固定 reduction=sum，无 none 路径，更简单

---

<!-- @keywords: reduction=none禁止Reduce, 全轴reduce, TilingKey编码, workspace, mean除法, CompileInfo -->
## 6. 模式专属陷阱

### 6.1 reduction="none" 时不能用 Reduce 框架（致命）
```cpp
if (reductionStr == "none") {
    ElewiseBaseTiling tiling(context);
    tiling.DoTiling<ElewiseOpDag>(data.baseTiling);  // correct
    // Tiling4ReduceOp<...>(context, opInput, key);  // FATAL
}
```

### 6.2 Reduce 路径的 axes 是全轴
Loss 的 reduce 是全 reduce（所有轴），不是部分轴。

### 6.3 TilingKey 必须同时编码 reduction 和 dtype
仅编码 dtype 不够——kernel 需要知道是 none/sum/mean 以选择正确的计算路径。

### 6.4 none 路径需要 workspace，reduce 路径不需要
```cpp
if (reduction == "none") {
    size_t* ws = context->GetWorkspaceSizes(1);
    ws[0] = 16 * 1024 * 1024;
    context->SetBlockDim(tiling->baseTiling.blockNum);
}
// reduce 路径的 blockDim 由框架设置
```

### 6.5 mean 需要除以总元素数
`reduction="mean"` 使用 `ReduceMeanOp`（不是 `ReduceSumOp` + 手动除法）。

### 6.6 CompileInfo 结构必须匹配
Reduce 路径需要 `CompileInfo` 包含 `ReduceOpCompileInfo`：
```cpp
IMPL_OP_OPTILING(MyLoss)
    .Tiling(TilingFunc)
    .TilingParse<MyLossCompileInfo>(PrepareFunc);
```
