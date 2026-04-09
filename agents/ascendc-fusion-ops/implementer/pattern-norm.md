# Implementer Module: Normalization 模式模板

> 条件加载模块。加载条件：`category` 为 norm/layer_norm/rms_norm/group_norm/batch_norm
> 前提：已读取 agents/ascendc-fusion-ops/implementer/main.md 核心部分。

## Normalization 模式模板

Normalization 算子（RmsNorm、LayerNorm、GroupNorm 等）与 elementwise 的核心差异：
- 需要沿行/列方向做 **Reduction**（ReduceSum / Welford / 二分累加）
- **多输出**：y（归一化结果）+ 统计量（mean、rstd、variance）
- **额外输入**：scale/gamma、bias/beta、epsilon 属性
- **TilingData 复杂度高**：15-25 个字段，多变体分发
- **双路径 TilingKey**：full-load（整行放入 UB）vs split-D（分片处理）

### Normalization 算子分类

| 类型 | 代表算子 | Reduction 维度 | 输出 | 复杂度 |
|------|---------|---------------|------|--------|
| RmsNorm | rms_norm, gemma_rms_norm | 最后 N 维 | y, rstd | 中 |
| LayerNorm | layer_norm_v3 | 指定 norm axis | y, mean, rstd | 高 |
| GroupNorm | group_norm, group_norm_silu | 分组内 | y, mean, rstd | 高 |
| BatchNorm | batch_norm_v3 | batch 维度 | y, mean, var, saved_mean, saved_var | 极高 |

### _def.cpp 模板（Normalization 专用）

```cpp
namespace ops {
class {OpName} : public OpDef {
public:
    explicit {OpName}(const char* name) : OpDef(name)
    {
        // === 输入 ===
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();
        this->Input("gamma")                    // scale 权重
            .ParamType(REQUIRED)                // OPTIONAL 如果允许空
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT})  // gamma 通常 float
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();
        // [如需 beta] this->Input("beta")... 同 gamma 结构

        // === 输出 ===
        this->Output("y")                       // 归一化输出
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_BF16, ge::DT_FLOAT})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("rstd")                    // 1/sqrt(var+eps)
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT, ge::DT_FLOAT})  // rstd 总是 float
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        // [如需 mean] this->Output("mean")... 同 rstd 结构

        // === 属性 ===
        this->Attr("epsilon").AttrType(OPTIONAL).Float(1e-6);
        // [如需] this->Attr("begin_norm_axis").AttrType(OPTIONAL).Int(-1);

        // === 平台配置 ===
        this->AICore()
            .AddConfig("ascend910b")            // membase
            .AddConfig("ascend910_93");

        OpAICoreConfig config_regbase;
        config_regbase.DynamicCompileStaticFlag(true)
            .DynamicRankSupportFlag(true)
            .DynamicShapeSupportFlag(true)
            .ExtendCfgInfo("opFile.value", "{op_name}_apt");
        this->AICore().AddConfig("ascend950", config_regbase);
    }
};
OP_ADD({OpName});
}
```

关键点：
- gamma/rstd 的 DataType 通常固定为 float（不随 x 变化）
- epsilon 是 OPTIONAL 属性，默认值 1e-6（有些算子用 1e-5）
- 如有 beta，结构与 gamma 相同

### TilingData 设计（Normalization 专用）

Normalization 需要比 elementwise 更多的 TilingData 字段：

```cpp
namespace optiling {

// 方式 1：单一 TilingData（简单 norm，如 rms_norm full-load）
BEGIN_TILING_DATA_DEF({OpName}Arch35TilingData)
    // 维度信息
    TILING_DATA_FIELD_DEF(uint64_t, num_row);           // 行数（batch * 非 norm 维）
    TILING_DATA_FIELD_DEF(uint64_t, num_col);           // 列数（norm 维度大小）
    TILING_DATA_FIELD_DEF(uint64_t, num_col_align);     // 对齐后列数
    // 分块因子
    TILING_DATA_FIELD_DEF(uint64_t, block_factor);      // 每核处理行数
    TILING_DATA_FIELD_DEF(uint64_t, last_block_factor); // 尾核行数
    TILING_DATA_FIELD_DEF(uint64_t, ub_factor);         // 每次 UB 加载行数
    // Reduction 参数
    TILING_DATA_FIELD_DEF(uint64_t, col_flod_factor);   // 二分累加折叠深度
    TILING_DATA_FIELD_DEF(float, avg_factor);           // 1.0/num_col（求平均用）
    // 属性
    TILING_DATA_FIELD_DEF(float, epsilon);
END_TILING_DATA_DEF;

REGISTER_TILING_DATA_CLASS({OpName}_5000, {OpName}Arch35TilingData)

// 方式 2：多变体 TilingData（复杂 norm）
// 当 full-load 和 split-D 共存时，各自用独立的 TilingData
BEGIN_TILING_DATA_DEF({OpName}SplitTilingData)
    TILING_DATA_FIELD_DEF(uint64_t, num_row);
    TILING_DATA_FIELD_DEF(uint64_t, num_col);
    TILING_DATA_FIELD_DEF(uint32_t, row_factor);        // split 模式的行批次大小
    TILING_DATA_FIELD_DEF(uint32_t, ub_factor);
    TILING_DATA_FIELD_DEF(float, epsilon);
    TILING_DATA_FIELD_DEF(float, avg_factor);
END_TILING_DATA_DEF;

REGISTER_TILING_DATA_CLASS({OpName}, {OpName}SplitTilingData)
}
```

