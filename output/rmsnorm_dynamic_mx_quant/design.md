# rmsnorm_dynamic_mx_quant Design

## 1. 基本信息

| 项 | 值 |
|---|---|
| op_name | rmsnorm_dynamic_mx_quant |
| class_name | RmsNormDynamicMxQuant |
| category | norm + quantization (fusion) |
| paradigm | regbase (ascend950) |
| invoke_mode | direct (.asc 单文件) |
| kernel_mode | regbase |

## 2. 编程范式

ascend950 regbase 范式：TPipe + TBuf<VECCALC> 进行 UB buffer 分配，__VEC_SCOPE__ + MicroAPI 进行计算，DataCopy with LoadDist/StoreDist 进行 GM/UB 传输。

## 3. 计算流程

融合算子：RmsNorm + MX FP8 E4M3 量化。

输入：x[M, K] bf16, gamma[K] bf16
输出：y[M, K] uint8 (fp8_e4m3), scale[M, ceil(K/32)] fp32

### 数据流

```
GM bf16 x[M, K]          GM bf16 gamma[K]
  |                         |
  | DataCopy (MTE2)         | DataCopy (MTE2, 一次性加载)
  v                         v
UB bf16 inBuf             UB bf16 gammaBuf
  |                         |
  | Cast bf16->fp32         | Cast bf16->fp32
  v                         v
UB fp32 fp32Buf           UB fp32 gammaFp32Buf
  |
  |--- Mul(x*x) -> squareBuf
  |--- ReduceSum(squareBuf) -> sumX2 (标量)
  |--- meanX2 = sumX2 / K
  |--- rms = sqrt(meanX2 + eps)
  |--- rsqrt = 1.0 / rms
  |--- Muls(fp32Buf, rsqrt) -> normBuf (x_normalized)
  |--- Mul(normBuf, gammaFp32Buf) -> normBuf (x_normed * gamma)
  |
  |--- MX Quantize (per 32-element block):
  |      for each block of 32 elements:
  |        Abs(block) -> absBuf
  |        ReduceMax(absBuf) -> amax
  |        scale = amax / fp8_e4m3_max
  |        Muls(block, 1/scale) -> scaled values
  |        Cast fp32->fp8_e4m3 (ROUND_R) -> yBuf (uint8)
  |        store scale -> scaleBuf
  |
  v                                    v
UB uint8 yBuf                        UB fp32 scaleBuf
  |                                    |
  | DataCopy (MTE3)                    | DataCopy (MTE3)
  v                                    v
GM uint8 y[M, K]                     GM fp32 scale[M, ceil(K/32)]
```

## 4. 数值格式说明

### 类型转换管线

| 步骤 | 类型 | 说明 |
|------|------|------|
| 输入 x | bf16 | 原始激活值 |
| 输入 gamma | bf16 | RmsNorm 权重 |
| Cast | fp32 | bf16->fp32 提升精度进行计算 [来源: add_rms_norm/add_rms_norm_apt.cpp:Cast] |
| RmsNorm 计算 | fp32 | x^2, ReduceSum, sqrt, normalize, mul gamma |
| MX 量化 | fp32->uint8 | 按 32 元素 block 量化到 fp8_e4m3 |
| 输出 y | uint8 | fp8_e4m3 编码存储为 uint8 |
| 输出 scale | fp32 | 每 block 一个 scale 值 |

### FP8 E4M3 规格

| 属性 | 值 |
|------|-----|
| 符号位 | 1 |
| 指数位 | 4 |
| 尾数位 | 3 |
| 最大值 (fp8_e4m3_max) | 448.0 [来源: operator_cards/dynamic_mx_quant § FP8规格] |
| 最小正规数 | 2^-6 = 0.015625 |

## 5. Tiling 策略

### 多核分配

- ascend950 有 64 个 vector core [来源: hardware_950_regbase § 核心数量]
- 按行分配：blockDim = min(64, M)
- 每核处理 M/blockDim 行（连续），尾核处理余量
- 一行必须由一个核完整处理（norm 需要行级统计量）

### 核内处理

Full-Load 模式（假设 K 能装入 UB）：
- 每核循环处理分配到的每一行
- 每行：CopyIn -> Compute(RmsNorm + MxQuantize) -> CopyOut

### UB 内存预算 (248KB = 253952 bytes) [来源: hardware_950_regbase § UB容量]

详见 Section 11。

### TilingData struct

```cpp
struct RmsNormDynamicMxQuantTilingData {
    uint32_t M;              // 行数
    uint32_t K;              // 列数（特征维）
    uint32_t KAlign;         // K 按 8 对齐（fp32 向量长度对齐）
    uint32_t blockFactor;    // 每核处理行数
    uint32_t lastBlockFactor;// 尾核处理行数
    uint32_t numBlocks;      // ceil(K/32)，MX 量化块数
    float epsilon;           // RmsNorm epsilon
    float avgFactor;         // 1.0f / K，预计算避免 kernel 除法
};
```

## 6. MX 量化详解

### Block 粒度

MX FP8 量化使用 32 元素为一组的 block 粒度：[来源: operator_cards/dynamic_mx_quant § 量化算法]
- 每个 block 独立计算一个 scale
- scale = amax_in_block / fp8_e4m3_max (448.0)
- 量化值 = round_to_nearest(x / scale)

### Scale 输出布局

scale[M, ceil(K/32)]，每行 ceil(K/32) 个 fp32 scale 值。

## 7. DataCopy 布局

### 输入 (GM -> UB)

x[M, K] bf16 按行连续存储。每行加载 K 个 bf16 元素。
gamma[K] bf16 在 Init 阶段一次性加载到 UB（所有行共享）。[来源: AI 推荐]

