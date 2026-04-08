---
type: operator_card
platform: 950-regbase
verified: true
knowledge_refs: []
tags: [dynamic_mx_quant, quantization, MX, FP4, FP8]
related_apis: [Adds, AllocTensor, AscendC::MicroAPI, AscendC::RoundMode, Cast, DataCopy, DataCopyExtParams, DataCopyPad, DataCopyPadExtParams, DataCopyUnAlign, DataCopyUnAlignPost, DeQue, EnQue, FreeTensor, Muls, ReduceMax, ReduceMaxWithDataBlock]
note_id: oc_dynamic_mx_quant
aliases: [oc_dynamic_mx_quant]
---

# DynamicMxQuant 算法卡片

## 1. 概述与数学公式

动态混合指数（MX）量化算子。将 FP16/BF16 数据按指定轴分组，计算每组共享指数（mxscale），然后将数据量化为低精度格式（FP4 或 FP8）。

### 算法 0（基础 MX 量化）

对每组 `blocksize` 个元素 `{V_i}`:

```
shared_exp = floor(log2(max_i(|V_i|))) - emax
mxscale = 2^shared_exp
P_i = cast_to_dst_type(V_i / mxscale, round_mode)
```

其中 `emax` 由输出 dtype 决定：
- FLOAT4_E2M1: emax=2
- FLOAT4_E1M2: emax=0
- FLOAT8_E4M3FN: emax=8
- FLOAT8_E5M2: emax=15

### 算法 1（FP8 高精度缩放）

计算组内最大值 → 映射到目标 dtype 范围 → 提取无偏指数/尾数 → 应用舍入 → 输出 scale（ue8m0 格式）和量化值。

## 2. 接口规格

### 输入

| 名称 | dtype | shape 约束 | 说明 |
|------|-------|-----------|------|
| x | FLOAT16, BFLOAT16 | 1-7 维 ND | FP4 输出时最后一维必须为偶数 |

### 输出

| 名称 | dtype | shape 约束 | 说明 |
|------|-------|-----------|------|
| y | FP4_E2M1 / FP4_E1M2 / FP8_E4M3FN / FP8_E5M2 | 同输入 x | 量化结果 |
| mxscale | FLOAT8_E8M0 | rank(x)+1 | 每组的共享指数 |

**mxscale shape 推导规则**：
- 基于 x.shape，在 axis 维度替换为 `ceil(x.shape[axis] / blocksize)`
- axis 维度 pad 到偶数：`(dim + 1) / 2 * 2`
- 末尾追加一维大小为 2（交错输出格式）
- 最终 rank = rank(x) + 1

### 属性

| 名称 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| blocksize | INT64 | 32 | 分组大小，必须是 32 的倍数，最大 1024 |
| dst_type | INT64 | 40 | 输出类型编码：40=E2M1, 41=E1M2, 36=E4M3FN, 35=E5M2 |
| scale_alg | INT64 | 0 | 量化算法：0=基础, 1=FP8高精度 |
| axis | INT64 | -1 | 量化轴，范围 [-rank, rank-1] |
| round_mode | STRING | "rint" | 舍入模式："rint" / "floor" / "round" |

## 3. TilingData 完整定义

### 3.1 标准 TilingData（DynamicMxQuantTilingData）

用于非优化模板的标准 tiling 参数。非尾轴和尾轴模板共用此结构，但使用不同的字段子集。

```cpp
// 文件: op_host/arch35/dynamic_mx_quant_tiling_arch35.h
namespace optiling {

BEGIN_TILING_DATA_DEF(DynamicMxQuantTilingData)
TILING_DATA_FIELD_DEF(int64_t, totalCoreNum);
TILING_DATA_FIELD_DEF(int64_t, usedCoreNum);        // 实际使用的核数
TILING_DATA_FIELD_DEF(int64_t, blockFactor);        // 单核循环次数
TILING_DATA_FIELD_DEF(int64_t, tailBlockFactor);    // 尾核循环次数
TILING_DATA_FIELD_DEF(int64_t, ubDim);              // 合轴后，ubfactor所切的轴
TILING_DATA_FIELD_DEF(int64_t, uo);                 // 切分轴上的循环次数
TILING_DATA_FIELD_DEF(int64_t, ubFactor);           // 单次循环要处理的数据大小
TILING_DATA_FIELD_DEF(int64_t, tailUbFactor);       // 尾循环要处理的数据大小
TILING_DATA_FIELD_DEF(int64_t, roundMode);          // 数据类型转换的模式
TILING_DATA_FIELD_DEF(int64_t, dstType);            // 输出y的数据类型
TILING_DATA_FIELD_DEF(int64_t, blockSize);          // 进行微缩的数据块大小
TILING_DATA_FIELD_DEF(int64_t, scaleAlg);           // scale计算方法
TILING_DATA_FIELD_DEF(int64_t, blockSizeNumInAxis); // 在axis轴上有多少个blocksize
TILING_DATA_FIELD_DEF(int64_t, tailBlockSize);      // 指定轴要进行微缩的最后一个数据块大小
TILING_DATA_FIELD_DEF(int64_t, isPad);              // axis指定的轴是否需要补到blocksize的整数倍
TILING_DATA_FIELD_DEF(int64_t, isTailAxis);         // 是否为尾轴场景
TILING_DATA_FIELD_DEF(int64_t, preAxisSize);        // 合轴后axis前面轴的大小
TILING_DATA_FIELD_DEF(int64_t, postAxisSize);       // 合轴后axis后面轴的大小
TILING_DATA_FIELD_DEF(int64_t, mxScaleSize);        // scale数据大小
TILING_DATA_FIELD_DEF(int64_t, tilingKey);
// ---- 以下为 tail-axis (尾轴) 模板专用字段 ----
TILING_DATA_FIELD_DEF(int64_t, ubFactorDim0TailAxis);                  // 尾轴方向计算时dim0方向UB处理的行数
TILING_DATA_FIELD_DEF(int64_t, ubFactorDim1TailAxis);                  // 尾轴方向计算时dim1方向UB处理的block数
TILING_DATA_FIELD_DEF(int64_t, blockFactorDim0TailAxis);               // 尾轴方向计算时dim0方向正常核处理的循环次数
TILING_DATA_FIELD_DEF(int64_t, blockFactorDim1TailAxis);               // 尾轴方向计算时dim1方向正常核处理的循环次数
TILING_DATA_FIELD_DEF(int64_t, tailBlockFactorDim0TailAxis);           // 尾轴方向计算时dim0方向尾核处理的循环次数
TILING_DATA_FIELD_DEF(int64_t, tailBlockCountDim1TailAxis);            // 尾轴方向计算时dim1方向尾循环处理的block数
TILING_DATA_FIELD_DEF(int64_t, tailCoreStartIdxDim0TailAxis);          // dim0方向尾尾核开始索引
TILING_DATA_FIELD_DEF(int64_t, cutNumberForDim1TailAxis);              // 尾轴方向计算时1轴切分的次数
TILING_DATA_FIELD_DEF(int64_t, inputShapeDim1TailAxis);                // 尾轴大小
TILING_DATA_FIELD_DEF(int64_t, tailUbFactorDim0TailAxis);              // 尾轴行方向尾核最后一个循环处理的行数
TILING_DATA_FIELD_DEF(int64_t, isSplitDim1TailAxis);                   // 尾轴行方向是否切分1轴
TILING_DATA_FIELD_DEF(int64_t, tailBlockFactorDim1ForSplitDim1);       // 尾轴方向切分1轴后尾核dim1方向循环次数
TILING_DATA_FIELD_DEF(int64_t, tailLoopBlockTailCoreDim1ForSplitDim1); // 尾轴方向切分1轴后尾核dim1方向尾循环block数
TILING_DATA_FIELD_DEF(int64_t, dim1EachCoreForSplitDim1);              // 尾轴方向切分1轴后正常核处理的BLOCK数
END_TILING_DATA_DEF;

// 注册到 tiling key = 默认
REGISTER_TILING_DATA_CLASS(DynamicMxQuant, DynamicMxQuantTilingData)
```

### 3.2 优化 TilingData（DynamicMxQuant4OptimizeTilingData）

用于非尾轴优化模板（blocksize=32 且 postAxisSize 较小时），以 group 为单位分配核。

```cpp
BEGIN_TILING_DATA_DEF(DynamicMxQuant4OptimizeTilingData)
TILING_DATA_FIELD_DEF(int64_t, totalCoreNum);  // 总核数
TILING_DATA_FIELD_DEF(int64_t, usedCoreNum);   // 实际使用的核数
TILING_DATA_FIELD_DEF(int64_t, roundMode);     // 数据类型转换的模式
TILING_DATA_FIELD_DEF(int64_t, dstType);       // 输出y的数据类型
TILING_DATA_FIELD_DEF(int64_t, blockSize);     // 进行微缩的数据块大小
TILING_DATA_FIELD_DEF(int64_t, isPad);         // 量化轴最后一个block无法被blockSize整除时，为True
TILING_DATA_FIELD_DEF(int64_t, tailBlockSize); // 指定量化轴最后一个blockSize大小
TILING_DATA_FIELD_DEF(int64_t, scaleAlg);
TILING_DATA_FIELD_DEF(int64_t, tilingKey);
TILING_DATA_FIELD_DEF(int64_t, quantAxisSize);   // 优化非尾轴模板量化轴大小
TILING_DATA_FIELD_DEF(int64_t, preAxisSize);     // 合轴后axis前面轴的大小
TILING_DATA_FIELD_DEF(int64_t, postAxisSize);    // 合轴后axis后面轴的大小
TILING_DATA_FIELD_DEF(int64_t, mAlignSize);      // 量化轴对齐blockSize之后元素个数
TILING_DATA_FIELD_DEF(int64_t, nAlignSize);      // 融合尾轴对齐32,64,128之后元素个数
TILING_DATA_FIELD_DEF(int64_t, mAlignBlockSize); // 量化轴对齐blockSize之后block的个数
TILING_DATA_FIELD_DEF(int64_t, nAlignBlockSize); // 融合尾轴对齐32,64,128之后block的个数
TILING_DATA_FIELD_DEF(int64_t, mAlignGroupSize); // 量化轴对齐blockSize*2(一个Group)之后Group的个数
TILING_DATA_FIELD_DEF(int64_t, quantAxisIsOdd);  // 量化轴block数是否是奇数
TILING_DATA_FIELD_DEF(int64_t, totalGroupNum);   // 当前shape总共需要多少个Group才能计算完
TILING_DATA_FIELD_DEF(int64_t, groupPerCore);    // 每个核计算多少个Group
TILING_DATA_FIELD_DEF(int64_t, groupPerTail);    // 尾核计算多少个Group
TILING_DATA_FIELD_DEF(int64_t, groupPerUb);      // 每个UB可以放下多少个Group
TILING_DATA_FIELD_DEF(int64_t, totalBlockNum);   // 总共处理的block数量(对齐group后)
TILING_DATA_FIELD_DEF(int64_t, blockNumPerTask); // 每个任务处理多少个block
TILING_DATA_FIELD_DEF(int64_t, totalTaskNum);    // 总任务数量
TILING_DATA_FIELD_DEF(int64_t, rowPerHeadCore);
TILING_DATA_FIELD_DEF(int64_t, rowPerTailCore);
TILING_DATA_FIELD_DEF(int64_t, needPadPostAxis); // 融合尾轴是否需要对齐
END_TILING_DATA_DEF;

// 注册到 tiling key = 20000 (大尾轴优化) 和 10000 (小尾轴优化)
REGISTER_TILING_DATA_CLASS(DynamicMxQuant_20000, DynamicMxQuant4OptimizeTilingData)
REGISTER_TILING_DATA_CLASS(DynamicMxQuant_10000, DynamicMxQuant4OptimizeTilingData)
```