字段设计原则：
- **维度字段**：num_row、num_col、num_col_align（对齐到 block_size/dtype_size）
- **分块字段**：block_factor（核间分配）、ub_factor（UB 内循环行数）
- **Reduction 字段**：col_flod_factor（二分累加深度，= log2(num_col_align / vector_length)）
- **数学常量**：avg_factor = 1.0f / num_col，epsilon
- **尾处理**：last_block_factor（最后一个核的行数）

### Tiling 逻辑模板（ascend950 regbase）

```cpp
namespace optiling {
constexpr uint32_t NORM_REGBASE_NORMAL = 5000;  // full-load path
constexpr uint32_t NORM_REGBASE_SPLIT  = 2001;  // split-D path

ge::graphStatus TilingArch354{OpName}(
    gert::TilingContext* context, uint64_t numRow, uint64_t numCol,
    uint32_t numCore, uint64_t ubSize, ge::DataType xDtype,
    ge::DataType gammaDtype, float epsilon,
    {OpName}SplitTilingData& splitTd, {OpName}Arch35TilingData& arch35Td)
{
    uint64_t blockSize = Ops::Base::GetUbBlockSize(context);
    uint64_t vectorLen = Ops::Base::GetVRegSize(context) / sizeof(float);

    // 对齐 numCol 到 block boundary
    uint64_t dtypeSize = (xDtype == ge::DT_FLOAT) ? 4 : 2;
    uint64_t numColAlign = CeilDiv(numCol * dtypeSize, blockSize) * blockSize / dtypeSize;

    // 核间分配：每核 blockFactor 行
    uint64_t blockFactor = CeilDiv(numRow, (uint64_t)numCore);
    uint32_t useCoreNum = CeilDiv(numRow, blockFactor);
    context->SetBlockDim(useCoreNum);

    // UB 容量规划：每行需 numColAlign * dtypeSize 字节
    // 需要空间：inX(double buffer) + outY(double buffer) + gamma + rstd + tmpBuf
    uint64_t perRowBytes = numColAlign * dtypeSize;  // X/Y 每行
    uint64_t gammaBytes  = numColAlign * sizeof(float);  // gamma 总是 float
    uint64_t rstdPerRow  = sizeof(float);
    // tmpBuf 估算：用于 reduce 中间结果
    uint64_t tmpBytes = numColAlign * sizeof(float);

    uint64_t ubPerRow = 2 * perRowBytes    // inX + outY (double buffer -> /2 later)
                       + 2 * rstdPerRow;   // rstd double buffer
    uint64_t ubFixed  = gammaBytes + tmpBytes;
    uint64_t ubAvail  = ubSize - ubFixed;
    int64_t ubFactor  = ubAvail / (2 * ubPerRow);  // double buffer

    if (ubFactor >= 1 && numColAlign <= 16384) {
        // === Full-load 路径 ===
        uint32_t tilingKey = NORM_REGBASE_NORMAL;
        float avgFactor = 1.0f / numCol;
        // 计算二分累加折叠因子
        uint64_t colFlodFactor = 1;
        while (colFlodFactor * vectorLen < numColAlign) colFlodFactor *= 2;

        arch35Td.set_num_row(numRow);
        arch35Td.set_num_col(numCol);
        arch35Td.set_num_col_align(numColAlign);
        arch35Td.set_block_factor(blockFactor);
        arch35Td.set_last_block_factor(numRow - blockFactor * (useCoreNum - 1));
        arch35Td.set_ub_factor(ubFactor);
        arch35Td.set_col_flod_factor(colFlodFactor);
        arch35Td.set_avg_factor(avgFactor);
        arch35Td.set_epsilon(epsilon);

        context->SetTilingKey(tilingKey);
        arch35Td.SaveToBuffer(context->GetRawTilingData()->GetData(),
                              context->GetRawTilingData()->GetCapacity());
        context->GetRawTilingData()->SetDataSize(arch35Td.GetDataSize());
    } else {
        // === Split-D 路径（列维度超过 UB 容量）===
        uint32_t tilingKey = NORM_REGBASE_SPLIT;
        // ... 类似逻辑但使用 splitTd
        context->SetTilingKey(tilingKey);
    }

    // Workspace
    size_t* ws = context->GetWorkspaceSizes(1);
    ws[0] = 16 * 1024 * 1024;  // 16MB default

    return ge::GRAPH_SUCCESS;
}
}
```

