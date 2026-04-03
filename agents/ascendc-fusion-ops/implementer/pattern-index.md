# Implementer Module: Index/Gather/Scatter 模式模板

> 条件加载模块。加载条件：`category` 为 index/gather/scatter
> 前提：已读取 agents/ascendc-fusion-ops/implementer/main.md 核心部分。

## Index/Gather/Scatter 模式模板

Index 类算子处理整数索引张量，核心特征：嵌套 TilingData、维度分解（pre/gather/post）、
多策略选择（scalar/transpose/lastdim）、Workspace 需求。

### Index 算子分类

| 类型 | 典型算子 | 语义 |
|------|---------|------|
| **Gather** | gather_elements, gather_v2, gather_nd | output[i] = data[indices[i]] |
| **Scatter** | scatter_elements, scatter_nd, scatter_add | output[indices[i]] = data[i] |
| **IndexPut** | index_put_v2 | output[indices] = value（支持 accumulate） |

### Index _def.cpp 模板

```cpp
namespace ops {
class {ClassName} : public OpDef {
public:
  explicit {ClassName}(const char* name) : OpDef(name)
  {
    this->Input("x")           // 数据张量
        .ParamType(REQUIRED)
        .DataType({ge::DT_BF16, ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
        .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .AutoContiguous();
    this->Input("index")       // 整数索引张量
        .ParamType(REQUIRED)
        .DataType({ge::DT_INT32, ge::DT_INT32, ge::DT_INT32, ge::DT_INT32})
        .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .AutoContiguous();
    this->Output("y")          // gather: shape=index.shape; scatter: shape=x.shape
        .ParamType(REQUIRED)
        .DataType({ge::DT_BF16, ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_INT32})
        .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
        .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});

    this->Attr("dim").AttrType(OPTIONAL).Int(0);  // gather/scatter 维度

    this->AICore().AddConfig("ascend950");
    // 或 ascend910b/ascend910_93 等
  }
};
OP_ADD({ClassName});
} // namespace ops
```

### Index TilingData — 嵌套结构模板

Index 类算子通常使用嵌套 TilingData，每种策略独立一个子结构：

```cpp
// 通用参数（所有策略共享）
BEGIN_TILING_DATA_DEF({OpName}TilingParam)
    // 维度分解：pre/gather/post
    TILING_DATA_FIELD_DEF(uint64_t, xPreDim);       // gather 轴之前的维度乘积
    TILING_DATA_FIELD_DEF(uint64_t, xGatherDim);     // gather 轴大小
    TILING_DATA_FIELD_DEF(uint64_t, xPostDim);       // gather 轴之后的维度乘积
    TILING_DATA_FIELD_DEF(uint64_t, idxPreDim);      // index 张量的对应分解
    TILING_DATA_FIELD_DEF(uint64_t, idxGatherDim);
    TILING_DATA_FIELD_DEF(uint64_t, idxPostDim);

    // 多核分组
    TILING_DATA_FIELD_DEF(uint64_t, coreGroupNum);
    TILING_DATA_FIELD_DEF(uint64_t, formerGroupCoreNum);
    TILING_DATA_FIELD_DEF(uint64_t, tailGroupCoreNum);
    TILING_DATA_FIELD_DEF(uint64_t, formerGroupPreDim);
    TILING_DATA_FIELD_DEF(uint64_t, tailGroupPreDim);
END_TILING_DATA_DEF;

// 策略A: Scalar（逐元素）
BEGIN_TILING_DATA_DEF({OpName}ScalarTiling)
    TILING_DATA_FIELD_DEF(uint64_t, maxIdxDataAlign);
    TILING_DATA_FIELD_DEF(uint64_t, formerGroupFormerData);
    TILING_DATA_FIELD_DEF(uint64_t, tailGroupTailData);
END_TILING_DATA_DEF;

// 策略B: LastDim（最后维度优化，含数组字段）
BEGIN_TILING_DATA_DEF({OpName}LastDimTiling)
    TILING_DATA_FIELD_DEF_ARR(int64_t, 8, xShape);           // 合并后的数据形状
    TILING_DATA_FIELD_DEF_ARR(int64_t, 8, indexShape);        // 合并后的索引形状
    TILING_DATA_FIELD_DEF_ARR(int64_t, 8, xStrideArray);     // 数据步长
    TILING_DATA_FIELD_DEF_ARR(int64_t, 8, indexStrideArray);  // 索引步长
    TILING_DATA_FIELD_DEF(int64_t, dimNum);
    TILING_DATA_FIELD_DEF(int64_t, xSliceNum);
    TILING_DATA_FIELD_DEF(int64_t, indexSliceNum);
    TILING_DATA_FIELD_DEF(int64_t, xBufferSize);
    TILING_DATA_FIELD_DEF(int64_t, indexBufferSize);
END_TILING_DATA_DEF;

// 顶层容器（包含所有策略）
BEGIN_TILING_DATA_DEF({OpName}TilingData)
    TILING_DATA_FIELD_DEF_STRUCT({OpName}TilingParam, params);
    TILING_DATA_FIELD_DEF_STRUCT({OpName}ScalarTiling, scalarTiling);
    TILING_DATA_FIELD_DEF_STRUCT({OpName}LastDimTiling, lastDimTiling);
END_TILING_DATA_DEF;
```