### 3.3 辅助结构

```cpp
// Host 侧 tiling 计算的中间参数（非传输到 kernel 的）
struct DynamicMxQuantTilingParam {
    int64_t totalCoreNum{0};
    int64_t ubSize{0};
    uint32_t vfLen{0};
    uint32_t workspaceSize{0};
    int64_t axis{0};
    int64_t roundMode;
    int64_t dstType{0};
    int64_t blockSize{0};
    int64_t scaleAlg{0};
    bool isTailAxis{false};
    bool isPad{false};
    int64_t tailBlockSize{0};
    int64_t blockSizeNumInAxis{0};
    int64_t preAxisSize{1};
    int64_t axisSize{1};
    int64_t quantAxisSize{1};
    int64_t postAxisSize{1};
    int64_t mxScaleSize{0};
    int64_t ubDim{0};
    int64_t ubFactor{0};
    int64_t uo{1};
    int64_t usedCoreNum{0};
    int64_t tailUbFactor{0};
    int64_t blockFactor{0};
    int64_t tailBlockFactor{0};
    int64_t tilingKey{0};
    // tail-axis 专用
    int64_t ubFactorDim0TailAxis{0};
    int64_t ubFactorDim1TailAxis{0};
    int64_t blockFactorDim0TailAxis{0};
    int64_t blockFactorDim1TailAxis{0};
    int64_t tailBlockFactorDim0TailAxis{0};
    int64_t tailBlockCountDim1TailAxis{0};
    int64_t tailCoreStartIdxDim0TailAxis{0};
    int64_t cutNumberForDim1TailAxis{0};
    int64_t inputShapeDim1TailAxis{0};
    int64_t tailUbFactorDim0TailAxis{0};
    int64_t isSplitDim1TailAxis{0};
    int64_t tailBlockFactorDim1ForSplitDim1{0};
    int64_t tailLoopBlockTailCoreDim1ForSplitDim1{0};
    int64_t dim1EachCoreForSplitDim1{0};
    // 优化模板专用
    bool tailAxisOptimize{false};
    int64_t mAlignSize{1};
    int64_t nAlignSize{1};
    int64_t mAlignBlockSize{1};
    int64_t nAlignBlockSize{1};
    int64_t mAlignGroupSize{1};
    int64_t quantAxisIsOdd{0};
    int64_t totalGroupNum{0};
    int64_t groupPerCore{0};
    int64_t groupPerTail{0};
    int64_t groupPerUb{0};
    int64_t totalBlockNum{0};
    int64_t blockNumPerTask{0};
    int64_t totalTaskNum{0};
    int64_t rowPerHeadCore{0};
    int64_t rowPerTailCore{0};
    bool needPadPostAxis{false};
    bool isOptimize{false};
};

enum class RoundModeList {
    MODE_ROUND = 0,
    MODE_FLOOR = 1,
    MODE_CEIL = 2,
    MODE_TRUNC = 3,
    MODE_RINT = 4,
    MODE_HYBRID = 5,
    MODE_UNDEFINED = -1,
};

struct DynamicMxQuantCompileInfo {
    int64_t coreNum = 0;
    int64_t ubSize = 0;
};
```

## 4. Host Tiling 关键代码

### 4.1 轴参数计算（CalcAxisSize）

将多维 shape 沿 axis 折叠为三段: preAxisSize / axisSize / postAxisSize，并计算分组信息。

```cpp
// 文件: op_host/arch35/dynamic_mx_quant_tiling_arch35.cpp
static void CalcAxisSize(DynamicMxQuantTilingParam& tilingParam, const gert::Shape& xShape)
{
    int64_t dimSize = xShape.GetDim(tilingParam.axis);
    // 如果量化轴大小不足一个 blockSize，则缩小 blockSize
    if (dimSize < tilingParam.blockSize) {
        tilingParam.blockSize = dimSize;
    }
    // 合并 axis 之前的所有维度
    for (int64_t i = 0; i < tilingParam.axis; i++) {
        tilingParam.preAxisSize *= xShape.GetDim(i);
    }
    // 计算量化轴上有多少个 block 组
    tilingParam.blockSizeNumInAxis = Ops::Base::CeilDiv(dimSize, tilingParam.blockSize);
    // 将 blockSizeNumInAxis 乘入 preAxisSize，形成"展平后的行数"
    tilingParam.preAxisSize *= tilingParam.blockSizeNumInAxis;
    // 尾 block 大小
    tilingParam.tailBlockSize = GetRemainder(dimSize, tilingParam.blockSize);
    tilingParam.isPad = tilingParam.tailBlockSize != 0;
    if (tilingParam.tailBlockSize == 0) {
        tilingParam.tailBlockSize = tilingParam.blockSize;
    }
    tilingParam.axisSize = tilingParam.blockSize;
    tilingParam.quantAxisSize = tilingParam.blockSize;
    // 合并 axis 之后的所有维度
    for (size_t i = tilingParam.axis + 1; i < xShape.GetDimNum(); i++) {
        tilingParam.postAxisSize *= xShape.GetDim(i);
    }
}
```

### 4.2 UB 预算计算（SpliteUB）

决定每次 UB 循环处理多少数据，以及在哪个维度上切分（ubDim）。

```cpp
// 文件: op_host/arch35/dynamic_mx_quant_tiling_arch35.cpp
// 关键常量:
constexpr int64_t BYTES_OF_INPUT_TYPE = 2;       // FP16/BF16 = 2字节
constexpr int64_t N_BUFFER = 2;                  // ping-pong 双 buffer
constexpr int64_t EXIST_NODE_NUM = 3;            // input + output + scale 三路 buffer
constexpr int64_t RESERVED_UB_SIZE = 2 * 1024;   // UB 预留空间

// 在 DoTiling 中首先计算 maxUbAvailable:
// maxUbAvailable = (ubSize - RESERVED_UB_SIZE) / N_BUFFER / BYTES_OF_INPUT_TYPE / EXIST_NODE_NUM / blockSize;
// 含义：UB 总可用空间 / 双buffer / 每元素字节数 / 三路buffer / 每组元素数 = 能放下多少"组"

static void SpliteUB(DynamicMxQuantTilingParam& tilingParam, int64_t maxUbAvailable)
{
    // ---- 非尾轴场景：先尝试在 postAxis 上切分 ----
    if (!tilingParam.isTailAxis) {
        if (tilingParam.postAxisSize > maxUbAvailable) {
            // postAxisSize 太大，无法一次加载全部后轴 → ubDim=2，按后轴片段切分
            tilingParam.ubFactor = maxUbAvailable == 1 ? 1 : maxUbAvailable / DIGIT_TWO * DIGIT_TWO;
            tilingParam.ubDim = 2;  // NEW_SHAPE_INDEX_TWO
            maxUbAvailable = 0;
            tilingParam.uo = Ops::Base::CeilDiv(tilingParam.postAxisSize, tilingParam.ubFactor);
            tilingParam.tailUbFactor = GetRemainder(tilingParam.postAxisSize, tilingParam.ubFactor);
        } else {
            // postAxisSize 可以完全装入 → ubDim=0，后轴不切分
            tilingParam.ubFactor = tilingParam.postAxisSize;
            maxUbAvailable /= tilingParam.ubFactor;
            tilingParam.ubDim = 0;
            tilingParam.uo = 1;
            tilingParam.tailUbFactor = 0;
        }
    }
    // ---- 如果是尾轴，或者后轴装下后还有余量，继续在 preAxis 上切分 ----
    if (tilingParam.isTailAxis || maxUbAvailable != 0) {
        if (tilingParam.preAxisSize >= maxUbAvailable) {
            tilingParam.ubFactor = maxUbAvailable;
            // 对齐到 blockSizeNumInAxis 的整数倍，避免跨 block 组切分
            if (maxUbAvailable > tilingParam.blockSizeNumInAxis) {
                tilingParam.ubFactor =
                    maxUbAvailable / tilingParam.blockSizeNumInAxis * tilingParam.blockSizeNumInAxis;
            }
            tilingParam.uo = Ops::Base::CeilDiv(tilingParam.preAxisSize, tilingParam.ubFactor);
            tilingParam.tailUbFactor = GetRemainder(tilingParam.preAxisSize, tilingParam.ubFactor);
        } else {
            tilingParam.ubFactor = tilingParam.preAxisSize;
        }
    }
}
```

### 4.3 核间分配

```cpp
// 文件: op_host/arch35/dynamic_mx_quant_tiling_arch35.cpp (DoTiling 函数中)

// spliteCoreData 是需要分配给核心的总工作量
int64_t spliteCoreData =
    (tilingParam.ubDim == 2) ? tilingParam.uo * tilingParam.preAxisSize : tilingParam.uo;

// 均匀分配到核心
int64_t coreData = Ops::Base::CeilDiv(spliteCoreData, tilingParam.totalCoreNum);
tilingParam.usedCoreNum = Ops::Base::CeilDiv(spliteCoreData, coreData);
tilingParam.blockFactor = Ops::Base::CeilDiv(spliteCoreData, tilingParam.usedCoreNum);
tilingParam.tailBlockFactor = spliteCoreData - (tilingParam.usedCoreNum - 1) * tilingParam.blockFactor;
if (tilingParam.tailUbFactor == 0) {
    tilingParam.tailUbFactor = tilingParam.ubFactor;
}

// 注意：当核利用率不足 50% 且 ubFactor 足够大时，会缩小 ubFactor 以提高核利用率：
// if (spliteCoreData <= totalCoreNum / 2 && !IsMinUbFactor(...)) {
//     maxUbAvailable /= min(multiples, totalCoreNum / spliteCoreData);
//     SpliteUB(tilingParam, maxUbAvailable);  // 重新分块
// }
```

**尾轴场景的核间分配（CalcBaseTilingParam）**：

```cpp
// 先按 dim0（行方向）分核
int64_t fusedDim0 = FuseDimForTailAxis(inputShape); // 所有非尾轴维度乘积
int64_t maxUbAvailable = ubSize / N_BUFFER;

// 计算 UB 能处理的行数
int64_t inputSize = (DIM1_BLOCK_COUNT * blockSize * sizeof(T) + 32 - 1) / 32 * 32;
int64_t outputDataAndBuffer = (DIM1_BLOCK_COUNT * blockSize + 32 - 1) / 32 * 32 * doubleBufferMulByte;
int64_t outputScale = (DIM1_BLOCK_COUNT + 32 - 1) / 32 * 32;
int64_t buffer = (DIM1_BLOCK_COUNT * sizeof(T) * 2 + 32 - 1) / 32 * 32;
int64_t ubFactorDim0TailAxis = maxUbAvailable / (inputSize + outputDataAndBuffer + outputScale + buffer);
ubFactorDim0TailAxis = ubFactorDim0TailAxis / 4 * 4; // 对齐到 4

// 分核
int64_t usedCoreNum = min(CeilDiv(fusedDim0, ubFactorDim0TailAxis), totalCoreNum);
int64_t blockFactorDim0 = CeilDiv(CeilDiv(fusedDim0, ubFactorDim0TailAxis), usedCoreNum);

// 当行方向核利用率不足 50%，则从 dim1（列方向）借核
if (usedCoreNum <= totalCoreNum / 2 && dim1Size > DIM1_BLOCK_COUNT * blockSize) {
    SplitDim1(tilingParam);  // 列方向切分
} else {
    SplitDim0(tilingParam);  // 纯行方向切分
}
```

