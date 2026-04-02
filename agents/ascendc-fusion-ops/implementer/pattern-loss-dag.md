# Implementer Module: Loss Functions 模式模板（DAG 模式）

> 条件加载模块。加载条件：`category` 为 loss 类 **且** `kernel_mode == "dag"`
> 前提：已读取 agents/ascendc-fusion-ops/implementer/main.md 核心部分。
> **本文件仅适用于 `kernel_mode == "dag"` 模式**。regbase 模式的 loss 算子直接使用 950_regbase.md 中的 Kernel 实现模式模板。

## Loss Functions 模式模板

Loss 算子与 Normalization 的核心区别：输出形状由 reduction 属性决定（none→[N], mean/sum→[1]），
通常有 forward/backward 成对算子，可能包含整数标签（target）、可选权重（weight）等。

### Loss 算子分类

| 类型 | 典型算子 | 特征 |
|------|---------|------|
| **距离损失** | L1Loss, SmoothL1Loss, MSELoss | 浮点 predict+label, reduction 属性 |
| **分类损失** | CrossEntropyLoss, NLLLoss | 整数 target 标签, weight[C], ignore_index |
| **梯度算子** | L1LossGrad, SmoothL1LossGradV2 | 额外 grads/dout 输入, reduction 系数 |

### Loss _def.cpp 模板

**距离损失 (forward)：**
```cpp
namespace ops {
class {ClassName} : public OpDef {
public:
  explicit {ClassName}(const char* name) : OpDef(name)
  {
    this->Input("predict")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})
        .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .AutoContiguous();
    this->Input("label")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})
        .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .AutoContiguous();
    this->Output("y")
        .ParamType(REQUIRED)
        .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})
        .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});

    // 核心属性：reduction 决定输出形状
    this->Attr("reduction").AttrType(OPTIONAL).String("mean");
    // 可选算子特有属性（如 sigma, beta 等）
    // this->Attr("sigma").AttrType(OPTIONAL).Float(1.0);

    this->SetInferShape(ge::InferShape4Elewise);   // reduction=none 时
    // reduction=mean/sum 时需自定义 InferShape

    OpAICoreConfig regbaseCfg;
    regbaseCfg.Input("predict")...;  // 同上
    regbaseCfg.Input("label")...;
    regbaseCfg.Output("y")...;
    regbaseCfg.ExtendCfgInfo("opFile.value", "{op_name}_apt");
    this->AICore().AddConfig("ascend950", regbaseCfg);
  }
};
OP_ADD({ClassName});
} // namespace ops
```

**分类损失 (CrossEntropy 风格)：**
```cpp
// 输入 dtype 分组：数据 vs 标签 vs 权重
this->Input("x")        // 2D [N, C]: 浮点 logits
    .ParamType(REQUIRED)
    .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})...;
this->Input("target")   // 1D [N]: 整数类标签
    .ParamType(REQUIRED)
    .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})...;
this->Input("weight")   // 1D [C]: 可选类权重，通常为 float
    .ParamType(OPTIONAL)
    .DataType({ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT})...;

// 多输出
this->Output("loss")...;     // reduction=none→[N], mean/sum→[1]
this->Output("log_prob")...; // [N, C] 供 backward 使用

// 属性
this->Attr("reduction").AttrType(OPTIONAL).String("mean");
this->Attr("ignore_index").AttrType(OPTIONAL).Int(-100);
this->Attr("label_smoothing").AttrType(OPTIONAL).Float(0.0);
```

### Loss Tiling 策略

**Reduction 处理的两种模式：**

| 模式 | 适用场景 | 实现方式 |
|------|---------|---------|
| **DAG 分离** | Forward 损失 | 每种 reduction 对应独立 DAG（NoDag/SumDag/MeanDag） |
| **标量系数** | Backward 梯度 | 统一 DAG + 预计算 reduction 系数 |