### 输出 (UB -> GM)

y[M, K] uint8 按行连续存储。每行写出 K 个 uint8。
scale[M, ceil(K/32)] fp32 按行连续存储。每行写出 ceil(K/32) 个 fp32。

### 对齐处理

- bf16 输入：K*2 bytes，需 32B 对齐 -> KAlign = ceil(K*2/32)*32/2 [来源: hardware_950_regbase § 地址对齐]
- uint8 输出：K bytes，需 32B 对齐 -> 尾部不满 32B 时使用 DataCopyPad [来源: add_rms_norm/add_rms_norm_apt.cpp:DataCopyPad]
- fp32 scale 输出：ceil(K/32)*4 bytes

## 8. 同步设计

regbase 范式使用 PipeBarrier<PIPE_ALL>() 进行 MTE/VEC 隔离。
__VEC_SCOPE__ block 内部自动处理 VEC 流水线隔离。
详见 Section 12。

## 9. 边界条件

| 条件 | 处理方式 |
|------|---------|
| K 不是 32 的倍数 | 最后一个 MX block 处理 K%32 个元素，pad 区域填 0 |
| K 不是 8 对齐 | KAlign 对齐到 8，pad 区域在 ReduceSum 前填 0 |
| M < 64 | blockDim = M，部分核空闲 |
| 尾核行数不同 | lastBlockFactor = M - (blockDim-1) * blockFactor |

## 10. 文件清单（直调模式）

```
output/rmsnorm_dynamic_mx_quant/
├── rmsnorm_dynamic_mx_quant.asc    # 单文件 kernel
├── CMakeLists.txt                   # 编译配置
├── build.sh                         # 编译+运行脚本
├── data_utils.h                     # 数据读写工具
├── scripts/
│   ├── gen_data.py                  # 生成测试数据 + golden
│   └── verify_result.py             # 精度验证
├── input/                           # 测试输入数据
└── output/                          # 运行输出数据
```

## 11. Phase 1: Host + Skeleton

### 11.1 TilingData Struct

```cpp
struct RmsNormDynamicMxQuantTilingData {
    uint32_t M;              // 行数
    uint32_t K;              // 列数（特征维）
    uint32_t KAlign;         // K 按 8 对齐（fp32 ReduceSum 要求）
    uint32_t blockFactor;    // 每核处理行数
    uint32_t lastBlockFactor;// 尾核处理行数
    uint32_t numBlocks;      // ceil(K/32)，MX 量化块数
    float epsilon;           // RmsNorm epsilon
    float avgFactor;         // 1.0f / K，预计算避免 kernel 除法
};
```

### 11.2 Tiling Function Logic

```cpp
void TilingFunc(uint32_t M, uint32_t K, float epsilon, TilingData* td) {
    constexpr uint32_t CORE_NUM = 64;  // ascend950 AIV cores [来源: hardware_950_regbase § 核心数量]
    
    // 对齐：fp32 ReduceSum 要求 8 元素对齐
    uint32_t KAlign = (K + 7) / 8 * 8;
    
    // 多核分配：按行分配，一行不可拆分
    uint32_t blockDim = std::min(CORE_NUM, M);
    uint32_t blockFactor = (M + blockDim - 1) / blockDim;
    uint32_t lastBlockFactor = M - (blockDim - 1) * blockFactor;
    
    // MX 量化块数
    uint32_t numBlocks = (K + 31) / 32;
    
    td->M = M;
    td->K = K;
    td->KAlign = KAlign;
    td->blockFactor = blockFactor;
    td->lastBlockFactor = lastBlockFactor;
    td->numBlocks = numBlocks;
    td->epsilon = epsilon;
    td->avgFactor = 1.0f / static_cast<float>(K);
}
```

### 11.3 UB Buffer Allocation (TPipe + TQue + TBuf)

ascend950 regbase 使用 **TQue** 管理输入/输出 buffer（自动 MTE2/VEC/MTE3 同步 + depth=2 双缓冲）[来源: knowledge_cards_memory_management_950_regbase § TQue双缓冲]，使用 **TBuf<VECCALC>** 管理中间计算 buffer [来源: knowledge_cards_memory_management_950_regbase § TBuf用途]。

**禁止 LocalMemAllocator。禁止 TBuf 用于输入输出。**

**类成员声明**：

```cpp
TPipe pipe_;
TQue<QuePosition::VECIN, 2> inQue_;         // x 输入行，bf16，depth=2 双缓冲 [来源: knowledge_cards_memory_management_950_regbase § TQue双缓冲]
TQue<QuePosition::VECOUT, 2> yOutQue_;      // y 量化输出，uint8，depth=2
TQue<QuePosition::VECOUT, 2> scaleOutQue_;  // scale 输出，fp32，depth=2
TBuf<TPosition::VECCALC> gammaInBuf_;       // gamma（加载一次，全行共享）[来源: knowledge_cards_memory_management_950_regbase § TBuf用途]
TBuf<TPosition::VECCALC> fp32Buf_;          // x cast fp32
TBuf<TPosition::VECCALC> gammaFp32Buf_;     // gamma cast fp32
TBuf<TPosition::VECCALC> squareBuf_;        // x^2 + reduce
TBuf<TPosition::VECCALC> normBuf_;          // 归一化结果
TBuf<TPosition::VECCALC> reduceTmpBuf_;     // ReduceSum/ReduceMax 工作空间
```

**pipe_.InitBuffer() 调用**（在 Init 中）：