### 4.4 Tiling Key 编码规则

Tiling Key 是一个 4 位整数，编码输入/输出类型和模板选择：

```
千位: 1=FP16输入, 2=BF16输入
百位: 0=E2M1, 1=E1M2, 2=E4M3FN, 3=E5M2
十位: 0=尾轴+非优化(blocksize!=32), 1=非尾轴+非优化(postAxis>VL/2),
      2=非尾轴+优化(postAxis<=VL/2), 4=尾轴+优化(blocksize==32),
      5=尾轴+FP16优化(blocksize==32且FP16且FP4输出)
个位: 0=尾轴偶数场景(无需post操作), 1=其他场景(需要post操作)
```

```cpp
// 文件: op_host/arch35/dynamic_mx_quant_tiling_arch35.cpp
inline static void CalcTilingKey(DataType inputType, DataType outputType, DynamicMxQuantTilingParam& tilingParam)
{
    int64_t hundredDigit = inputType == DT_FLOAT16 ? 1 : 2;
    int64_t tenDigit = 0;
    if (outputType == DT_FLOAT4_E1M2)     tenDigit = 1;
    else if (outputType == DT_FLOAT8_E4M3FN) tenDigit = 2;
    else if (outputType == DT_FLOAT8_E5M2)   tenDigit = 3;

    int64_t dtypeSize = inputType == DT_FLOAT16 ? 4 : 2; // FP16需转FP32
    int64_t vRegSize = static_cast<int64_t>(tilingParam.vfLen) / dtypeSize / 2;

    int64_t digit = 0;
    if (tilingParam.isTailAxis && tilingParam.blockSize == 32 && inputType == DT_FLOAT16 &&
        Y_SUPPORT_DTYPE_FP4_SET.count(outputType) != 0 &&
        (tilingParam.roundMode == (int64_t)RoundModeList::MODE_RINT ||
         tilingParam.roundMode == (int64_t)RoundModeList::MODE_ROUND)) {
        digit = 5;  // FP16尾轴优化模板
    } else {
        digit = tilingParam.isTailAxis ? 0 :
                ((tilingParam.postAxisSize > vRegSize || tilingParam.blockSize > 320) ? 1 : 2);
    }

    int64_t isOdd = tilingParam.blockSizeNumInAxis % 2;
    int64_t axisScaleKey = isOdd == 0 && tilingParam.isTailAxis ? 0 : 1;
    tilingParam.tilingKey = hundredDigit * 1000 + tenDigit * 100 + digit * 10 + axisScaleKey;
}
```

**完整 TILING_KEY 分发表**：

```cpp
// 文件: op_kernel/dynamic_mx_quant.cpp
// ---- 标准模板 (偶数scale, 无需post) ----
#define TILING_KEY_FP16_FP4E2M1_QUANT_TAIL_AXIS          1000  // FP16→E2M1, 尾轴, ISTAIL=true
#define TILING_KEY_BF16_FP4E2M1_QUANT_TAIL_AXIS          2000
#define TILING_KEY_FP16_FP4E2M1_QUANT_OTHER_AXIS         1010  // FP16→E2M1, 非尾轴, ISTAIL=false
#define TILING_KEY_BF16_FP4E2M1_QUANT_OTHER_AXIS         2010
#define TILING_KEY_FP16_FP4E1M2_QUANT_TAIL_AXIS          1100
#define TILING_KEY_BF16_FP4E1M2_QUANT_TAIL_AXIS          2100
#define TILING_KEY_FP16_FP4E1M2_QUANT_OTHER_AXIS         1110
#define TILING_KEY_BF16_FP4E1M2_QUANT_OTHER_AXIS         2110
#define TILING_KEY_FP16_FP4E2M1_QUANT_SMALL_TAIL_AXIS    1020  // 非尾轴优化(postAxis<=VL/2)
#define TILING_KEY_BF16_FP4E2M1_QUANT_SMALL_TAIL_AXIS    2020
#define TILING_KEY_FP16_FP4E1M2_QUANT_SMALL_TAIL_AXIS    1120
#define TILING_KEY_BF16_FP4E1M2_QUANT_SMALL_TAIL_AXIS    2120
#define TILING_KEY_FP16_FP4E2M1_QUANT_TAIL_AXIS_PERF     1040  // 尾轴优化(blocksize==32)
#define TILING_KEY_BF16_FP4E2M1_QUANT_TAIL_AXIS_PERF     2040
#define TILING_KEY_FP16_FP4E1M2_QUANT_TAIL_AXIS_PERF     1140
#define TILING_KEY_BF16_FP4E1M2_QUANT_TAIL_AXIS_PERF     2140
// FP8 变体
#define TILING_KEY_FP16_FP8E4M3FN_QUANT_TAIL_AXIS        1200
#define TILING_KEY_BF16_FP8E4M3FN_QUANT_TAIL_AXIS        2200
#define TILING_KEY_FP16_FP8E4M3FN_QUANT_OTHER_AXIS       1210
#define TILING_KEY_BF16_FP8E4M3FN_QUANT_OTHER_AXIS       2210
#define TILING_KEY_FP16_FP8E5M2_QUANT_TAIL_AXIS          1300
#define TILING_KEY_BF16_FP8E5M2_QUANT_TAIL_AXIS          2300
#define TILING_KEY_FP16_FP8E5M2_QUANT_OTHER_AXIS         1310
#define TILING_KEY_BF16_FP8E5M2_QUANT_OTHER_AXIS         2310
#define TILING_KEY_FP16_FP8E4M3FN_QUANT_SMALL_TAIL_AXIS  1220
#define TILING_KEY_BF16_FP8E4M3FN_QUANT_SMALL_TAIL_AXIS  2220
#define TILING_KEY_FP16_FP8E5M2_QUANT_SMALL_TAIL_AXIS    1320
#define TILING_KEY_BF16_FP8E5M2_QUANT_SMALL_TAIL_AXIS    2320
#define TILING_KEY_FP16_FP8E4M3FN_QUANT_TAIL_AXIS_PERF   1240
#define TILING_KEY_BF16_FP8E4M3FN_QUANT_TAIL_AXIS_PERF   2240
#define TILING_KEY_FP16_FP8E5M2_QUANT_TAIL_AXIS_PERF     1340
#define TILING_KEY_BF16_FP8E5M2_QUANT_TAIL_AXIS_PERF     2340

// ---- 奇数 scale 场景 (需要 post 操作交错重排) ----
// 与上面对应，个位数变为 1，后面追加 DynamicMxQuantPost
#define TILING_KEY_FP16_FP4E2M1_QUANT_TAIL_AXIS_ODD_SCALE          1001
#define TILING_KEY_BF16_FP4E2M1_QUANT_TAIL_AXIS_ODD_SCALE          2001
// ... (完整 24 个 ODD_SCALE 变体，对应关系同上)

// ---- 非尾轴优化模板 (独立的 TilingData 类) ----
#define TILING_KEY_OPT_FOR_NOT_LAST_QUANT_AXIS_SMALL  10000  // postAxisSize <= 128
#define TILING_KEY_OPT_FOR_NOT_LAST_QUANT_AXIS_LARGE  20000  // postAxisSize > 128

// ---- FP16 尾轴优化模板 ----
#define TILING_KEY_FP16_FP4E2M1_QUANT_TAIL_AXIS_OPTIMIZE_F16_PERF  1050
#define TILING_KEY_FP16_FP4E1M2_QUANT_TAIL_AXIS_OPTIMIZE_F16_PERF  1150
#define TILING_KEY_FP16_FP4E2M1_QUANT_TAIL_AXIS_OPTIMIZE_F16_PERF_ODD_SCALE 1051
#define TILING_KEY_FP16_FP4E1M2_QUANT_TAIL_OPTIMIZE_F16_AXIS_PERF_ODD_SCALE 1151
```

**分发逻辑模式**：

```cpp
// Kernel 入口分发样例（每个 TILING_KEY 对应一个模板实例化）:
if (TILING_KEY_IS(TILING_KEY_FP16_FP4E2M1_QUANT_TAIL_AXIS)) {
    GET_TILING_DATA_WITH_STRUCT(DynamicMxQuantTilingData, tilingData, tiling);
    DynamicMxQuant::DynamicMxQuantNotTailAxis<half, fp4x2_e2m1_t, true> op;
    op.Init(x, y, mxScale, mxScale, &tilingData);  // 偶数: workspace=mxScale 本身
    op.Process();
} else if (TILING_KEY_IS(TILING_KEY_FP16_FP4E2M1_QUANT_TAIL_AXIS_ODD_SCALE)) {
    GET_TILING_DATA_WITH_STRUCT(DynamicMxQuantTilingData, tilingData, tiling);
    DynamicMxQuant::DynamicMxQuantNotTailAxis<half, fp4x2_e2m1_t, true> op;
    op.Init(x, y, mxScale, userWS, &tilingData);   // 奇数: 用 workspace 暂存
    op.Process();
    DynamicMxQuantPost postOp;                      // 追加 post 交错重排
    postOp.Init(mxScale, userWS, &tilingData);
    postOp.Process();
}
```

### 4.5 优化模板 Tiling

当满足条件 `axis != 最后一维 && blocksize == 32 && postAxisSize >= 64` 时，使用优化 tiling。