### Kernel 实现模板（ascend950 regbase）

```cpp
namespace {OpName}Ns {
using namespace AscendC;

template <typename DX, typename DG>
class Kernel{OpName}RegBase {
public:
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR gamma, GM_ADDR y,
                                GM_ADDR rstd, const {OpName}Arch35TilingData* tiling)
    {
        curBlockIdx = GetBlockIdx();
        numRow   = tiling->num_row;
        numCol   = tiling->num_col;
        numColAlign = tiling->num_col_align;
        ubFactor    = tiling->ub_factor;
        blockFactor = tiling->block_factor;
        epsilon     = tiling->epsilon;
        avgFactor   = tiling->avg_factor;

        uint64_t rowsThisCore = (curBlockIdx == GetBlockNum() - 1)
            ? tiling->last_block_factor : blockFactor;
        uint64_t xOffset = curBlockIdx * blockFactor * numCol;

        xGm.SetGlobalBuffer((__gm__ DX*)x + xOffset, rowsThisCore * numCol);
        gammaGm.SetGlobalBuffer((__gm__ DG*)gamma, numCol);  // 全核共享
        yGm.SetGlobalBuffer((__gm__ DX*)y + xOffset, rowsThisCore * numCol);
        rstdGm.SetGlobalBuffer((__gm__ float*)rstd + curBlockIdx * blockFactor,
                               rowsThisCore);

        // === Buffer 初始化 ===
        pipe.InitBuffer(inQueueX, DOUBLE_BUF, ubFactor * numColAlign * sizeof(DX));
        pipe.InitBuffer(inQueueGamma, 1, numColAlign * sizeof(DG));
        pipe.InitBuffer(outQueueY, DOUBLE_BUF, ubFactor * numColAlign * sizeof(DX));
        uint64_t rstdBufSize = AlignUp(ubFactor, blockSizeB32) * sizeof(float);
        pipe.InitBuffer(outQueueRstd, DOUBLE_BUF, rstdBufSize);
        // 临时 buffer（reduce 中间结果）
        pipe.InitBuffer(tmpBuf, ubFactor * AlignUp(tiling->col_flod_factor,
                        blockSizeB32) * sizeof(float));
        pipe.InitBuffer(reduceTmpBuf, rstdBufSize);
    }

    __aicore__ inline void Process()
    {
        // 1. 加载 gamma（所有行共用，只加载一次）
        CopyInGamma();

        uint64_t loops = CeilDiv(rowsThisCore, ubFactor);
        for (uint64_t i = 0; i < loops; i++) {
            uint64_t curRows = (i == loops - 1)
                ? (rowsThisCore - i * ubFactor) : ubFactor;

            // 2. 加载 X 数据
            CopyInX(i * ubFactor * numCol, curRows);
            // 3. 计算 rstd = 1/sqrt(mean(x²) + epsilon)
            ComputeRstd(curRows);
            // 4. 计算 Y = X * rstd * gamma
            ComputeY(curRows);
            // 5. 写出 Y 和 rstd
            CopyOutY(i * ubFactor * numCol, curRows);
            CopyOutRstd(i * ubFactor, curRows);
        }
    }

private:
    // === Reduction 核心 ===
    __aicore__ inline void ComputeRstd(uint64_t curRows)
    {
        // 对每行执行：
        //   sum_sq = ReduceSum(x * x)      // 平方和
        //   var = sum_sq * avgFactor        // 方差（除以 N）
        //   rstd = 1/sqrt(var + epsilon)    // 倒数标准差
        //
        // Regbase 实现方式（用 MicroAPI）：
        //   __VEC_SCOPE__ {
        //     RegTensor<float> x, sq, sum;
        //     MaskReg mask = CreateMask<float, MaskPattern::ALL>();
        //     DataCopy(x, ubAddr);
        //     Mul(sq, x, x, mask);          // x²
        //     // 二分累加归约
        //     for (folding steps) { Add(sum, sum_lo, sum_hi, mask); }
        //     Muls(sum, sum, avgFactor, mask);
        //     Adds(sum, sum, epsilon, mask);
        //     Rsqrt(rstd, sum, mask);       // 或 Div + Sqrt
        //   }
        //
        // membase 实现方式（用 Tensor API）：
        //   LocalTensor<float> x2 = ...; Mul(x2, x, x, count);
        //   ReduceSum(sumBuf, x2, ...);
        //   Muls(sumBuf, sumBuf, avgFactor, count);
        //   Adds(sumBuf, sumBuf, epsilon, count);
        //   Rsqrt(rstdBuf, sumBuf, count);
    }

    // === 归一化计算 ===
    __aicore__ inline void ComputeY(uint64_t curRows)
    {
        // y = x * rstd * gamma
        // 注意类型处理：
        //   如果 DX=half/bfloat16，需先 Cast 到 float 计算再 Cast 回
        //   rstd 始终是 float
        //   gamma(DG) 可能是 float 或与 DX 同类型
    }

    static constexpr uint32_t DOUBLE_BUF = 2;
    TPipe pipe;
    TQue<QuePosition::VECIN, DOUBLE_BUF> inQueueX;
    TQue<QuePosition::VECIN, 1> inQueueGamma;
    TQue<QuePosition::VECOUT, DOUBLE_BUF> outQueueY;
    TQue<QuePosition::VECOUT, DOUBLE_BUF> outQueueRstd;
    TBuf<TPosition::VECCALC> tmpBuf;       // reduce 中间结果
    TBuf<TPosition::VECCALC> reduceTmpBuf; // reduce 暂存

    GlobalTensor<DX> xGm;
    GlobalTensor<DG> gammaGm;
    GlobalTensor<DX> yGm;
    GlobalTensor<float> rstdGm;

    uint64_t curBlockIdx, numRow, numCol, numColAlign;
    uint64_t blockFactor, ubFactor, rowsThisCore;
    float epsilon, avgFactor;
    uint32_t blockSizeB32 = GetUbBlockSize() / sizeof(float);
};
}
```