```cpp
// --- TQue: 输入/输出队列，depth=2 自动双缓冲 ---
pipe_.InitBuffer(inQue_, 2, KAlign * sizeof(bfloat16_t));         // 2 * KAlign * 2 bytes
pipe_.InitBuffer(yOutQue_, 2, KAlign * sizeof(uint8_t));          // 2 * KAlign * 1 bytes
pipe_.InitBuffer(scaleOutQue_, 2, numBlocks * sizeof(float));     // 2 * numBlocks * 4 bytes

// --- TBuf: 中间计算 buffer，无队列 ---
pipe_.InitBuffer(gammaInBuf_, KAlign * sizeof(bfloat16_t));       // KAlign * 2 bytes
pipe_.InitBuffer(fp32Buf_, KAlign * sizeof(float));               // KAlign * 4 bytes
pipe_.InitBuffer(gammaFp32Buf_, KAlign * sizeof(float));          // KAlign * 4 bytes
pipe_.InitBuffer(squareBuf_, KAlign * sizeof(float));             // KAlign * 4 bytes
pipe_.InitBuffer(normBuf_, KAlign * sizeof(float));               // KAlign * 4 bytes
pipe_.InitBuffer(reduceTmpBuf_, KAlign * sizeof(float));          // KAlign * 4 bytes
```

**Buffer 清单与大小表**（K=4096, KAlign=4096, numBlocks=128）：

| Buffer | 类型 | 元素类型 | 元素数/slot | Slots | 大小 (bytes) | 用途 |
|--------|------|---------|------------|-------|-------------|------|
| inQue_ | TQue<VECIN,2> | bf16 | KAlign=4096 | 2 | 2 * 8192 = 16384 | 输入行 x[k] |
| yOutQue_ | TQue<VECOUT,2> | uint8 | KAlign=4096 | 2 | 2 * 4096 = 8192 | 量化输出 y |
| scaleOutQue_ | TQue<VECOUT,2> | fp32 | 128 | 2 | 2 * 512 = 1024 | MX scale 输出 |
| gammaInBuf_ | TBuf<VECCALC> | bf16 | KAlign=4096 | 1 | 8192 | gamma（一次性加载） |
| fp32Buf_ | TBuf<VECCALC> | fp32 | KAlign=4096 | 1 | 16384 | x cast fp32 |
| gammaFp32Buf_ | TBuf<VECCALC> | fp32 | KAlign=4096 | 1 | 16384 | gamma cast fp32 |
| squareBuf_ | TBuf<VECCALC> | fp32 | KAlign=4096 | 1 | 16384 | x^2 + ReduceSum |
| normBuf_ | TBuf<VECCALC> | fp32 | KAlign=4096 | 1 | 16384 | 归一化结果 |
| reduceTmpBuf_ | TBuf<VECCALC> | fp32 | KAlign=4096 | 1 | 16384 | ReduceSum/Max workspace |
| **合计** | | | | | **115,708** | **~113KB / 248KB** |

```
UB 可用 = 248KB = 253952 bytes [来源: hardware_950_regbase § UB容量]
K=4096 总消耗 ≈ 113KB，远小于 248KB，可 Full-Load。

公式（以 KAlign 记）：
  TQue:  KAlign*(2*2 + 2*1) + numBlocks*(2*4) = KAlign*6 + numBlocks*8
  TBuf:  KAlign*(2 + 4 + 4 + 4 + 4 + 4) = KAlign*22
  合计 ≈ KAlign*28 + numBlocks*8
  K_max ≈ (253952 - 8*ceil(K/32)) / 28 ≈ 9000 (保守估算)
```

### 11.4 Kernel Skeleton

```cpp
class RmsNormDynamicMxQuant {
public:
    __aicore__ inline void Init(GM_ADDR xGM, GM_ADDR gammaGM, GM_ADDR yGM, GM_ADDR scaleGM,
                                RmsNormDynamicMxQuantTilingData* tilingData);
    __aicore__ inline void Process();

private:
    __aicore__ inline void CopyIn(uint32_t rowIdx);
    __aicore__ inline void Compute(uint32_t rowIdx);
    __aicore__ inline void CopyOut(uint32_t rowIdx);

    // --- TQue: 输入/输出队列 ---
    TPipe pipe_;
    TQue<QuePosition::VECIN, 2> inQue_;         // x 输入，depth=2 双缓冲
    TQue<QuePosition::VECOUT, 2> yOutQue_;      // y 量化输出，depth=2
    TQue<QuePosition::VECOUT, 2> scaleOutQue_;  // scale 输出，depth=2

    // --- TBuf: 中间计算 buffer ---
    TBuf<TPosition::VECCALC> gammaInBuf_;       // gamma bf16（一次性加载）
    TBuf<TPosition::VECCALC> fp32Buf_;          // x cast fp32
    TBuf<TPosition::VECCALC> gammaFp32Buf_;     // gamma cast fp32
    TBuf<TPosition::VECCALC> squareBuf_;        // x^2 + ReduceSum
    TBuf<TPosition::VECCALC> normBuf_;          // 归一化结果
    TBuf<TPosition::VECCALC> reduceTmpBuf_;     // ReduceSum/ReduceMax workspace

    // GM tensors
    GlobalTensor<bfloat16_t> inputGM_;
    GlobalTensor<bfloat16_t> gammaGlobalGM_;
    GlobalTensor<uint8_t> outputGM_;
    GlobalTensor<float> scaleOutGM_;

    // Tiling parameters
    uint32_t M_, K_, KAlign_;
    uint32_t blockFactor_, lastBlockFactor_;
    uint32_t numBlocks_;
    float epsilon_, avgFactor_;
    uint32_t coreRows_, rowStart_;
};
```

**Init 方法**：