```cpp
// 文件: op_host/arch35/dynamic_mx_quant_optimize_tiling_arch35.cpp
ge::graphStatus DynamicMxQuantOptimzieTiling::SetTilingParams()
{
    auto xShape = context_->GetInputShape(0)->GetStorageShape();
    tilingParams.axis = tilingParams.axis >= 0 ? tilingParams.axis : tilingParams.axis + xShape.GetDimNum();

    int64_t dimSize = xShape.GetDim(tilingParams.axis);
    if (dimSize < tilingParams.blockSize) {
        tilingParams.blockSize = dimSize;
    }
    for (int64_t i = 0; i < tilingParams.axis; i++) {
        tilingParams.preAxisSize *= xShape.GetDim(i);
    }

    tilingParams.tailBlockSize = GetRemainder(dimSize, tilingParams.blockSize);
    tilingParams.isPad = tilingParams.tailBlockSize != 0;
    if (tilingParams.tailBlockSize == 0) {
        tilingParams.tailBlockSize = tilingParams.blockSize;
    }
    tilingParams.quantAxisSize = dimSize;
    for (size_t i = tilingParams.axis + 1; i < xShape.GetDimNum(); i++) {
        tilingParams.postAxisSize *= xShape.GetDim(i);
    }
    CalScaleSize(xShape);

    // 对齐量化轴和尾轴
    auto nAlignNum = N_ALIGN128;
    CalShapeAlign(nAlignNum);

    // 计算一次 UB 可以算多少个 group (group = 2 个相邻 block)
    uint64_t xUbSize = nAlignNum * tilingParams.blockSize * BLOCK_PER_GROUP * BYTES_OF_INPUT_TYPE;
    uint64_t yUbSize = nAlignNum * tilingParams.blockSize * BLOCK_PER_GROUP * MAX_BYTES_OF_OUTPUT_TYPE;
    uint64_t scaleUbSize = BLOCK_PER_GROUP * nAlignNum * UINT8_BYTES_SIZE;
    if (tilingParams.postAxisSize > N_ALIGN128) {
        // 大尾轴：额外需要 1/scale buffer 和 scale interleave buffer
        uint64_t tmpBufferUbSize = BLOCK_PER_GROUP * nAlignNum * UINT16_BYTES_SIZE;
        uint64_t tmpScaleBufferUbSize = BLOCK_PER_GROUP * nAlignNum * UINT8_BYTES_SIZE;
        tilingParams.groupPerUb = (tilingParams.ubSize - RESERVED_UB_SIZE) / N_BUFFER /
                                  (xUbSize + yUbSize + scaleUbSize + tmpBufferUbSize + tmpScaleBufferUbSize);
    } else {
        // 小尾轴
        tilingParams.groupPerUb =
            (tilingParams.ubSize - RESERVED_UB_SIZE) / N_BUFFER / (xUbSize + yUbSize + scaleUbSize);
    }

    // ---- 分核逻辑 ----
    if (tilingParams.postAxisSize <= N_ALIGN128) {
        // 小尾轴：以 group 为单位分核
        tilingParams.totalGroupNum =
            tilingParams.preAxisSize * tilingParams.mAlignGroupSize * tilingParams.nAlignBlockSize;
        tilingParams.groupPerCore =
            (tilingParams.totalGroupNum + tilingParams.totalCoreNum - 1) / tilingParams.totalCoreNum;
        tilingParams.usedCoreNum =
            (tilingParams.totalGroupNum + tilingParams.groupPerCore - 1) / tilingParams.groupPerCore;
        tilingParams.totalBlockNum = tilingParams.totalGroupNum * BLOCK_PER_GROUP;
        // 确定每个任务的 block 数
        if (tilingParams.groupPerUb * 2 * tilingParams.usedCoreNum < tilingParams.totalBlockNum) {
            tilingParams.blockNumPerTask = tilingParams.groupPerUb * 2;
        } else {
            tilingParams.blockNumPerTask =
                ((((tilingParams.totalBlockNum + tilingParams.usedCoreNum - 1) / tilingParams.usedCoreNum) + 1)
                 / BLOCK_PER_GROUP) * BLOCK_PER_GROUP;
        }
        tilingParams.totalTaskNum =
            (tilingParams.totalBlockNum + tilingParams.blockNumPerTask - 1) / tilingParams.blockNumPerTask;
    } else {
        // 大尾轴：按 groupPerUb 块分核
        tilingParams.nAlignBlockSize = (tilingParams.postAxisSize + N_ALIGN128 - 1) / N_ALIGN128;
        tilingParams.mAlignBlockSize =
            (tilingParams.quantAxisSize + tilingParams.groupPerUb * 2 * tilingParams.blockSize - 1) /
            (tilingParams.groupPerUb * 2 * tilingParams.blockSize);
        tilingParams.totalTaskNum =
            tilingParams.preAxisSize * tilingParams.nAlignBlockSize * tilingParams.mAlignBlockSize;
        tilingParams.usedCoreNum = std::min(tilingParams.totalCoreNum, tilingParams.totalTaskNum);
        tilingParams.rowPerHeadCore =
            (tilingParams.totalTaskNum + tilingParams.totalCoreNum - 1) / tilingParams.totalCoreNum;
        tilingParams.rowPerTailCore = tilingParams.totalTaskNum / tilingParams.totalCoreNum;
    }
    return ge::GRAPH_SUCCESS;
}

// 尾轴对齐到 32/64/128 三档
ge::graphStatus DynamicMxQuantOptimzieTiling::CalShapeAlign(int64_t& nAlignNum)
{
    tilingParams.mAlignSize =
        ((tilingParams.quantAxisSize + tilingParams.blockSize - 1) / tilingParams.blockSize) * tilingParams.blockSize;
    tilingParams.mAlignBlockSize =
        (tilingParams.quantAxisSize + tilingParams.blockSize - 1) / tilingParams.blockSize;

    if (tilingParams.postAxisSize <= N_ALIGN32)       nAlignNum = N_ALIGN32;
    else if (tilingParams.postAxisSize <= N_ALIGN64)  nAlignNum = N_ALIGN64;
    else                                              nAlignNum = N_ALIGN128;
    // FP4 最少需要 64 对齐
    if (nAlignNum == N_ALIGN32 && Y_SUPPORT_DTYPE_FP4_SET.count(yDtype) != 0) {
        nAlignNum = N_ALIGN64;
    }
    tilingParams.nAlignSize = ((tilingParams.postAxisSize + nAlignNum - 1) / nAlignNum) * nAlignNum;
    tilingParams.nAlignBlockSize = (tilingParams.postAxisSize + nAlignNum - 1) / nAlignNum;
    tilingParams.mAlignGroupSize =
        (tilingParams.quantAxisSize + tilingParams.blockSize * 2 - 1) / (tilingParams.blockSize * 2);
    return ge::GRAPH_SUCCESS;
}

// 优化模板 Tiling Key: 万位 1=小尾轴(<=128), 2=大尾轴(>128)
void DynamicMxQuantOptimzieTiling::SetTilingKey()
{
    int64_t tenThousandDigit = tilingParams.postAxisSize <= N_ALIGN128 ? 1 : 2;
    tilingParams.tilingKey = tenThousandDigit * 10000;
}
```

## 5. Kernel 关键代码

### 5.1 常量与类型定义

```cpp
// 文件: op_kernel/arch35/dynamic_mx_quant_common.h
namespace DynamicMxQuant {

// ---- 类型工具 ----
template <typename Tp, Tp v>
struct IntegralConstant { static constexpr Tp value = v; };
using trueType = IntegralConstant<bool, true>;
using falseType = IntegralConstant<bool, false>;
template <typename, typename> struct IsSame : public falseType {};
template <typename Tp> struct IsSame<Tp, Tp> : public trueType {};

// ---- 基础常量 ----
constexpr int64_t DB_BUFFER = 2;             // 双 buffer
constexpr int64_t DIM2 = 2;
constexpr int64_t DIGIT_TWO = 2;
constexpr int64_t DIGIT_FOUR = 4;
constexpr int64_t DIGIT_SIXTY_THREE = 63;
constexpr int64_t OUT_ELE_NUM_ONE_BLK = 64;       // FP4输出每block 64 个元素
constexpr int64_t OUT_ELE_NUM_ONE_BLK_FP8 = 32;   // FP8输出每block 32 个元素

// ---- BF16/FP32 浮点操作掩码 ----
constexpr uint16_t NAN_CUSTOMIZATION = 0x7f81;           // 自定义 NaN 标记 (BF16)
constexpr uint32_t NAN_CUSTOMIZATION_FP32 = 0x7f810000;  // 自定义 NaN 标记 (FP32)
constexpr uint16_t MAX_EXP_FOR_BF16 = 0x7f80;            // BF16 指数全1 (INF/NaN)
constexpr uint32_t MAX_EXP_FOR_FP32 = 0x7f800000;
constexpr uint16_t MAX_EXP_FOR_FP8 = 0x00ff;             // FP8 NaN 指数
constexpr uint32_t MAX_EXP_FOR_FP8_IN_FP32 = 0x000000ff;

// ---- FP4 特殊值 ----
constexpr uint16_t SPECIAL_VALUE_E2M1 = 0x00ff;
constexpr uint16_t SPECIAL_VALUE_E1M2 = 0x007f;
constexpr uint16_t THRESHOLD_E2M1 = 0x0100;
constexpr uint16_t THRESHOLD_E1M2 = 0x0080;
constexpr uint16_t NEW_MANTISSA = 0x0008;
constexpr uint16_t SPECIAL_EXP_THRESHOLD = 0x0040;
constexpr uint32_t SPECIAL_EXP_THRESHOLD_FP32 = 0x00400000;

// ---- 移位与偏置 ----
constexpr int16_t SHR_NUM_FOR_BF16 = 7;                 // BF16 指数右移位数
constexpr int16_t SHR_NUM_FOR_FP32 = 23;                // FP32 指数右移位数
constexpr uint16_t FP4_E2M1_BF16_MAX_EXP = 0x0100;      // E2M1 最大指数偏移 (BF16)
constexpr uint32_t FP4_E2M1_FP32_MAX_EXP = 0x01000000;  // E2M1 最大指数偏移 (FP32)
constexpr uint16_t BF16_EXP_BIAS = 0x7f00;               // BF16 指数偏置 (127<<7)
constexpr uint32_t FP32_EXP_BIAS = 0x7f000000;           // FP32 指数偏置 (127<<23)
constexpr int32_t FP32_BIAS = 127;
constexpr int32_t FP32_BIAS_NEG = -127;
constexpr int32_t NEG_ONE = -1;
constexpr float FOUR = 4.0;
constexpr float ONE_FOURTH = 0.25;
constexpr int32_t NEG_ZERO = 0x80000000;                 // -0.0 的位表示

// ---- 舍入模式 ----
constexpr int64_t MODE_ROUND = 0;
constexpr int64_t MODE_FLOOR = 1;
constexpr int64_t MODE_RINT = 4;

// ---- 其他 ----
constexpr uint16_t FP4_E1M2_MAX_EXP = 0x0000;
constexpr uint16_t FP8_E4M3_MAX_EXP = 0x0400;
constexpr uint16_t FP8_E5M2_MAX_EXP = 0x0780;
constexpr int32_t SCALE_BUFFER_SIZE = 16 * 1024;
constexpr int32_t MAX_MTE_BLOCK_COUNT = 4095;
constexpr uint16_t ABS_MASK_FOR_16BIT = 0x7fff;
constexpr uint32_t MAN_MASK_FLOAT = 0x007fffff;
constexpr float FP8_E4M3_INV_MAX = 0.002232142857;       // 1/448
constexpr float FP8_E5M2_INV_MAX = 0.000017438616;       // 1/57344
constexpr uint16_t HALF_INF = 0x7c00;
constexpr uint16_t INVALID_FLOAT16 = 0x7c00;
```

**模板辅助函数**（根据输入类型选择对应常量）：

```cpp
template <typename T>
__aicore__ inline constexpr int16_t GetShrNum() {
    if constexpr (IsSame<T, bfloat16_t>::value) return SHR_NUM_FOR_BF16;
    else return SHR_NUM_FOR_FP32;  // FP16 先转 FP32 再操作
}

template <typename T>
__aicore__ inline constexpr T GetMaxExp() {
    if constexpr (IsSame<T, uint16_t>::value) return MAX_EXP_FOR_BF16;
    else return MAX_EXP_FOR_FP32;
}

template <typename T>
__aicore__ inline constexpr T GetFp4MaxExp() {
    if constexpr (IsSame<T, uint16_t>::value) return FP4_E2M1_BF16_MAX_EXP;
    else return FP4_E2M1_FP32_MAX_EXP;
}

template <typename T>
__aicore__ inline constexpr T GetMaxBias() {
    if constexpr (IsSame<T, uint16_t>::value) return BF16_EXP_BIAS;
    else return FP32_EXP_BIAS;
}

template <typename T>
__aicore__ inline constexpr T GetNanValue() {
    if constexpr (IsSame<T, uint16_t>::value) return NAN_CUSTOMIZATION;
    else return NAN_CUSTOMIZATION_FP32;
}

template <typename T>
__aicore__ inline constexpr T GetSpecialExp() {
    if constexpr (IsSame<T, uint16_t>::value) return SPECIAL_EXP_THRESHOLD;
    else return SPECIAL_EXP_THRESHOLD_FP32;
}
```