**Forward Loss TilingKey 模板（多 reduction DAG）：**
```cpp
// tiling_key.h
ASCENDC_TPL_ARGS_DECL({OPNAME},
    REDUCE_TPL_KEY_DECL(),                    // reduce 调度模式
    ASCENDC_TPL_UINT_DECL(Reduction, 2,       // 0=none, 1=sum, 2=mean
        0, {OPNAME}_SUM, {OPNAME}_MEAN),
    ASCENDC_TPL_UINT_DECL(Dtype, BIT_WIDTH,   // dtype 编码
        {OPNAME}_TPL_FP16, {OPNAME}_TPL_FP32, {OPNAME}_TPL_BFP16)
);
```

**Backward Loss TilingKey 模板（标量系数）：**
```cpp
// tiling_key.h
ASCENDC_TPL_ARGS_DECL({OPNAME},
    BRC_TEMP_SCH_MODE_KEY_DECL(schMode),      // broadcast 调度模式
    ASCENDC_TPL_UINT_DECL(doutIsScalar, 1,    // dout 是否为标量
        0, ATTR_IS_TRUE)
);
```

**Reduction 系数计算（Tiling 阶段）：**
```cpp
// tiling.cpp
float reduceMeanCof = 1.0;
if (reduction == "mean") {
    int64_t totalElements = 1;
    for (int i = 0; i < inputShape.GetDimNum(); i++) {
        totalElements *= inputShape.GetDim(i);
    }
    reduceMeanCof = 1.0f / static_cast<float>(totalElements);
}
// 向 DAG 传递运行时标量参数（SetVar 不存在，正确 API 是 SetScalar）
brcBaseTiling.SetScalar<float>(reduceMeanCof);
```

### Loss TilingData 模板

```cpp
// 距离损失 TilingData（使用 atvoss 框架）
BEGIN_TILING_DATA_DEF({OpName}TilingData)
    TILING_DATA_FIELD_DEF_STRUCT(EleBaseTilingData, baseTiling);   // elementwise 基础
    TILING_DATA_FIELD_DEF_STRUCT(ReduceOpTilingData, reduceTiling); // reduce 路径
    TILING_DATA_FIELD_DEF(float, reductionCoef);                   // 1/N for mean
    // 算子特有参数
    // TILING_DATA_FIELD_DEF(float, sigma);
    // TILING_DATA_FIELD_DEF(float, multiplierValue);
END_TILING_DATA_DEF;

// 分类损失 TilingData（自定义结构）
BEGIN_TILING_DATA_DEF({OpName}TilingData)
    // 批次/核分配（N 维度）
    TILING_DATA_FIELD_DEF(int64_t, realCoreNum);
    TILING_DATA_FIELD_DEF(int64_t, frontCoreNum);
    TILING_DATA_FIELD_DEF(int64_t, frontCoreNSize);
    // 类维度（C 维度）
    TILING_DATA_FIELD_DEF(int64_t, C);
    TILING_DATA_FIELD_DEF(int64_t, cLoopTimes);
    TILING_DATA_FIELD_DEF(int64_t, cOnceNum);
    // 损失属性
    TILING_DATA_FIELD_DEF(int64_t, ignoreIndex);
    TILING_DATA_FIELD_DEF(float, labelSmooth);
    TILING_DATA_FIELD_DEF(float, avgFactor);  // 1/sum(weights) for mean
END_TILING_DATA_DEF;
```

### Loss DAG 模板（regbase）