```cpp
__aicore__ inline void RmsNormDynamicMxQuant::Init(
    GM_ADDR xGM, GM_ADDR gammaGM, GM_ADDR yGM, GM_ADDR scaleGM,
    RmsNormDynamicMxQuantTilingData* tilingData)
{
    // 读取 tiling 参数
    M_ = tilingData->M;
    K_ = tilingData->K;
    KAlign_ = tilingData->KAlign;
    blockFactor_ = tilingData->blockFactor;
    lastBlockFactor_ = tilingData->lastBlockFactor;
    numBlocks_ = tilingData->numBlocks;
    epsilon_ = tilingData->epsilon;
    avgFactor_ = tilingData->avgFactor;

    // 计算本核负责的行范围
    uint32_t coreId = GetBlockIdx();
    coreRows_ = (coreId == GetBlockNum() - 1) ? lastBlockFactor_ : blockFactor_;
    rowStart_ = coreId * blockFactor_;

    // 初始化 GM 指针
    inputGM_.SetGlobalBuffer((__gm__ bfloat16_t*)xGM + rowStart_ * K_, coreRows_ * K_);
    gammaGlobalGM_.SetGlobalBuffer((__gm__ bfloat16_t*)gammaGM, K_);
    outputGM_.SetGlobalBuffer((__gm__ uint8_t*)yGM + rowStart_ * K_, coreRows_ * K_);
    scaleOutGM_.SetGlobalBuffer((__gm__ float*)scaleGM + rowStart_ * numBlocks_, coreRows_ * numBlocks_);

    // 分配 TQue buffer（输入/输出队列，depth=2 双缓冲）
    pipe_.InitBuffer(inQue_, 2, KAlign_ * sizeof(bfloat16_t));
    pipe_.InitBuffer(yOutQue_, 2, KAlign_ * sizeof(uint8_t));
    pipe_.InitBuffer(scaleOutQue_, 2, numBlocks_ * sizeof(float));

    // 分配 TBuf buffer（中间计算）
    pipe_.InitBuffer(gammaInBuf_, KAlign_ * sizeof(bfloat16_t));
    pipe_.InitBuffer(fp32Buf_, KAlign_ * sizeof(float));
    pipe_.InitBuffer(gammaFp32Buf_, KAlign_ * sizeof(float));
    pipe_.InitBuffer(squareBuf_, KAlign_ * sizeof(float));
    pipe_.InitBuffer(normBuf_, KAlign_ * sizeof(float));
    pipe_.InitBuffer(reduceTmpBuf_, KAlign_ * sizeof(float));

    // 一次性加载 gamma 到 gammaInBuf_（TBuf，无队列）
    LocalTensor<bfloat16_t> gammaLocal = gammaInBuf_.Get<bfloat16_t>();
    DataCopy(gammaLocal, gammaGlobalGM_, KAlign_);
    PipeBarrier<PIPE_ALL>();

    // gamma bf16 -> fp32 在 Init 中完成（只需一次）
    // Cast 在 __VEC_SCOPE__ 中完成
    LocalTensor<float> gammaFp32Local = gammaFp32Buf_.Get<float>();
    __ubuf__ bfloat16_t* gammaAddr = gammaLocal.GetPhyAddr();
    __ubuf__ float* gammaFp32Addr = gammaFp32Local.GetPhyAddr();
    ComputeGammaCast(gammaAddr, gammaFp32Addr, KAlign_);
}
```

**Process 方法**（展示 TQue lifecycle）：

```cpp
__aicore__ inline void RmsNormDynamicMxQuant::Process() {
    for (uint32_t row = 0; row < coreRows_; row++) {
        CopyIn(row);    // AllocTensor -> DataCopyPad -> EnQue(inQue_)
        Compute(row);   // DeQue(inQue_) -> 计算 -> FreeTensor(in) -> AllocTensor(out) -> EnQue(outQue_)
        CopyOut(row);   // DeQue(outQue_) -> DataCopy(GM) -> FreeTensor(out)
    }
}
```

**CopyIn 方法**（TQue VECIN lifecycle）：

```cpp
__aicore__ inline void RmsNormDynamicMxQuant::CopyIn(uint32_t rowIdx) {
    // 1. AllocTensor：从 inQue_ 分配一个 slot
    LocalTensor<bfloat16_t> inLocal = inQue_.AllocTensor<bfloat16_t>();

    // 2. DataCopyPad：GM -> UB，处理 32B 对齐 [来源: add_rms_norm/add_rms_norm_apt.cpp:DataCopyPad]
    DataCopyPad(inLocal, inputGM_[rowIdx * K_], {1, static_cast<uint16_t>(K_ * sizeof(bfloat16_t)), 0, 0});

    // 3. EnQue：数据就绪，推入队列供 Compute 消费
    inQue_.EnQue(inLocal);
}
```

**Compute 方法**（TQue DeQue/FreeTensor + AllocTensor/EnQue）：