### 5.2 基类初始化与 Buffer 分配

```cpp
// 文件: op_kernel/arch35/dynamic_mx_quant_not_tail_axis_base.h
template <typename T, typename U, const bool ISTAIL>
class DynamicMxQuantBase {
protected:
    TPipe pipe_;
    TQue<QuePosition::VECIN, DB_BUFFER> inQueue_;       // 输入双 buffer
    TQue<QuePosition::VECOUT, DB_BUFFER> mxScaleQueue_;  // scale 输出双 buffer
    TQue<QuePosition::VECOUT, DB_BUFFER> outQueue_;      // 量化值输出双 buffer
    GlobalTensor<T> xGm_;
    GlobalTensor<uint8_t> yGm_;
    GlobalTensor<uint8_t> mxScaleGm_;
    GlobalTensor<uint8_t> workspaceGm_;
    DataCopyExtParams inCopyParams_;
    DataCopyExtParams outCopyParams_;

    // 计算类型选择: FP16输入→用 uint32_t/float 中间计算, BF16输入→用 uint16_t/bfloat16_t
    using intCalcType = typename std::conditional<IsSame<T, half>::value, uint32_t, uint16_t>::type;
    constexpr static int16_t shrNum_ = GetShrNum<T>();
    constexpr static intCalcType maxExp_ = GetMaxExp<intCalcType>();
    constexpr static intCalcType f4Emax_ = GetFp4MaxExp<intCalcType>();
    constexpr static intCalcType f8Emax_ = GetFp8MaxExp<intCalcType>();
    constexpr static intCalcType maxBias_ = GetMaxBias<intCalcType>();
    constexpr static intCalcType nanValue_ = GetNanValue<intCalcType>();
    constexpr static intCalcType specialExp_ = GetSpecialExp<intCalcType>();
    // ... 其他成员变量省略
};

// Init 中的 buffer 分配:
template <typename T, typename U, const bool ISTAIL>
void DynamicMxQuantNotTailAxis<T, U, ISTAIL>::Init(
    GM_ADDR x, GM_ADDR y, GM_ADDR mxScale, GM_ADDR workspace,
    const DynamicMxQuantTilingData* tilingData)
{
    this->BaseInit(x, y, mxScale, workspace, tilingData);
    if (this->blockIdx_ >= this->usedCoreNum_) return;

    // 计算起始偏移（含 isPad 的复杂地址映射）
    blockLoopOffset_ = this->blockIdx_ * this->blockFactor_;
    if (this->ubDim_ == DIM2) {
        // ubDim=2: 按 postAxis 分片，需要交叉计算 block/scale 偏移
        scaleBlockOffset_ = blockLoopOffset_ / this->uo_ * this->postAxisSize_
                          + blockLoopOffset_ % this->uo_ * this->ubFactor_;
        // ... (isPad 场景的复杂偏移计算)
        bufferSize_ = this->ubFactor_ * this->blockSize_ * sizeof(T);
    } else {
        // ubDim=0: 按 preAxis 分片
        scaleBlockOffset_ = blockLoopOffset_ * this->ubFactor_ * this->postAxisSize_;
        bufferSize_ = this->ubFactor_ * this->blockSize_ * this->postAxisSize_ * sizeof(T);
    }

    this->xGm_.SetGlobalBuffer((__gm__ T*)(x) + blockOffset_);
    this->yGm_.SetGlobalBuffer((__gm__ uint8_t*)(y) + blockOffset_ / DIGIT_TWO);
    this->mxScaleGm_.SetGlobalBuffer((__gm__ uint8_t*)(mxScale) + scaleBlockOffset_);
    this->workspaceGm_.SetGlobalBuffer((__gm__ uint8_t*)(workspace) + scaleBlockOffset_);

    // Buffer 大小对齐到 UB block size
    bufferSize_ = Ops::Base::CeilAlign(bufferSize_, (int64_t)Ops::Base::GetUbBlockSize());
    this->pipe_.InitBuffer(this->inQueue_, DB_BUFFER, bufferSize_);
    this->pipe_.InitBuffer(this->mxScaleQueue_, DB_BUFFER, bufferSize_);
    this->pipe_.InitBuffer(this->outQueue_, DB_BUFFER, bufferSize_);
}
```

### 5.3 数据搬运模式 (CopyIn/CopyOut)

```cpp
// 文件: op_kernel/arch35/dynamic_mx_quant_not_tail_axis_base.h

// InitCopyParams: 根据 ubDim 设置 stride-based DataCopy 参数
template <typename T, typename U, const bool ISTAIL>
void DynamicMxQuantBase<T, U, ISTAIL>::InitCopyParams(int64_t blockCount, int64_t dataLen)
{
    if (ubDim_ == DIM2) {
        // ubDim=2: 从 GM 按 stride 读取 postAxisSize 间隔的数据
        inCopyParams_ = {
            static_cast<uint16_t>(blockCount),
            static_cast<uint32_t>(dataLen * sizeof(T)),                          // blockLen
            static_cast<uint32_t>((postAxisSize_) * sizeof(T)),                  // srcStride
            static_cast<uint32_t>(dataLen * sizeof(T)),                          // dstStride
            0};
        outCopyParams_ = {
            static_cast<uint16_t>(blockCount),
            static_cast<uint32_t>(dataLen / DIGIT_TWO * sizeof(uint8_t)),
            0,
            static_cast<uint32_t>((postAxisSize_ - dataLen) / DIGIT_TWO * sizeof(uint8_t)),
            0};
    } else {
        // ubDim=0: 连续读取
        inCopyParams_ = {
            static_cast<uint16_t>(blockCount),
            static_cast<uint32_t>(dataLen * sizeof(T)),
            0,
            static_cast<uint32_t>(dataLen * sizeof(T)),
            0};
        outCopyParams_ = {
            static_cast<uint16_t>(blockCount),
            static_cast<uint32_t>(dataLen / DIGIT_TWO * sizeof(uint8_t)),
            0, 0, 0};
    }
    inCopyParams_.srcStride -= inCopyParams_.blockLen;
    // 注意: srcStride 需要减去 blockLen，因为硬件自动前进 blockLen
}

// CopyIn: GM → UB
template <typename T, typename U, const bool ISTAIL>
void DynamicMxQuantBase<T, U, ISTAIL>::CopyIn(int64_t offset)
{
    LocalTensor<T> x = inQueue_.AllocTensor<T>();
    DataCopyPadExtParams<T> padParams = {false, 0, 0, 0};
    DataCopyPad<T, PaddingMode::Compact>(x, xGm_[offset], inCopyParams_, padParams);
    inQueue_.EnQue(x);
}

// CopyOut: UB → GM (y 和 scale 分别写回)
template <typename T, typename U, const bool ISTAIL>
void DynamicMxQuantBase<T, U, ISTAIL>::CopyOut(int64_t xOffset, int64_t scaleOffset, int64_t dataLen)
{
    DataCopyExtParams scaleCopyOutParams = {
        1, static_cast<uint32_t>(dataLen * sizeof(uint8_t)), 0, 0, 0};
    LocalTensor<uint8_t> mxScale = mxScaleQueue_.DeQue<uint8_t>();
    DataCopyPad(workspaceGm_[scaleOffset], mxScale, scaleCopyOutParams);
    mxScaleQueue_.FreeTensor(mxScale);

    LocalTensor<uint8_t> y = outQueue_.DeQue<uint8_t>();
    DataCopyPad(yGm_[xOffset / DIGIT_TWO], y, outCopyParams_);
    outQueue_.FreeTensor(y);
}
```

### 5.4 核心量化计算 (Compute) -- 非尾轴模板

这是最关键的计算函数。完整展示 MX 量化的寄存器级实现。