**Forward 距离损失 DAG：**
```cpp
// {op_name}_dag.h — 以 SmoothL1 为例
template <typename T, typename PromoteT>
class {OpName}OpDag : public ElemwiseBinaryOP<T, T, T> {  // reduction=none
    __VEC_SCOPE__
    void Compute(LocalTensor<T>& predict, LocalTensor<T>& label,
                 LocalTensor<T>& out, uint32_t dataCount) {
        // Cast 到高精度
        LocalTensor<PromoteT> predictCast = ...;
        Cast(predictCast, predict, RoundMode::CAST_NONE, dataCount);
        // 计算差值
        Sub(diffBuf, predictCast, labelCast, dataCount);
        Abs(absDiff, diffBuf, dataCount);
        // 分段函数 (smooth L1)
        Compare(cmpMask, absDiff, sigmaTensor, CMPMODE::LT);
        Select(result, cmpMask, quadraticBranch, linearBranch, dataCount);
        // Cast 回原类型
        Cast(out, result, RoundMode::CAST_RINT, dataCount);
    }
};

// SumDag: 在 OpDag 基础上追加 ReduceSumOp
template <typename T, typename PromoteT>
class {OpName}SumDag : public {OpName}OpDag<T, PromoteT> {
    // 增加 ReduceSum 输出
};

// MeanDag: SumDag + Muls(1/N)
template <typename T, typename PromoteT>
class {OpName}MeanDag : public {OpName}SumDag<T, PromoteT> {
    // 增加 Muls(reductionCoef)
};
```

**Backward 梯度 DAG：**
```cpp
// {op_name}_grad_dag.h
template <typename U, typename T>
class {OpName}GradCast : public ElemwiseBinaryOP<U, U, U> {
    __VEC_SCOPE__
    void Compute(LocalTensor<U>& grads, LocalTensor<U>& predict,
                 LocalTensor<U>& label, LocalTensor<U>& out, uint32_t count) {
        // Cast to promote type
        Cast(gradsCast, grads, ...);
        // 计算梯度方向 (sign/derivative)
        Sub(diff, predictCast, labelCast, count);
        // ... 具体梯度公式
        // 乘以 reduction 系数 (从 Var[0] 获取)
        Muls(result, gradResult, reductionCoef, count);
        Cast(out, result, ...);
    }
};
```

### Loss APT 入口模板

```cpp
// {op_name}_apt.cpp
extern "C" __global__ __aicore__ void {op_name}(
    GM_ADDR predict, GM_ADDR label, GM_ADDR y,
    GM_ADDR workspace, GM_ADDR tiling) {
    // Forward 距离损失：按 Reduction 分发
    if (TILING_KEY_IS(REDUCTION_NONE_FP16)) {
        ElementwiseSch<{OpName}OpDag<half, float>> op;
    } else if (TILING_KEY_IS(REDUCTION_SUM_FP32)) {
        ReduceSch<{OpName}SumDag<float, float>> op;
    } else if (TILING_KEY_IS(REDUCTION_MEAN_FP32)) {
        ReduceSch<{OpName}MeanDag<float, float>> op;
    }
}

// {op_name}_grad_apt.cpp — Backward
extern "C" __global__ __aicore__ void {op_name}_grad(
    GM_ADDR grads, GM_ADDR predict, GM_ADDR label, GM_ADDR y,
    GM_ADDR workspace, GM_ADDR tiling) {
    // Backward：按 dout 类型分发
    if (TILING_KEY_IS(TENSOR_GRADS_KEY)) {
        BroadcastSch<{OpName}GradCast<half, float>> op;
    } else if (TILING_KEY_IS(SCALAR_GRADS_KEY)) {
        BroadcastSch<{OpName}GradScalarCast<half, float>> op;
    }
}
```

### Loss 实现 Checklist

- [ ] 确定 reduction 模式（none/mean/sum）及其对输出形状的影响
- [ ] Forward vs Backward：Forward 用多 DAG，Backward 用标量系数
- [ ] 整数标签处理：target dtype 独立于数据 dtype（INT32/INT64）
- [ ] 可选输入：weight/bias 用 OPTIONAL ParamType
- [ ] ignore_index：在 tiling 和 kernel 中都需要处理
- [ ] mean reduction 系数预计算：在 tiling 阶段算 1/N
- [ ] 多输出：loss + 中间结果（log_prob 等供 backward 使用）
- [ ] UB 规划：为 reduction 和标量系数预留空间

---