```cpp
__aicore__ inline void RmsNormDynamicMxQuant::Compute(uint32_t rowIdx) {
    // --- 从输入队列取数据 ---
    LocalTensor<bfloat16_t> inLocal = inQue_.DeQue<bfloat16_t>();

    // --- 从输出队列分配 buffer ---
    LocalTensor<uint8_t> yLocal = yOutQue_.AllocTensor<uint8_t>();
    LocalTensor<float> scaleLocal = scaleOutQue_.AllocTensor<float>();

    // --- 获取 TBuf 和 TQue 的 __ubuf__ 指针 ---
    __ubuf__ bfloat16_t* inAddr = inLocal.GetPhyAddr();
    __ubuf__ float* fp32Addr = fp32Buf_.Get<float>().GetPhyAddr();
    __ubuf__ float* gammaFp32Addr = gammaFp32Buf_.Get<float>().GetPhyAddr();
    __ubuf__ float* squareAddr = squareBuf_.Get<float>().GetPhyAddr();
    __ubuf__ float* normAddr = normBuf_.Get<float>().GetPhyAddr();
    __ubuf__ uint8_t* yAddr = yLocal.GetPhyAddr();
    __ubuf__ float* scaleAddr = scaleLocal.GetPhyAddr();
    __ubuf__ float* reduceTmpAddr = reduceTmpBuf_.Get<float>().GetPhyAddr();

    // Step 1: RmsNorm（__VEC_SCOPE__ + RegTensor + MicroAPI）
    ComputeRmsNorm(inAddr, fp32Addr, gammaFp32Addr, squareAddr, normAddr,
                   reduceTmpAddr, K_, KAlign_, epsilon_, avgFactor_);

    // Step 2: MX Quantize（__VEC_SCOPE__ + RegTensor + MicroAPI）
    ComputeMxQuantize(normAddr, yAddr, scaleAddr, reduceTmpAddr, K_, numBlocks_);

    // --- 释放输入 buffer，推送输出 ---
    inQue_.FreeTensor(inLocal);
    yOutQue_.EnQue(yLocal);
    scaleOutQue_.EnQue(scaleLocal);
}
```

**CopyOut 方法**（TQue VECOUT lifecycle）：

```cpp
__aicore__ inline void RmsNormDynamicMxQuant::CopyOut(uint32_t rowIdx) {
    // 1. DeQue：从输出队列取已计算好的数据
    LocalTensor<uint8_t> yLocal = yOutQue_.DeQue<uint8_t>();
    LocalTensor<float> scaleLocal = scaleOutQue_.DeQue<float>();

    // 2. DataCopy：UB -> GM
    DataCopy(outputGM_[rowIdx * K_], yLocal, KAlign_);
    DataCopy(scaleOutGM_[rowIdx * numBlocks_], scaleLocal, numBlocks_);

    // 3. FreeTensor：释放 slot，允许下一行 Compute 复用
    yOutQue_.FreeTensor(yLocal);
    scaleOutQue_.FreeTensor(scaleLocal);
}
```

### 11.5 Synchronization

TQue EnQue/DeQue 提供自动的 MTE2 <-> VEC <-> MTE3 同步：

- **inQue_ (VECIN)**：CopyIn 中 EnQue 后，Compute 中 DeQue 隐式等待 MTE2 完成，确保数据到达 UB
- **yOutQue_ / scaleOutQue_ (VECOUT)**：Compute 中 EnQue 后，CopyOut 中 DeQue 隐式等待 VEC 完成，确保计算结果就绪

**双缓冲重叠**：depth=2 允许 row N+1 的 CopyIn（MTE2）与 row N 的 Compute（VEC）重叠执行。时间线：

```
Row 0:  |-- CopyIn(0) --|-- Compute(0) --------------|-- CopyOut(0) --|
Row 1:                   |-- CopyIn(1) --|-- Compute(1) --------------|-- CopyOut(1) --|
                                          ^^^ overlap: MTE2 与 VEC 并行
```

**PipeBarrier<PIPE_ALL>() 仅需用于**：Compute 内部多 pass 之间（例如 RmsNorm 的 ReduceSum pass 与 normalize pass 之间）。TQue 的 EnQue/DeQue 已覆盖跨 stage 同步，无需手动加 barrier。

### 11.6 Phase 1 Verification Points

| 验证项 | 方法 | 通过标准 |
|--------|------|---------|
| TilingData 结构正确 | 检查 sizeof 和字段偏移 | 所有字段类型匹配，无 padding 问题 |
| UB 预算不超限 | 计算 sum(all buffer sizes) | 总大小 < 248KB (253952 bytes) |
| TQue depth=2 | 检查 inQue_, yOutQue_, scaleOutQue_ 声明 | 均为 depth=2 |
| pipe_.InitBuffer 调用完整 | 对照 buffer 清单逐一检查 | 3 个 TQue + 6 个 TBuf 全部 InitBuffer |
| TQue lifecycle 正确 | CopyIn: Alloc->DataCopyPad->EnQue; Compute: DeQue->...->Free+EnQue; CopyOut: DeQue->DataCopy->Free | 每个 stage 的操作序列完整 |
| GM 指针偏移正确 | 手算 rowStart * K / rowStart * numBlocks | 与 shape 一致 |
| gamma 只加载一次 | Init 中 DataCopy 到 gammaInBuf_（TBuf） | 不在 per-row 循环内加载 |
| KAlign 对齐正确 | KAlign = ceil(K/8)*8 | ReduceSum 8 元素对齐要求 |
| 多核分配不拆行 | blockFactor = ceil(M/blockDim) | 每核处理完整行 |
| 编译通过 | opc 编译 | 无 error |

## 12. Phase 2: Kernel Implementation

### 12.1 Function Decomposition Table

| 方法 | 输入来源 | TQue/TBuf 操作 | 输出去向 |
|------|---------|---------------|---------|
| **CopyIn** | GM inputGM_ | `inQue_.AllocTensor()` -> `DataCopyPad()` -> `inQue_.EnQue()` | inQue_ |
| **Compute** | inQue_, TBuf 中间 buffer | `inQue_.DeQue()` -> `yOutQue_.AllocTensor()` / `scaleOutQue_.AllocTensor()` -> VEC 计算 -> `inQue_.FreeTensor()` -> `yOutQue_.EnQue()` / `scaleOutQue_.EnQue()` | yOutQue_, scaleOutQue_ |
| **CopyOut** | yOutQue_, scaleOutQue_ | `yOutQue_.DeQue()` / `scaleOutQue_.DeQue()` -> `DataCopy()` -> `yOutQue_.FreeTensor()` / `scaleOutQue_.FreeTensor()` | GM outputGM_, scaleOutGM_ |