```cpp
// 文件: op_kernel/arch35/dynamic_mx_quant_not_tail_axis.h
// 模板参数: T=输入类型(half/bfloat16_t), U=输出类型(fp4x2_e2m1_t等), ISTAIL=是否为尾轴小block
template <typename T, typename U, const bool ISTAIL>
template <AscendC::RoundMode toBf16RoundMode, AscendC::RoundMode roundMode>
void DynamicMxQuantNotTailAxis<T, U, ISTAIL>::Compute(
    int64_t dataLen, int64_t blockCount,
    __ubuf__ T* xAddr, __ubuf__ uint8_t* mxScaleAddr, __ubuf__ uint8_t* yAddr)
{
    // calcType: FP16→float, BF16→bfloat16_t
    // calcTypeInt: FP16→uint32_t, BF16→uint16_t
    constexpr uint32_t vfLen = Ops::Base::GetVRegSize() / sizeof(calcType);
    uint16_t regLoop = static_cast<uint16_t>(dataLen) / vfLen;
    uint16_t tailVfLen = static_cast<uint16_t>(dataLen) % vfLen;

    __VEC_SCOPE__
    {
        // 声明所有寄存器张量
        AscendC::MicroAPI::RegTensor<calcType> xRegTensor;
        AscendC::MicroAPI::RegTensor<calcTypeInt> expRegTensor;
        AscendC::MicroAPI::RegTensor<calcTypeInt> expMaxRegTensor;
        AscendC::MicroAPI::RegTensor<calcTypeInt> maxEleRegTensor;
        AscendC::MicroAPI::RegTensor<calcTypeInt> fp4MaxExpRegTensor;
        AscendC::MicroAPI::RegTensor<calcTypeInt> fp8NanRegTensor;
        AscendC::MicroAPI::RegTensor<calcTypeInt> mxScaleRegTensor;
        AscendC::MicroAPI::RegTensor<uint16_t> fp16MxScale;
        AscendC::MicroAPI::RegTensor<uint8_t> mxScale;
        AscendC::MicroAPI::RegTensor<calcTypeInt> scaleReprocal;
        AscendC::MicroAPI::RegTensor<calcTypeInt> specialExpRegTensor;
        AscendC::MicroAPI::RegTensor<calcTypeInt> biasRegTensor;
        AscendC::MicroAPI::RegTensor<calcTypeInt> zeroRegTensor;
        AscendC::MicroAPI::RegTensor<calcTypeInt> nanRegTensor;
        AscendC::MicroAPI::RegTensor<uint8_t> out;
        AscendC::MicroAPI::UnalignReg u1;
        AscendC::MicroAPI::MaskReg infMask, zeroMask, invalidDataMask, specialDataMask;

        // 初始化常量寄存器
        AscendC::MicroAPI::Duplicate(maxEleRegTensor, this->maxExp_);   // 指数掩码 (0x7f80/0x7f800000)
        AscendC::MicroAPI::Duplicate(fp4MaxExpRegTensor, this->f4Emax_);
        AscendC::MicroAPI::Duplicate(fp8NanRegTensor, this->f8Emax_);
        AscendC::MicroAPI::Duplicate(biasRegTensor, this->maxBias_);
        AscendC::MicroAPI::Duplicate(zeroRegTensor, 0);
        AscendC::MicroAPI::Duplicate(nanRegTensor, this->nanValue_);
        AscendC::MicroAPI::Duplicate(specialExpRegTensor, this->specialExp_);

        for (uint16_t i = 0; i < regLoop; i++) {
            uint32_t pnum = vfLen;
            AscendC::MicroAPI::MaskReg p0 = AscendC::MicroAPI::UpdateMask<calcTypeInt>(pnum);

            // ===== 第一步: 提取最大指数 =====
            // 加载第一行数据，提取指数位
            this->template LoadData<calcType>(xAddr, i * vfLen, xRegTensor, p0);
            AscendC::MicroAPI::And(expMaxRegTensor,
                (AscendC::MicroAPI::RegTensor<calcTypeInt>&)xRegTensor, maxEleRegTensor, p0);

            // 遍历 blockSize 内其他行，取最大指数
            for (uint16_t j = 1; j < static_cast<uint16_t>(blockCount); j++) {
                this->template LoadData<calcType>(xAddr, j * dataLen + i * vfLen, xRegTensor, p0);
                AscendC::MicroAPI::And(expRegTensor,
                    (AscendC::MicroAPI::RegTensor<calcTypeInt>&)xRegTensor, maxEleRegTensor, p0);
                AscendC::MicroAPI::Max(expMaxRegTensor, expMaxRegTensor, expRegTensor, p0);
            }

            // ===== 第二步: 处理特殊值 =====
            AscendC::MicroAPI::Compare<calcTypeInt, CMPMODE::NE>(infMask, expMaxRegTensor, maxEleRegTensor, p0);
            AscendC::MicroAPI::Compare<calcTypeInt, CMPMODE::NE>(zeroMask, expMaxRegTensor, zeroRegTensor, p0);

            // FP4 额外处理: 限制最大指数不超过 emax
            if constexpr (IsSame<U, fp4x2_e2m1_t>::value) {
                AscendC::MicroAPI::Compare<calcTypeInt, CMPMODE::LE>(
                    invalidDataMask, expMaxRegTensor, fp4MaxExpRegTensor, p0);
                AscendC::MicroAPI::Select<calcTypeInt>(
                    expMaxRegTensor, fp4MaxExpRegTensor, expMaxRegTensor, invalidDataMask);
                AscendC::MicroAPI::Sub(expMaxRegTensor, expMaxRegTensor, fp4MaxExpRegTensor, p0);
            }

            // ===== 第三步: 计算 mxscale =====
            // shared_exp = (maxExp - emax) >> shrNum
            AscendC::MicroAPI::ShiftRights(mxScaleRegTensor, expMaxRegTensor, this->shrNum_, p0);
            // INF → fp8 NaN, 全零 → 0
            AscendC::MicroAPI::Select<calcTypeInt>(mxScaleRegTensor, mxScaleRegTensor, fp8NanRegTensor, infMask);
            AscendC::MicroAPI::Select<calcTypeInt>(mxScaleRegTensor, mxScaleRegTensor, zeroRegTensor, zeroMask);

            // Pack 到 uint8 并写入 UB
            if constexpr (IsSame<T, half>::value) {
                AscendC::MicroAPI::Pack(fp16MxScale, mxScaleRegTensor);  // uint32→uint16
                AscendC::MicroAPI::Pack(mxScale, fp16MxScale);           // uint16→uint8
            } else {
                AscendC::MicroAPI::Pack(mxScale, mxScaleRegTensor);      // uint16→uint8
            }
            AscendC::MicroAPI::DataCopyUnAlign(mxScaleAddr, mxScale, u1, vfLen);
            AscendC::MicroAPI::DataCopyUnAlignPost(mxScaleAddr, u1, 0);

            // ===== 第四步: 计算 1/scale (scaleReciprocal) =====
            AscendC::MicroAPI::Compare<calcTypeInt, CMPMODE::EQ>(
                specialDataMask, expMaxRegTensor, biasRegTensor, p0);
            AscendC::MicroAPI::Sub(scaleReprocal, biasRegTensor, expMaxRegTensor, p0);
            AscendC::MicroAPI::Select<calcTypeInt>(scaleReprocal, scaleReprocal, nanRegTensor, infMask);
            AscendC::MicroAPI::Select<calcTypeInt>(scaleReprocal, scaleReprocal, zeroRegTensor, zeroMask);
            AscendC::MicroAPI::Select<calcTypeInt>(
                scaleReprocal, specialExpRegTensor, scaleReprocal, specialDataMask);

            // ===== 第五步: 量化每个元素 =====
            for (uint16_t j = 0; j < static_cast<uint16_t>(blockCount); j++) {
                this->template LoadData<calcType>(xAddr, j * dataLen + i * vfLen, xRegTensor, p0);
                // CalcElement: 乘以 scaleReciprocal → Cast → Pack 为 FP4/FP8
                CalcElement<roundMode, U, calcType, calcTypeInt>(
                    xRegTensor, scaleReprocal, maxEleRegTensor, out, p0);
                auto addr = yAddr + (j * outDataLenAlign + i * vfLen) / DIGIT_TWO;
                AscendC::MicroAPI::DataCopyUnAlign(addr, out, u1, vfLen / DIGIT_TWO);
                AscendC::MicroAPI::DataCopyUnAlignPost(addr, u1, 0);
            }
        }
        // 尾部处理（tailVfLen != 0 时）与主循环结构相同，仅 mask 宽度不同
        // ... (完整代码见源文件，约 50 行，逻辑与上述相同)
    }
}
```

### 5.5 CalcElement 工具函数

**CalcElement（带 FP4 denormal 处理的完整量化路径）**：

```cpp
// 文件: op_kernel/arch35/dynamic_mx_quant_common.h

// 第一个重载: FP4 denormal 处理（在乘以 scale 之后、Cast 之前调用）
template <AscendC::RoundMode roundMode, typename outType, typename inType>
__aicore__ inline void CalcElement(
    AscendC::MicroAPI::RegTensor<inType>& in,
    AscendC::MicroAPI::RegTensor<int32_t>& maxEle,
    AscendC::MicroAPI::MaskReg mask)
{
    AscendC::MicroAPI::RegTensor<float> y1;
    AscendC::MicroAPI::MaskReg negValueMask, zeroMask, negZeroMask, zeroNegMask;
    AscendC::MicroAPI::RegTensor<int32_t> negZero;
    AscendC::MicroAPI::Duplicate(negZero, NEG_ZERO);  // -0.0

    // 检测 -0.0 输入
    AscendC::MicroAPI::CompareScalar<int32_t, CMPMODE::EQ>(
        zeroNegMask, (AscendC::MicroAPI::RegTensor<int32_t>&)in, NEG_ZERO, mask);

    if constexpr (IsSame<outType, fp4x2_e2m1_t>::value) {
        // E2M1 denormal 处理:
        // 提取指数 → 减去 bias → 取正 → 减1 → 构造 2^(-exp) → 乘以原值 → 截断 → 乘回
        AscendC::MicroAPI::RegTensor<int32_t> exp1, exp2;
        AscendC::MicroAPI::And(exp1, (AscendC::MicroAPI::RegTensor<int32_t>&)in, maxEle, mask);
        AscendC::MicroAPI::ShiftRights(exp1, exp1, SHR_NUM_FOR_FP32, mask);
        AscendC::MicroAPI::Adds(exp1, exp1, FP32_BIAS_NEG, mask);  // 无偏指数
        AscendC::MicroAPI::Maxs(exp1, exp1, 0, mask);
        AscendC::MicroAPI::Adds(exp1, exp1, NEG_ONE, mask);
        AscendC::MicroAPI::Muls(exp2, exp1, NEG_ONE, mask);
        AscendC::MicroAPI::Adds(exp2, exp2, FP32_BIAS, mask);
        AscendC::MicroAPI::ShiftLefts(exp2, exp2, SHR_NUM_FOR_FP32, mask);
        AscendC::MicroAPI::Mul(y1, in, (AscendC::MicroAPI::RegTensor<float>&)exp2, mask);
        AscendC::MicroAPI::Adds(exp1, exp1, FP32_BIAS, mask);
        AscendC::MicroAPI::ShiftLefts(exp1, exp1, SHR_NUM_FOR_FP32, mask);
        AscendC::MicroAPI::CompareScalar<float, CMPMODE::LT>(negValueMask, y1, 0, mask);
        AscendC::MicroAPI::Truncate<float, roundMode>(y1, y1, mask);
        AscendC::MicroAPI::Mul(in, y1, (AscendC::MicroAPI::RegTensor<float>&)exp1, mask);
    } else {
        // E1M2: 简化处理，乘4后截断再除4
        AscendC::MicroAPI::Muls(y1, in, FOUR, mask);
        AscendC::MicroAPI::CompareScalar<float, CMPMODE::LT>(negValueMask, y1, 0, mask);
        AscendC::MicroAPI::Truncate<float, roundMode>(y1, y1, mask);
        AscendC::MicroAPI::Muls(in, y1, ONE_FOURTH, mask);
    }

    // 保持 -0.0 的符号位
    AscendC::MicroAPI::CompareScalar<float, CMPMODE::EQ>(zeroMask, in, 0, mask);
    AscendC::MicroAPI::MaskAnd(negZeroMask, zeroMask, negValueMask, mask);
    AscendC::MicroAPI::MaskOr(zeroMask, negZeroMask, zeroNegMask, mask);
    AscendC::MicroAPI::Copy((AscendC::MicroAPI::RegTensor<int32_t>&)in, negZero, zeroMask);
}

// 第二个重载: 完整量化路径 (乘scale → denormal处理 → Cast → Pack)
template <AscendC::RoundMode roundMode, typename outType, typename inType, typename calcTypeInt>
__aicore__ inline void CalcElement(
    AscendC::MicroAPI::RegTensor<inType>& in,
    AscendC::MicroAPI::RegTensor<calcTypeInt>& scaleReprocal,
    AscendC::MicroAPI::RegTensor<calcTypeInt>& maxEle,
    AscendC::MicroAPI::RegTensor<uint8_t>& out,
    AscendC::MicroAPI::MaskReg mask)
{
    static constexpr AscendC::MicroAPI::CastTrait castTrait = {
        AscendC::MicroAPI::RegLayout::ZERO, AscendC::MicroAPI::SatMode::UNKNOWN,
        AscendC::MicroAPI::MaskMergeMode::ZEROING, roundMode};
    static constexpr AscendC::MicroAPI::CastTrait castTraitFp32ToBf16 = {
        AscendC::MicroAPI::RegLayout::ZERO, AscendC::MicroAPI::SatMode::NO_SAT,
        AscendC::MicroAPI::MaskMergeMode::ZEROING, roundMode};

    AscendC::MicroAPI::RegTensor<bfloat16_t> valueRegTensor;
    AscendC::MicroAPI::RegTensor<outType> y;
    AscendC::MicroAPI::RegTensor<uint16_t> yRegTensor;

    // 乘以 1/scale
    AscendC::MicroAPI::Mul(in, in, (AscendC::MicroAPI::RegTensor<inType>&)scaleReprocal, mask);

    if constexpr (IsSame<inType, float>::value) {
        // FP16 路径: float → denormal处理 → Cast FP32→BF16 → Pack → Cast BF16→FP4
        CalcElement<roundMode, outType, inType>(
            in, (AscendC::MicroAPI::RegTensor<int32_t>&)maxEle, mask);
        AscendC::MicroAPI::Cast<bfloat16_t, inType, castTraitFp32ToBf16>(valueRegTensor, in, mask);
        AscendC::MicroAPI::Pack(
            (AscendC::MicroAPI::RegTensor<uint16_t>&)valueRegTensor,
            (AscendC::MicroAPI::RegTensor<uint32_t>&)valueRegTensor);
        AscendC::MicroAPI::Cast<outType, bfloat16_t, castTrait>(y, valueRegTensor, mask);
    } else {
        // BF16 路径: 直接 Cast BF16→FP4/FP8
        AscendC::MicroAPI::Cast<outType, inType, castTrait>(y, in, mask);
    }

    // 最终 Pack: FP4/FP8 → uint16 → uint8
    AscendC::MicroAPI::Pack(yRegTensor, (AscendC::MicroAPI::RegTensor<uint32_t>&)y);
    AscendC::MicroAPI::Pack(out, yRegTensor);
}
```