Buffer 模式对比（Normalization vs Elementwise）：

| 资源 | Elementwise | Normalization |
|------|------------|---------------|
| TQue VECIN | 1 (inX) | 2 (inX + inGamma) |
| TQue VECOUT | 1 (outY) | 2 (outY + outRstd) |
| TBuf VECCALC | 0 | 1-2 (tmpBuf + reduceTmpBuf) |
| GlobalTensor | 2 (x, y) | 4 (x, gamma, y, rstd) |
| TilingData 字段 | 3-5 | 9-15 |
| 典型 UB 利用率 | 高（大块搬运） | 中（需为 reduce 预留空间） |

### Kernel APT 入口模板

```cpp
#include "arch35/{op_name}_regbase.h"
#include "{op_name}_struct.h"

#define {OPNAME}_REGBASE_NORMAL 5000
#define {OPNAME}_REGBASE_SPLIT  2001

extern "C" __global__ __aicore__ void {op_name}(
    GM_ADDR x, GM_ADDR gamma, GM_ADDR y, GM_ADDR rstd,
    GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);

    if (TILING_KEY_IS({OPNAME}_REGBASE_NORMAL)) {
        GET_TILING_DATA_WITH_STRUCT({OpName}Arch35TilingData, td, tiling);
        {OpName}Ns::Kernel{OpName}RegBase<DTYPE_X, DTYPE_GAMMA> op;
        op.Init(x, gamma, y, rstd, &td);
        op.Process();
    } else if (TILING_KEY_IS({OPNAME}_REGBASE_SPLIT)) {
        GET_TILING_DATA_WITH_STRUCT({OpName}SplitTilingData, td, tiling);
        {OpName}Ns::Kernel{OpName}Split<DTYPE_X, DTYPE_GAMMA> op;
        op.Init(x, gamma, y, rstd, &td);
        op.Process();
    }
}
```

### CMakeLists.txt（ops-nn norm 类）

```cmake
# ops-nn/norm/{op_name}/CMakeLists.txt
set(SUPPORT_COMPUTE_UNIT "ascend950")
set(SUPPORT_TILING_DIR "arch35")

add_modules_sources(HOSTNAME ${OPHOST_NAME} MODE PRIVATE DIR ${CMAKE_CURRENT_SOURCE_DIR}
    OPTYPE {op_name} ACLNNTYPE aclnn COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR} DISABLE_IN_OPP TRUE)

# 如有共享依赖：
# add_modules_sources(... DEPENDENCIES norm_common)
```

### Normalization 模式 Checklist

实现 normalization 算子前确认：

- [ ] 确定 Reduction 维度（最后 N 维 / 指定 axis / 分组内）
- [ ] 确定输出列表（y 必须, rstd/mean/variance 按需）
- [ ] 确定 gamma/beta 是否可选（REQUIRED vs OPTIONAL）
- [ ] gamma/beta 的 dtype 是否独立于 x（通常 gamma 为 float）
- [ ] epsilon 默认值（1e-6 或 1e-5）
- [ ] TilingKey 方案：full-load (5000+) vs split-D (2001+)
- [ ] UB 规划：为 Reduction 中间结果预留空间（tmpBuf + reduceTmpBuf）
- [ ] 类型转换：half/bf16 输入需 Cast 到 float 进行 reduce 计算

---