### 12.2 CopyIn Implementation

```cpp
__aicore__ inline void RmsNormDynamicMxQuant::CopyIn(uint32_t rowIdx) {
    // AllocTensor：从 inQue_ (depth=2) 分配一个 slot
    LocalTensor<bfloat16_t> inLocal = inQue_.AllocTensor<bfloat16_t>();

    // DataCopyPad：GM -> UB，自动处理 32B 对齐 padding
    DataCopyPad(inLocal, inputGM_[rowIdx * K_],
                {1, static_cast<uint16_t>(K_ * sizeof(bfloat16_t)), 0, 0});

    // EnQue：数据就绪，推入 VECIN 队列，Compute 的 DeQue 会隐式等待 MTE2 完成
    inQue_.EnQue(inLocal);
}
```

**gamma 加载**（在 Init 中一次性完成，不走 TQue）：

```cpp
// gamma 是所有行共享的权重，只需加载一次到 TBuf
LocalTensor<bfloat16_t> gammaLocal = gammaInBuf_.Get<bfloat16_t>();
DataCopy(gammaLocal, gammaGlobalGM_, KAlign_);
PipeBarrier<PIPE_ALL>();
// 随后 cast 到 fp32（调用 ComputeGammaCast）
```

gamma 使用 `TBuf<VECCALC>` 而非 TQue，因为它不参与 per-row 的 Alloc/Free 循环，加载一次后常驻 UB。[来源: AI 推荐] [来源: knowledge_cards_memory_management_950_regbase § TBuf用途]

### 12.3 Compute -- RmsNorm

RmsNorm 计算公式：`y = x / sqrt(mean(x^2) + eps) * gamma`

Compute 方法从 inQue_ DeQue 获取输入，获取 __ubuf__ 指针后进入 __VEC_SCOPE__ + RegTensor + MicroAPI 计算。

```cpp
// 在 Compute 方法中：
LocalTensor<bfloat16_t> inLocal = inQue_.DeQue<bfloat16_t>();
// ... AllocTensor for outputs ...

// 获取 __ubuf__ 指针
__ubuf__ bfloat16_t* inAddr = inLocal.GetPhyAddr();
__ubuf__ float* fp32Addr = fp32Buf_.Get<float>().GetPhyAddr();
__ubuf__ float* gammaFp32Addr = gammaFp32Buf_.Get<float>().GetPhyAddr();
__ubuf__ float* squareAddr = squareBuf_.Get<float>().GetPhyAddr();
__ubuf__ float* normAddr = normBuf_.Get<float>().GetPhyAddr();
__ubuf__ float* reduceTmpAddr = reduceTmpBuf_.Get<float>().GetPhyAddr();

// 调用 VF function
ComputeRmsNorm(inAddr, fp32Addr, gammaFp32Addr, squareAddr, normAddr,
               reduceTmpAddr, K_, KAlign_, epsilon_, avgFactor_);
```

**ComputeRmsNorm 内部实现**：

```cpp
__aicore__ inline void ComputeRmsNorm(
    __ubuf__ bfloat16_t* inAddr,
    __ubuf__ float* fp32Addr,
    __ubuf__ float* gammaFp32Addr,
    __ubuf__ float* squareAddr,
    __ubuf__ float* normAddr,
    __ubuf__ float* reduceTmpAddr,
    uint32_t K, uint32_t KAlign, float epsilon, float avgFactor)
{
    constexpr uint32_t VL = VECTOR_REG_WIDTH / sizeof(float);  // 64 for ascend950
    uint16_t loopNum = (KAlign + VL - 1) / VL;
    uint32_t sreg = KAlign;

    // ---- Pass 1: Cast bf16 -> fp32 + compute x^2 ---- [来源: add_rms_norm/add_rms_norm_apt.cpp:Cast]
    __VEC_SCOPE__ {  // [来源: knowledge_cards_memory_management_950_regbase § ELU示例]
        RegTensor<float> vregIn;
        RegTensor<float> vregSquare;
        RegTensor<bfloat16_t> vregBf16;
        MaskReg mask;

        for (uint16_t i = 0; i < loopNum; i++) {
            mask = UpdateMask<float>(sreg);

            // Load bf16 from UB, unpack to fp32 register
            DataCopy<bfloat16_t, LoadDist::DIST_UNPACK_B16>(vregBf16, inAddr + i * VL);
            Cast<float, bfloat16_t, CAST_B16_TO_B32>(vregIn, vregBf16, mask);

            // Store fp32 to UB for later use
            DataCopy(fp32Addr + i * VL, vregIn, mask);

            // x^2
            Mul(vregSquare, vregIn, vregIn, mask);
            DataCopy(squareAddr + i * VL, vregSquare, mask);

            sreg -= VL;
        }
    }

    // ---- Pass 2: ReduceSum(x^2) -> mean -> rsqrt (scalar) ----
    // ReduceSum uses LocalTensor API (outside __VEC_SCOPE__)
    PipeBarrier<PIPE_ALL>();  // ensure Pass 1 VEC writes visible

    LocalTensor<float> squareLocal;
    squareLocal.SetAddr(squareAddr);
    LocalTensor<float> reduceResult;
    reduceResult.SetAddr(reduceTmpAddr);
    LocalTensor<float> workBuf;
    workBuf.SetAddr(reduceTmpAddr + 8);

    // Pad 区域填 0（对 ReduceSum 中性）
    if (KAlign > K) {
        Duplicate(squareLocal[K], 0.0f, KAlign - K);
    }

    ReduceSum(reduceResult, squareLocal, workBuf, KAlign);  // [来源: add_rms_norm/add_rms_norm_apt.cpp:ReduceSum]
    float sumX2 = reduceResult.GetValue(0);
    float meanX2 = sumX2 * avgFactor;
    float rms = sqrtf(meanX2 + epsilon);
    float rsqrtVal = 1.0f / rms;  // [来源: add_rms_norm/add_rms_norm_apt.cpp:scalar_rsqrt]

    PipeBarrier<PIPE_ALL>();  // ensure ReduceSum complete before Pass 3

    // ---- Pass 3: normalize + apply gamma ----
    sreg = KAlign;
    __VEC_SCOPE__ {
        RegTensor<float> vregFp32;
        RegTensor<float> vregGamma;
        RegTensor<float> vregNorm;
        MaskReg mask;

        for (uint16_t i = 0; i < loopNum; i++) {
            mask = UpdateMask<float>(sreg);

            DataCopy(vregFp32, fp32Addr + i * VL);
            Muls(vregNorm, vregFp32, rsqrtVal, mask);
            DataCopy(vregGamma, gammaFp32Addr + i * VL);
            Mul(vregNorm, vregNorm, vregGamma, mask);
            DataCopy(normAddr + i * VL, vregNorm, mask);

            sreg -= VL;
        }
    }
}
```