### 5.6 Tail-axis 优化实现

尾轴模板（blocksize==32 时）按二维分块: dim0=行, dim1=列方向 block 数。使用向量交错加载和 ReduceMax 指令加速。

```cpp
// 文件: op_kernel/arch35/dynamic_mx_quant_tail_axis.h

// ---- 循环参数结构 ----
struct LoopParams {
    int64_t runningBlockFactorDim0{0};
    int64_t runningBlockFactorDim1{0};
    int64_t runningUbFactorDim0{0};
    int64_t runningUbFactorDim1{0};
    int64_t runningTailUbFactorDim0{0};
    int64_t runningTailUbFactorDim1{0};
    int64_t isPad{0};
};

// ---- Init: buffer 分配 ----
template <typename T, typename U>
void DynamicMxQuantTailAxis<T, U>::Init(...)
{
    // ... 解析 tiling data ...
    inputRowBytes_ = inputShapeDim1_ * sizeof(T);
    outputDataRowBytes_ = inputShapeDim1_ * sizeof(uint8_t) / DIGIT_TWO;
    outputScaleRowBytes_ = (inputShapeDim1_ + blockSize_ - 1) / blockSize_;

    vlForHalfNumber_ = Ops::Base::GetVRegSize() / sizeof(T);
    UBBlockSize_ = Ops::Base::GetUbBlockSize();
    elementAfterReduce_ = Ops::Base::GetVRegSize() / UBBlockSize_;

    // 6 路 buffer: input(双buff) + output(双buff) + scale(双buff) + maxExp + halfScale + outBuffer
    pipe_.InitBuffer(inQueue_, DB_BUFFER,
        CeilAlign(ubFactorDim0_ * ubFactorDim1_ * blockSize_ * sizeof(T), UBBlockSize_));
    pipe_.InitBuffer(outQueue_, DB_BUFFER,
        CeilAlign(ubFactorDim0_ * ubFactorDim1_ * blockSize_ / 2, vlForHalfNumber_));
    pipe_.InitBuffer(mxScaleQueue_, DB_BUFFER,
        CeilAlign(ubFactorDim0_ * ubFactorDim1_, UBBlockSize_));
    pipe_.InitBuffer(maxExpBuffer_,
        CeilAlign(ubFactorDim0_ * ubFactorDim1_ * sizeof(T), UBBlockSize_));
    pipe_.InitBuffer(maxhalfScaleBuffer_,
        CeilAlign(ubFactorDim0_ * ubFactorDim1_ * sizeof(T), UBBlockSize_));
    pipe_.InitBuffer(outBuffer_,
        CeilAlign(ubFactorDim0_ * ubFactorDim1_ * blockSize_ / 2, vlForHalfNumber_));
}

// ---- Process: 根据是否 dim1 切分选择路径 ----
template <typename T, typename U>
void DynamicMxQuantTailAxis<T, U>::Process()
{
    if (blockIdx_ >= usedCoreNum_) return;
    if (isSplitDim1_ == 1) ProcessDim1Split();
    else ProcessDim1NotSplit();
}

// ---- Compute: 三阶段计算 ----
template <typename T, typename U>
template <AscendC::RoundMode toBf16RoundMode, AscendC::RoundMode roundMode>
void DynamicMxQuantTailAxis<T, U>::Compute(
    int64_t realUbFactorDim0, int64_t realUbFactorDim1, int64_t isContainPad)
{
    LocalTensor<T> inLocal = inQueue_.DeQue<T>();
    LocalTensor<uint16_t> maxExpLocal = maxExpBuffer_.Get<uint16_t>();
    uint32_t totalScaleInUB = realUbFactorDim0 * realUbFactorDim1;
    uint32_t totalCountInUB = realUbFactorDim0 * realUbFactorDim1 * blockSize_;
    uint16_t loopNum = (totalCountInUB + vlForHalfNumber_ * 2 - 1) / (vlForHalfNumber_ * 2);
    uint16_t loopNumScale = (totalScaleInUB + vlForHalfNumber_ - 1) / vlForHalfNumber_;

    // 第一阶段: 求组内最大指数 (使用 DIST_DINTLV_B16 交错加载 + ReduceMaxWithDataBlock)
    ComputeMaxExp(srcAddr, maxExpAddr, totalCountInUB, loopNum);

    // 第二阶段: 计算 scale 和 1/scale
    ComputeScale(maxExpAddr, mxScaleLocalAddr, halfScaleLocalAddr, totalScaleInUB, loopNumScale);

    // 第三阶段: 量化数据 (使用 DIST_DINTLV_B16 加载 + E2B_B16 广播 scale + DIST_PACK4_B32 写回)
    if (isContainPad == 1) {
        ComputeData<toBf16RoundMode, roundMode>(srcAddr, halfScaleLocalAddr, outBufferAddr, ...);
        DeletePadData(outLocalAddr, outBufferAddr, realUbFactorDim0, ...);
    } else {
        ComputeData<toBf16RoundMode, roundMode>(srcAddr, halfScaleLocalAddr, outLocalAddr, ...);
    }
    inQueue_.FreeTensor(inLocal);
    outQueue_.EnQue(outLocal);
    mxScaleQueue_.EnQue(mxScaleLocal);
}

// ---- ComputeMaxExp: 用交错加载 + ReduceMax 求每组最大指数 ----
template <typename T, typename U>
void DynamicMxQuantTailAxis<T, U>::ComputeMaxExp(
    __ubuf__ T* srcAddr, __ubuf__ uint16_t* maxExpAddr, uint32_t totalCountInUB, uint16_t loopNum)
{
    __VEC_SCOPE__ {
        // 关键: 使用 DIST_DINTLV_B16 将相邻元素拆分到两个寄存器
        for (uint16_t i = 0; i < loopNum; i++) {
            AscendC::MicroAPI::DataCopy<
                T, PostLiteral::POST_MODE_UPDATE, LoadDist::DIST_DINTLV_B16>(
                vdExp0, vdExp1, srcAddr, vlForHalfNumber_ * 2);

            // FP16 需先转 BF16 再提取指数
            if constexpr (IsSame<T, half>::value) {
                // 检测 FP16 INF/NaN
                AscendC::MicroAPI::And(vdExpSelect0, (RegTensor<uint16_t>&)vdExp0, invalidmaskfp16, mask);
                AscendC::MicroAPI::Compare<uint16_t, CMPMODE::NE>(invalidDataMask0, vdExpSelect0, invalidmaskfp16, mask);
                // Cast half → bfloat16
                AscendC::MicroAPI::Cast<bfloat16_t, T, castTraitHalf2Bf16>(vdExp0BF16, vdExp0, mask);
                AscendC::MicroAPI::Cast<bfloat16_t, T, castTraitHalf2Bf16>(vdExp1BF16, vdExp1, mask);
                // 提取 BF16 指数位
                AscendC::MicroAPI::And(vdExpExtract0, (RegTensor<uint16_t>&)vdExp0BF16, expMaskBF16, mask);
                AscendC::MicroAPI::And(vdExpExtract1, (RegTensor<uint16_t>&)vdExp1BF16, expMaskBF16, mask);
                // INF 处理
                AscendC::MicroAPI::Select<uint16_t>(vdExpExtract0, vdExpExtract0, expMaskBF16, invalidDataMask0);
            } else {
                AscendC::MicroAPI::And(vdExpExtract0, (RegTensor<uint16_t>&)vdExp0, expMaskBF16, mask);
                AscendC::MicroAPI::And(vdExpExtract1, (RegTensor<uint16_t>&)vdExp1, expMaskBF16, mask);
            }
            // 两路取 Max → 再 ReduceMax 到每组一个值
            AscendC::MicroAPI::Max(vdMaxExp, vdExpExtract0, vdExpExtract1, mask);
            AscendC::MicroAPI::ReduceMaxWithDataBlock(vdMaxExp, vdMaxExp, mask);
            // 写回 maxExp buffer
            AscendC::MicroAPI::DataCopyUnAlign<uint16_t, PostLiteral::POST_MODE_UPDATE>(
                maxExpAddr, vdMaxExp, u1, elementAfterReduce_);
        }
        AscendC::MicroAPI::DataCopyUnAlignPost(maxExpAddr, u1, 0);
    }
}

// ---- ComputeData: 量化数据并打包 ----
template <typename T, typename U>
template <AscendC::RoundMode toBf16RoundMode, AscendC::RoundMode roundMode>
void DynamicMxQuantTailAxis<T, U>::ComputeData(
    __ubuf__ T* srcAddr, __ubuf__ uint16_t* halfScaleLocalAddr,
    __ubuf__ int8_t* outLocalAddr, uint32_t totalCountInUB, uint16_t loopNum)
{
    __VEC_SCOPE__ {
        for (uint16_t i = 0; i < loopNum; i++) {
            // 交错加载数据 (2路)
            AscendC::MicroAPI::DataCopy<
                T, PostLiteral::POST_MODE_UPDATE, LoadDist::DIST_DINTLV_B16>(
                vdExp0, vdExp1, srcAddr, vlForHalfNumber_ * 2);
            // 广播加载 scale (E2B_B16 = element-to-block 广播)
            AscendC::MicroAPI::DataCopy<
                uint16_t, PostLiteral::POST_MODE_UPDATE, LoadDist::DIST_E2B_B16>(
                halfScaleForMul, halfScaleLocalAddr, elementAfterReduce_);

            if constexpr (IsSame<T, half>::value) {
                // FP16: 先做 denormal 修正 → Cast BF16 → 乘 scale → 交错 → Cast FP4
                if constexpr (roundMode == RoundMode::CAST_RINT) {
                    FP16Convert(vdExp0, vdExp0, dataMask1);
                    FP16Convert(vdExp1, vdExp1, dataMask1);
                }
                AscendC::MicroAPI::Cast<bfloat16_t, T, castTraitHalf2Bf16>(vdExp0BF16, vdExp0, dataMask1);
                AscendC::MicroAPI::Cast<bfloat16_t, T, castTraitHalf2Bf16>(vdExp1BF16, vdExp1, dataMask1);
                AscendC::MicroAPI::Mul(vdExp0BF16, vdExp0BF16,
                    (RegTensor<bfloat16_t>&)halfScaleForMul, dataMask1);
                AscendC::MicroAPI::Mul(vdExp1BF16, vdExp1BF16,
                    (RegTensor<bfloat16_t>&)halfScaleForMul, dataMask1);
                AscendC::MicroAPI::Interleave(vdExp0BF16, vdExp1BF16, vdExp0BF16, vdExp1BF16);
                AscendC::MicroAPI::Cast<U, bfloat16_t, castTrait>(vdExp0FP4, vdExp0BF16, dataMask1);
                AscendC::MicroAPI::Cast<U, bfloat16_t, castTrait>(vdExp1FP4, vdExp1BF16, dataMask1);
            } else {
                // BF16 路径
                AscendC::MicroAPI::Mul(vdExp0, vdExp0, (RegTensor<T>&)halfScaleForMul, dataMask1);
                AscendC::MicroAPI::Mul(vdExp1, vdExp1, (RegTensor<T>&)halfScaleForMul, dataMask1);
                AscendC::MicroAPI::Interleave(vdExp0, vdExp1, vdExp0, vdExp1);
                AscendC::MicroAPI::Cast<U, T, castTrait>(vdExp0FP4, vdExp0, dataMask1);
                AscendC::MicroAPI::Cast<U, T, castTrait>(vdExp1FP4, vdExp1, dataMask1);
            }
            // 打包写回: DIST_PACK4_B32 将 FP4 值打包为 nibble 格式
            AscendC::MicroAPI::DataCopy<
                int8_t, PostLiteral::POST_MODE_UPDATE, StoreDist::DIST_PACK4_B32>(
                outLocalAddr, (RegTensor<int8_t>&)vdExp0FP4, OUT_ELE_NUM_ONE_BLK, dataMask1);
            AscendC::MicroAPI::DataCopy<
                int8_t, PostLiteral::POST_MODE_UPDATE, StoreDist::DIST_PACK4_B32>(
                outLocalAddr, (RegTensor<int8_t>&)vdExp1FP4, OUT_ELE_NUM_ONE_BLK, dataMask1);
        }
    }
}
```