**关键：** `TILING_DATA_FIELD_DEF_STRUCT` 嵌套子结构，`TILING_DATA_FIELD_DEF_ARR` 定义固定长度数组。

### Index Tiling 逻辑模板

```cpp
// 维度分解：将 N-D 形状拆为 pre × gather × post
void DecomposeDimensions(const ge::Shape& xShape, int64_t dim) {
    xPreDim_ = 1;
    for (int i = 0; i < dim; i++) xPreDim_ *= xShape.GetDim(i);
    xGatherDim_ = xShape.GetDim(dim);
    xPostDim_ = 1;
    for (int i = dim + 1; i < xShape.GetDimNum(); i++) xPostDim_ *= xShape.GetDim(i);
    // index 张量同理（shape 可能不同）
}

// 策略选择
ge::graphStatus DoTiling() {
    DecomposeDimensions(xShape, dim);
    uint64_t totalElements = idxPreDim_ * idxGatherDim_ * idxPostDim_;

    if (idxPostDim_ == 1 && xPostDim_ == 1) {
        tilingKey_ = 0;  // Scalar: 逐元素处理
        DoScalarTiling();
    } else if (dim == xShape.GetDimNum() - 1) {
        tilingKey_ = 2;  // LastDim: 最后维度优化
        DoLastDimTiling();
    } else {
        tilingKey_ = 1;  // Transpose: 通用策略
        DoTransposeTiling();
    }
}

// MergeAxis 优化：合并连续相等维度减少循环
void MergeConsecutiveDims(ge::Shape& xShape, ge::Shape& idxShape) {
    // 如果 xShape[i] == idxShape[i]（非 gather 轴），可合并相邻维度
    // 降低有效维度数，加速步长计算
}
```

### Index Kernel 模板

```cpp
// {op_name}.cpp / {op_name}_apt.cpp
extern "C" __global__ __aicore__ void {op_name}(
    GM_ADDR x, GM_ADDR index, GM_ADDR y,
    GM_ADDR workspace, GM_ADDR tiling)
{
    GET_TILING_DATA(tilingData, tiling);
    if (TILING_KEY_IS(0)) {
        {OpName}ScalarKernel<DTYPE_X, int32_t> op;
        op.Init(x, index, y, workspace, tilingData);
        op.Process();
    } else if (TILING_KEY_IS(1)) {
        {OpName}TransposeKernel<DTYPE_X, int32_t> op;
        op.Init(x, index, y, workspace, tilingData);
        op.Process();
    } else if (TILING_KEY_IS(2)) {
        {OpName}LastDimKernel<DTYPE_X, int32_t> op;
        op.Init(x, index, y, workspace, tilingData);
        op.Process();
    }
}
```

**Kernel 处理核心循环：**
```cpp
template <typename T_X, typename T_IDX>
class {OpName}ScalarKernel {
    __aicore__ inline void Process() {
        for (size_t preDimId = 0; preDimId < curGroupPreDim; preDimId++) {
            uint64_t xPreOffset = preDimId * xDimPerPre;
            uint64_t idxPreOffset = preDimId * idxDimPerPre;
            for (size_t part = 0; part < dataPartNum; part++) {
                CopyInIdx(idxOffset, chunkSize);    // 加载 index 到 UB
                GatherCompute(xBaseOffset, chunkSize); // 用 index 值计算 x 偏移并搬运
                CopyOutY(idxOffset, chunkSize);     // 写出结果
            }
        }
    }
};
```

**Scatter 语义（使用 Functor 模式）：**
```cpp
// Gather: output[i] = input[indices[i]]
template <typename T>
struct GatherAssign {
    __aicore__ void operator()(__gm__ T* out, __gm__ T* in, uint32_t i, uint32_t idx) {
        out[i] = in[idx];
    }
};

// Scatter: output[indices[i]] = input[i]
template <typename T>
struct ScatterAssign {
    __aicore__ void operator()(__gm__ T* out, __gm__ T* in, uint32_t i, uint32_t idx) {
        out[idx] = in[i];
    }
};

// ScatterAdd: output[indices[i]] += input[i]（需原子操作）
template <typename T>
struct ScatterAdd {
    __aicore__ void operator()(__gm__ T* out, __gm__ T* in, uint32_t i, uint32_t idx) {
        Simt::AtomicAdd(out + idx, in[i]);
    }
};
```

### Index 实现 Checklist

- [ ] 确定 gather/scatter 语义和 Functor 选择
- [ ] 维度分解：计算 pre/gather/post 维度乘积
- [ ] 策略选择：Scalar vs LastDim vs Transpose
- [ ] 嵌套 TilingData：每种策略一个子结构 + 顶层容器
- [ ] 数组字段：使用 TILING_DATA_FIELD_DEF_ARR 存储多维 shape/stride
- [ ] 整数索引类型：T_IDX 模板参数（int32_t 或 int64_t）
- [ ] Workspace：Transpose 策略需要额外工作空间
- [ ] 多核分组：pre 维度分组 → 组内 post 维度分核
- [ ] Scatter accumulate 模式：KERNEL_TYPE_AIV_ONLY + AtomicAdd
- [ ] MergeAxis 优化：合并连续相等维度减少循环开销

---