### 12.4 Compute -- MxQuantize

MX FP8 E4M3 量化：对 RmsNorm 输出按 32 元素 block 进行动态量化。在 Compute 方法内紧接 ComputeRmsNorm 之后调用。输出写入从 yOutQue_ 和 scaleOutQue_ AllocTensor'd 的 buffer。

```cpp
// 在 Compute 方法中（紧接 ComputeRmsNorm 之后）：
__ubuf__ uint8_t* yAddr = yLocal.GetPhyAddr();      // yLocal = yOutQue_.AllocTensor<uint8_t>()
__ubuf__ float* scaleAddr = scaleLocal.GetPhyAddr(); // scaleLocal = scaleOutQue_.AllocTensor<float>()

ComputeMxQuantize(normAddr, yAddr, scaleAddr, reduceTmpAddr, K_, numBlocks_);
```

**ComputeMxQuantize 内部实现**：

```cpp
__aicore__ inline void ComputeMxQuantize(
    __ubuf__ float* normAddr,
    __ubuf__ uint8_t* yAddr,
    __ubuf__ float* scaleAddr,
    __ubuf__ float* reduceTmpAddr,
    uint32_t K, uint32_t numBlocks)
{
    constexpr float FP8_E4M3_MAX = 448.0f;  // [来源: operator_cards/dynamic_mx_quant § FP8规格]
    constexpr float INV_FP8_MAX = 1.0f / 448.0f;
    constexpr uint32_t BLOCK_SIZE = 32;  // [来源: operator_cards/dynamic_mx_quant § 量化算法]

    for (uint32_t blk = 0; blk < numBlocks; blk++) {
        uint32_t offset = blk * BLOCK_SIZE;
        uint32_t actualCount = (blk == numBlocks - 1) ? (K - offset) : BLOCK_SIZE;
        uint32_t countAlign = (actualCount + 7) / 8 * 8;

        // --- Abs + ReduceMax for amax ---
        __VEC_SCOPE__ {
            constexpr uint32_t VL = VECTOR_REG_WIDTH / sizeof(float);
            uint16_t loopNum = (countAlign + VL - 1) / VL;
            uint32_t sreg = countAlign;

            RegTensor<float> vregIn, vregAbs;
            MaskReg mask;

            for (uint16_t i = 0; i < loopNum; i++) {
                mask = UpdateMask<float>(sreg);
                DataCopy(vregIn, normAddr + offset + i * VL);
                Abs(vregAbs, vregIn, mask);
                DataCopy(reduceTmpAddr + i * VL, vregAbs, mask);
                sreg -= VL;
            }
        }

        // ReduceMax (outside __VEC_SCOPE__)
        LocalTensor<float> absLocal;
        absLocal.SetAddr(reduceTmpAddr);
        if (countAlign > actualCount) {
            Duplicate(absLocal[actualCount], 0.0f, countAlign - actualCount);
        }

        LocalTensor<float> maxResult;
        maxResult.SetAddr(reduceTmpAddr + countAlign);
        LocalTensor<float> workBuf;
        workBuf.SetAddr(reduceTmpAddr + countAlign + 8);

        ReduceMax(maxResult, absLocal, workBuf, countAlign);  // [来源: operator_cards/dynamic_mx_quant § 量化算法]
        float amax = maxResult.GetValue(0);

        // scale = amax / fp8_e4m3_max, clamp to avoid division by zero
        float blockScale = (amax < 1e-12f) ? 1e-12f : amax;
        blockScale = blockScale * INV_FP8_MAX;
        float invScale = 1.0f / blockScale;  // [来源: AI 推荐] 预计算 invScale 避免每元素除法
        scaleAddr[blk] = blockScale;

        // --- Scale and Cast to FP8 E4M3 ---
        __VEC_SCOPE__ {
            constexpr uint32_t VL = VECTOR_REG_WIDTH / sizeof(float);
            uint16_t loopNum = (countAlign + VL - 1) / VL;
            uint32_t sreg = countAlign;

            RegTensor<float> vregIn, vregScaled;
            RegTensor<uint8_t> vregFp8;
            MaskReg mask;

            for (uint16_t i = 0; i < loopNum; i++) {
                mask = UpdateMask<float>(sreg);
                DataCopy(vregIn, normAddr + offset + i * VL);
                Muls(vregScaled, vregIn, invScale, mask);
                Mins(vregScaled, vregScaled, FP8_E4M3_MAX, mask);
                Maxs(vregScaled, vregScaled, -FP8_E4M3_MAX, mask);
                Cast<uint8_t, float, CAST_FP8_E4M3>(vregFp8, vregScaled, mask);  // [来源: pitfalls_950_regbase § P003]
                DataCopy<uint8_t, StoreDist::DIST_PACK_B32>(yAddr + offset + i * VL, vregFp8, mask);
                sreg -= VL;
            }
        }
    }
}
```