## 6. InferShape 逻辑

```cpp
// 文件: op_host/dynamic_mx_quant_infershape.cpp
constexpr int64_t ALIGN_NUM = 2;

graphStatus InferShapeForDynamicMxQuant(gert::InferShapeContext* context)
{
    const gert::Shape* xShape = context->GetInputShape(0);
    gert::Shape* yShape = context->GetOutputShape(0);
    gert::Shape* scaleShape = context->GetOutputShape(1);

    // y.shape == x.shape (不变)
    *yShape = *xShape;

    auto attrsPtr = context->GetAttrs();
    const int32_t* axis = attrsPtr->GetAttrPointer<int32_t>(0);  // INDEX_ATTR_AXIS
    size_t dim = (*axis >= 0) ? static_cast<size_t>(*axis) : static_cast<size_t>(*axis + xShape->GetDimNum());
    const int32_t* blockSize = attrsPtr->GetAttrPointer<int32_t>(3);  // INDEX_ATTR_BLOCK_SIZE

    // scaleShape 推导:
    // 1. 先复制 xShape
    // 2. axis 维度替换为 ceil(axisDim / blockSize) / 2 (向上取半)
    // 3. 末尾追加维度 2
    int64_t dimSize = 0;
    if (xShape->GetDim(dim) == -1) {
        dimSize = -1;  // unknown dim
    } else {
        dimSize = Ops::Base::CeilDiv(xShape->GetDim(dim), static_cast<int64_t>(*blockSize));
        dimSize = (dimSize + ALIGN_NUM - 1) / ALIGN_NUM;  // 向上取偶的一半
    }
    *scaleShape = *xShape;
    scaleShape->SetDim(dim, dimSize);
    scaleShape->AppendDim(ALIGN_NUM);  // 追加交错维度 [2]

    return ge::GRAPH_SUCCESS;
}

ge::graphStatus InferDataTypeForDynamicMxQuant(gert::InferDataTypeContext* context)
{
    const int32_t* dstDtype = context->GetAttrs()->GetAttrPointer<int32_t>(2);  // INDEX_ATTR_DST_TYPE
    ge::DataType outDtype = static_cast<ge::DataType>(*dstDtype);
    // 支持: 40=E2M1, 41=E1M2, 36=E4M3FN, 35=E5M2
    context->SetOutputDataType(0, outDtype);
    context->SetOutputDataType(1, ge::DT_FLOAT8_E8M0);
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(DynamicMxQuant)
    .InferShape(InferShapeForDynamicMxQuant)
    .InferDataType(InferDataTypeForDynamicMxQuant);
```

## 7. 融合设计要点

### 数据流入接口

- **输入 buffer 格式**: FP16 或 BF16，连续排列
- **对齐要求**: 32 字节对齐（UB 分配），输入按 stride 模式加载（postAxisSize x sizeof(T)）
- **如果前级算子输出在 UB 中**: 可直接接入，省去 GM→UB 的 DataCopy；但需保证数据排列满足 blocksize 分组要求

### 数据流出接口

- **y 输出**: FP4（nibble packed，2 个值占 1 字节）或 FP8（1 字节/值）
- **mxscale 输出**: FLOAT8_E8M0 格式，交错排列（末尾多一维大小为 2）
- **后级算子接收时注意**: mxscale 的交错格式需要解交错才能按组索引

### 可融合边界

1. **前级 → 本算子**: DataCopy 之后、指数提取之前的位置可融合。如果前级算子的输出已在 UB 且为 FP16/BF16，可跳过 DataCopy 直接进入计算
2. **本算子 → 后级**: 量化完成后的 y 和 mxscale 已在 UB，可直接传递给后级算子而不写回 GM
3. **scale 计算独立性**: 步骤 2-6（指数提取→scale 计算）是纯 scale 路径，与数据路径（步骤 7-9）可流水线并行
4. **分组独立性**: 每个 blocksize 组的计算完全独立，适合与其他算子的分组操作融合

### 融合约束

1. **blocksize 对齐**: 融合后的循环结构必须以 blocksize 为最内层循环粒度
2. **FP4 packed 格式**: 如果输出 FP4，2 个值打包为 1 字节，后级算子必须能处理 packed 格式或先解包
3. **UB 空间竞争**: 本算子需要 input + output + scale + workspace 四类 buffer，融合时需重新计算 UB 预算
4. **FP32 中间精度**: FP16 输入在计算时提升到 FP32，融合时需保留 FP32 中间 buffer
5. **mxscale 交错输出**: 末尾追加的维度和偶数 padding 是输出格式硬约束，融合不能改变
6. **溢出模式**: kernel 开头设置了 FP32 溢出容忍（SetCtrlSpr），融合时需确认不影响其他算子的精度

## 8. 已知 Pitfalls

1. **FP4 最后一维必须为偶数** -- 因为 nibble packed 格式，奇数长度无法正确打包
2. **mxscale axis 维度 padding** -- 当 blockSizeNumInAxis 为奇数时，pad 到偶数并补零 scale，不要漏掉这一步
3. **FP16 输入的 denormal 特殊处理** -- FP4 输出时需要额外的尾数位操作（CalcElement / FP16Convert），不能简单 Cast
4. **stride-based DataCopy** -- 非连续内存访问需要正确设置 ExtParams 的 srcStride/dstStride，错误的 stride 会导致数据错位。注意: srcStride 需减去 blockLen，因为硬件自动前进 blockLen
5. **tail block 的 padding** -- 最后一组不足 blocksize 时隐式补零，scale 计算不受影响但量化值需要裁剪
6. **blocksize 必须是 32 的倍数** -- 硬件对齐要求，不满足会导致编译错误或运行异常
7. **mxscale 交错格式** -- 输出的 mxscale 末尾有 dim=2 的交错维度，按 [s0,s1], [s2,s3] 对排列，使用时需注意索引
8. **奇数 scale 需要 post 操作** -- 当 blockSizeNumInAxis 为奇数且非尾轴偶数场景时，需要额外的 DynamicMxQuantPost 将 workspace 中的 scale 重新交错排列到 mxScale 输出
9. **-0.0 保持** -- CalcElement 中对 -0.0 进行了特殊处理，量化后需保持 -0.0 的符号位

## 9. 平台支持与源码位置

| 平台 | kernel_mode | 支持状态 |
|------|-------------|---------|
| ascend950 | regbase | 支持（arch35，主力平台） |
| ascend910b | membase | 不支持 |

```
{workspace_root}/ops-nn/quant/dynamic_mx_quant/
├── op_host/
│   ├── dynamic_mx_quant_def.cpp              # 算子定义
│   ├── dynamic_mx_quant_infershape.cpp       # Shape 推导
│   ├── arch35/
│   │   ├── dynamic_mx_quant_tiling_arch35.h      # TilingData 结构定义
│   │   ├── dynamic_mx_quant_tiling_arch35.cpp    # 标准 Tiling 计算
│   │   └── dynamic_mx_quant_optimize_tiling_arch35.cpp  # 优化 Tiling
├── op_kernel/
│   ├── dynamic_mx_quant.cpp                  # Kernel 入口 + TILING_KEY 分发
│   └── arch35/
│       ├── dynamic_mx_quant_common.h             # 常量、类型工具、CalcElement
│       ├── dynamic_mx_quant_not_tail_axis_base.h # 非尾轴基类（Init/CopyIn/CopyOut）
│       ├── dynamic_mx_quant_not_tail_axis.h      # 非尾轴 FP4 模板（Compute）
│       ├── dynamic_mx_quant_not_tail_axis_optimize.h # 非尾轴优化模板
│       ├── dynamic_mx_quant_not_tail_axis_fp8.h  # 非尾轴 FP8 模板
│       ├── dynamic_mx_quant_tail_axis.h          # 尾轴 FP4 优化模板
│       ├── dynamic_mx_quant_tail_axis_fp8.h      # 尾轴 FP8 优化模板
│       ├── dynamic_mx_quant_post.h               # 奇数 scale 后处理
│       ├── dynamic_mx_quant_not_tail_axis_optimize_high_perf_large_tail.h
│       ├── dynamic_mx_quant_not_tail_axis_optimize_high_perf_small_tail.h
│       └── dynamic_mx_quant_tail_axis_optimize_fp16.h  # FP16 尾轴优化
└── CMakeLists.txt
```

## Related

- [[kc_kernel_code_patterns_950]] — shared: Adds, Cast, DataCopy, MicroAPI, Muls
- [[kc_operator_classification_common]] — shared: DataCopy, ReduceMax
- [[kc_performance_patterns_950]] — shared: Adds, Cast, DataCopy, DataCopyExtParams, DataCopyPad
- [[kc_performance_patterns_common]] — shared: DataCopy, DataCopyExtParams, DataCopyPad
- [[kc_reduction_optimization_950]] — shared: Adds, DataCopy, ReduceMax
- [[pit_p032-动态偏移写入的-ub-对齐陷阱-cannsim-不检测]] — shared: DataCopy, DataCopyUnAlign
- [[api_RoundMode]] — related_apis references RoundMode
- [[api_ReduceMax]] — related_apis references ReduceMax