### 12.5 CopyOut Implementation

```cpp
__aicore__ inline void RmsNormDynamicMxQuant::CopyOut(uint32_t rowIdx) {
    // 1. DeQue：从 VECOUT 队列取已计算好的数据（隐式等待 VEC 完成）
    LocalTensor<uint8_t> yLocal = yOutQue_.DeQue<uint8_t>();
    LocalTensor<float> scaleLocal = scaleOutQue_.DeQue<float>();

    // 2. DataCopy：UB -> GM
    DataCopy(outputGM_[rowIdx * K_], yLocal, KAlign_);
    DataCopy(scaleOutGM_[rowIdx * numBlocks_], scaleLocal, numBlocks_);

    // 3. FreeTensor：释放 slot，允许下一行 Compute 的 AllocTensor 复用
    yOutQue_.FreeTensor(yLocal);
    scaleOutQue_.FreeTensor(scaleLocal);
}
```

### 12.6 VF Function Design

计算逻辑封装为独立的 `__aicore__` 函数，接受 `__ubuf__` 指针参数，内部使用 __VEC_SCOPE__ + RegTensor + MicroAPI 进行向量计算。

**ComputeGammaCast**（Init 时调用一次）：

```cpp
__aicore__ inline void ComputeGammaCast(
    __ubuf__ bfloat16_t* gammaAddr,
    __ubuf__ float* gammaFp32Addr,
    uint32_t KAlign);
```

- 单个 __VEC_SCOPE__ block：LoadDist unpack bf16 -> Cast fp32 -> Store fp32
- 在 Init 中调用一次，结果常驻 gammaFp32Buf_

**ComputeRmsNorm**：

```cpp
__aicore__ inline void ComputeRmsNorm(
    __ubuf__ bfloat16_t* inAddr,       // 来自 inQue_.DeQue() 的输入
    __ubuf__ float* fp32Addr,          // fp32Buf_ 中间 buffer
    __ubuf__ float* gammaFp32Addr,     // gammaFp32Buf_（Init 时已 cast）
    __ubuf__ float* squareAddr,        // squareBuf_ 中间 buffer
    __ubuf__ float* normAddr,          // normBuf_ 输出
    __ubuf__ float* reduceTmpAddr,     // reduceTmpBuf_ workspace
    uint32_t K, uint32_t KAlign, float epsilon, float avgFactor);
```

- 3 个 pass：(1) __VEC_SCOPE__ cast+square [来源: knowledge_cards_memory_management_950_regbase § ELU示例], (2) ReduceSum+scalar rsqrt [来源: add_rms_norm/add_rms_norm_apt.cpp:scalar_rsqrt], (3) __VEC_SCOPE__ normalize+gamma
- Pass 之间用 PipeBarrier<PIPE_ALL>() 隔离
- 参数全部是 __ubuf__ 指针，由 Compute 方法从 TQue/TBuf 获取后传入

**ComputeMxQuantize**：

```cpp
__aicore__ inline void ComputeMxQuantize(
    __ubuf__ float* normAddr,          // normBuf_（RmsNorm 输出）
    __ubuf__ uint8_t* yAddr,           // 来自 yOutQue_.AllocTensor() 的输出
    __ubuf__ float* scaleAddr,         // 来自 scaleOutQue_.AllocTensor() 的输出
    __ubuf__ float* reduceTmpAddr,     // reduceTmpBuf_ workspace
    uint32_t K, uint32_t numBlocks);
```

- 外层按 32 元素 block 循环 [来源: operator_cards/dynamic_mx_quant § 量化算法]
- 每个 block：__VEC_SCOPE__ abs -> ReduceMax [来源: operator_cards/dynamic_mx_quant § 量化算法] -> __VEC_SCOPE__ scale+cast [来源: pitfalls_950_regbase § P003]
- 输出直接写入 TQue AllocTensor'd buffer 的物理地址

### 12.7 Boundary Conditions

| 条件 | 处理方式 | 代码位置 |
|------|---------|---------|
| K 不是 8 对齐 | KAlign = ceil(K/8)*8，ReduceSum 前 pad 0.0f | Tiling + ComputeRmsNorm |
| K 不是 32 的倍数 | 最后一个 MX block 处理 K%32 元素，countAlign 对齐到 8，pad 0.0f | ComputeMxQuantize |
| amax = 0（全零 block） | clamp amax >= 1e-12，避免 scale=0 导致 division by zero | ComputeMxQuantize |
| M < 64 | blockDim = M，部分核 coreRows=0 直接 return | Init |
| 尾核行数不同 | lastBlockFactor = M - (blockDim-1)*blockFactor | Tiling |
| K 超出 UB 容量 (K > ~9000) | 需要 Split 模式（多遍遍历），当前设计不覆盖 | Tiling 阶段检查，报错 |
| DataCopy 32B 对齐 | bf16 输入使用 DataCopyPad 自动处理；uint8 输出 K bytes 不足 32B 时用 DataCopyPad | CopyIn/CopyOut |
| ReduceMax work buffer | 至少 countAlign*4 bytes，countAlign >= 8 | ComputeMxQuantize |
| fp8_e4m3 溢出 | Mins/Maxs clamp 到 [-448, 448] 后再 Cast | ComputeMxQuantize |
