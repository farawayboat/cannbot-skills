# Per-Channel 两种实现路径与 baseN × baseLen 二维 UB tile

> 适用范围：arch35 / ascend950 上 quant 类算子的 per-channel 量化场景。
> 实战来源：`operators/fake_quant_affine_cachemask/`（PER_MODE=1 transpose-perchannel + PER_MODE=2 native-perchannel 共存）。

---

## 1. 两种 per-channel 路径

quant 算子的 per-channel 量化在工程上有两条路径，**适用场景不同，可共存于同一算子**：

| 路径 | 别名 | axis 处理方 | kernel 视图 | scale/zp 形态 |
|---|---|---|---|---|
| **A. Transpose-PerChannel** | TPC | aclnn L2 `Transpose` 把 axis 移到 dim 0 | `[axisDim, tailNum]` | 长度 `axisDim` 向量；每行共享一对标量 |
| **B. Native-PerChannel** | PC | kernel/tiling 自己处理 | `[headNum, tailDim]`（高维合轴） | 长度 `tailDim` 向量；尾轴量化 |

### 1.1 何时选哪个

| 场景 | 路径 |
|---|---|
| axis 是任意维度（含中间维）、L2 接口已实现 Transpose | A (TPC) |
| axis = 尾轴（`-1` 或 `rank-1`）、追求最小内存搬运 / 不希望 L2 转置开销 | B (PC) |
| 同一算子需同时覆盖两种 | 共存，按 attr `axis` + `scale.numel()` 在 Tiling 内决策 |

### 1.2 决策示例（Tiling 内自动选 perMode）

```
if (scale.numel() == 1)            → PER_MODE = 0  (PerTensor)
elif (axis ∈ {-1, rank-1})         → PER_MODE = 2  (Native PerChannel)
else                                → PER_MODE = 1  (Transpose PerChannel)
```

### 1.3 计算模式对比

#### A. Transpose-PerChannel（kernel 视为 `[axisDim, tailNum]`）

```
// 切核：按 axisDim 切
for r in axisRows:                        // 每核负责的 axis 行
    scaleScalar = sLocal.GetValue(r)      // 退化为标量
    zpScalar    = zLocal.GetValue(r)
    for tile in tailNum / tileLength:
        VF { Muls(F, X, 1/scaleScalar); Adds(F, F, zpScalar); ... }
```

- VF 内 `Muls/Adds` 用立即数；**复用 per-tensor 标量 VF 路径**
- 切核：单维（axisDim 方向），最小粒度 1 行
- 局限：`axisDim < coreNum` 时尾核空转

#### B. Native-PerChannel（kernel 视为 `[headNum, tailDim]`，二维 UB tile）

```
// 切核：按 headNum 切；UB 按 baseN × baseLen 切
for nBlk in headRowsThisCore / baseN:          // 外层：行块
    for lenBlk in tailDim / baseLen:           // 中层：尾轴段
        CopyInScale(baseLen, lenBlk * baseLen) // 这一段 scale/zp，DB
        CopyInZp   (baseLen, lenBlk * baseLen)
        for n in baseN:                        // 内层：子行
            CopyInX (baseLen, ...)
            Compute (baseLen, sLocal, zLocal)  // VF 全向量
            CopyOutY(baseLen, ...)
```

- VF 内 scale/zp 按 VL 偏移逐 RegTensor 加载（向量），`Mul(vregF, vregX, vregInvS)` / `Add` / `Sub` 全向量
- **scale/zp 不常驻完整 tailDim**，按 baseLen 段加载并跨 baseN 行复用
- 跨 baseN 行的多次 x 块共用同一份 scale/zp UB

---

## 2. baseN × baseLen 二维 UB tile（Native-PerChannel 专用）

### 2.1 概念

把 UB tile 从一维 `tileLength` 扩展到二维：

- `baseN`：UB 块在 **head 方向**的行数（一次搬入多行 x/y/mask）
- `baseLen`：UB 块在 **tail 方向**的段宽（按 VL/cacheLine 对齐）

一次进入 Compute 前 UB 中存：
- `x[baseN, baseLen]`（DB）
- `y[baseN, baseLen]`（DB，输出）
- `mask[baseN, baseLen]`（DB，输出，dtype=uint8）
- `scale[baseLen]`（DB，行无关）
- `zp[baseLen]`（DB，行无关）

### 2.2 字节模型（必须分"行相关 / 行无关"两段）

| 段 | 字节 | 备注 |
|---|---|---|
| 行相关 (per baseN × baseLen) | `(sizeof(T_x) + sizeof(T_y) + sizeof(uint8)) × DB` | 与 baseN 成正比 |
| 行无关 (per baseLen) | `(sizeof(T_s) + sizeof(T_zp)) × DB` | 与 baseN **无关** |
| 固定开销 | `RESERVED_UB`（stack/event/SPR） | 1024 字节左右 |

### 2.3 二路决策（仿 `quantize.cpp::CalcPerChannelUBFactor`）

```cpp
// 步骤 1：先按 baseN=1 求 maxBase（单行能放下的 baseLen 上限）
//   bytesPerLen_单行 = (sizeof(T_x)+sizeof(T_y)+sizeof(uint8))*DB + (sizeof(T_s)+sizeof(T_zp))*DB
maxBase   = floor_align((ubSize - reservedUB) / bytesPerLen_单行, VL)

// 步骤 2：blockBase = tailDim 方向的工作宽度（VL 上对齐）
blockBase = ceil_align(tailDim, VL)

if (blockBase <= maxBase / 2) {
    // 多行模式：tailDim 不大，能放下 ≥2 行
    baseLen = blockBase;                                          // baseLen 等于完整 tailDim 段宽
    scaleZpBytes = bytesScalePerLen * baseLen;                    // 行无关常驻
    leftBytes    = (ubSize - reservedUB) - scaleZpBytes;
    maxN         = leftBytes / (bytesPerNRow * baseLen);          // 一个 UB 能装几行
    baseN        = min(maxN, blockInnerSize);                     // 行数上限
} else {
    // 单行模式：tailDim 太大，单行也要切段
    baseN   = 1;
    baseLen = min(blockBase, maxBase);
}
```

### 2.4 写进 TilingData

```cpp
struct XxxQuantTilingData {
    // ... 通用字段 totalNum / blockFactor / quantMin / quantMax / axis ...
    int64_t headNum  = 0;   // PER_MODE=2: 高维合轴后的 head 行数
    int64_t tailDim  = 0;   // PER_MODE=2: 尾轴长度 = scale.numel()
    int64_t baseN    = 1;   // PER_MODE=2: 一次搬运的 head 行数；其它路径置 1 占位
    int64_t baseLen  = 0;   // PER_MODE=2: tailDim 方向段宽（VL 对齐）；其它路径置 0
};
```

### 2.5 Kernel UB 初始化模板

```cpp
__aicore__ inline void Init(...) {
    // 行相关 DB
    pipe_.InitBuffer(inQueueX_,    BUF_NUM, baseN_ * baseLen_ * sizeof(T));
    pipe_.InitBuffer(outQueueY_,   BUF_NUM, baseN_ * baseLen_ * sizeof(T));
    pipe_.InitBuffer(outQueueMask_, BUF_NUM, baseN_ * baseLen_ * sizeof(uint8_t));

    // 行无关 DB（每个 lenBlk 加载一次，baseN 行共用）
    pipe_.InitBuffer(inQueueScale_, BUF_NUM, baseLen_ * sizeof(T));
    pipe_.InitBuffer(inQueueZp_,    BUF_NUM, baseLen_ * sizeof(ZpT));
}
```

### 2.6 Compute 主循环骨架

```cpp
void Process() {
    int64_t nBlockNum  = CeilDiv(headRowsThisCore_, baseN_);
    int64_t lenLoopNum = tailDim_ / baseLen_;
    int64_t lenTail    = tailDim_ % baseLen_;

    for (int64_t nb = 0; nb < nBlockNum; ++nb) {
        int64_t rowsThisBlk = (nb == nBlockNum - 1) ? headRowsTail_ : baseN_;
        int64_t baseRow     = headRowOffset_ + nb * baseN_;

        // 中层：尾轴段；scale/zp 在这一层加载，跨 baseN 行复用
        ProcessSegment(rowsThisBlk, baseRow, /*lenIdx=*/0, lenLoopNum, lenTail);
    }
}

void ProcessSegment(int64_t rows, int64_t baseRow, ...) {
    for (int64_t li = 0; li < lenLoopNum; ++li) {
        int64_t tailOffset = li * baseLen_;
        CopyInScale(baseLen_, tailOffset);   // DB
        CopyInZp   (baseLen_, tailOffset);   // DB
        auto sLocal = inQueueScale_.DeQue<T>();
        auto zLocal = inQueueZp_.DeQue<ZpT>();

        for (int64_t n = 0; n < rows; ++n) {  // 内层：逐子行
            int64_t xElemOff = (baseRow + n) * tailDim_ + tailOffset;
            CopyInX(baseLen_, xElemOff);
            Compute(baseLen_, sLocal, zLocal);
            CopyOut(baseLen_, xElemOff);
        }

        inQueueScale_.FreeTensor(sLocal);
        inQueueZp_.FreeTensor(zLocal);
    }
    if (lenTail > 0) { /* 同上但用 lenTail */ }
}
```

### 2.7 VF Compute 内 scale/zp 加载（向量）

scale/zp 已经在 UB（`sLocal`/`zLocal`），VF 内按 VL 偏移加载到 RegTensor：

```cpp
__local_mem__ T*   sAddr = (__local_mem__ T*)sLocal.GetPhyAddr();
__local_mem__ ZpT* zAddr = (__local_mem__ ZpT*)zLocal.GetPhyAddr();

for (uint16_t i = 0; i < vfLoopNum; ++i) {
    mask = UpdateMask<float>(count);
    DataCopy<T, ...>(vregS, sAddr + i * VL);    // scale 段
    DataCopy<ZpT, ...>(vregZ_raw, zAddr + i * VL);
    // Cast 到 fp32（按 T_s / T_zp dtype 分支）
    // 主路径：Div(F, X, S) → Add(F, F, Z) → round → mask → Maxs/Mins → Sub(F, F, Z) → Mul(Y, F, S)
}
```

**注意**：tile 边界 `sAddr / zAddr` 由 `ProcessSegment` 内**已经把 tailOffset 加好**，VF 内只按 `i * VL` 推进。

---

## 3. 反模式

| ❌ 反模式 | ✅ 正确做法 |
|---|---|
| Native-PerChannel 一次性把完整 `[tailDim]` scale/zp 装进 UB 并设硬限 `tailDim ≤ tileLength` | baseN × baseLen 二维 tile，scale/zp 按 baseLen 段加载 |
| baseLen / baseN 写死 magic | 字节模型 + 二路决策动态求 |
| 行无关字节按 `× baseN` 计入 → maxN 算错 | scale/zp 单独计入"行无关常驻"段 |
| Native-PerChannel 也走 axis 任意维 | Tiling 决策时只在 axis = 尾轴 时选 PER_MODE=2；其它走 TPC |
| 同算子两种 per-channel 共用一个模板类 | 拆两个模板 + 各自 TilingKey，避免 if 分支膨胀 |
| 跨 baseN 行重复加载 scale/zp | scale/zp 在 lenBlk 层加载一次，内层 baseN 子行共用 |

---

## 4. 与单层 tileLength（per-tensor）的关系

| 模式 | UB 切分 | scale/zp 形态 | Tiling 字段 |
|---|---|---|---|
| per-tensor | 一维 `tileLength` | 标量（host 端 cache 成 fp32） | `tileLength` |
| transpose-perchannel | 一维 `tileLength`，外层换 scale/zp 标量 | 标量（每 axis 行 GetValue） | `tileLength` |
| native-perchannel | **二维 `baseN × baseLen`** | 向量段加载 | `baseN`、`baseLen`、`tailDim`、`headNum` |

不同 perMode 复用同一 TilingData 结构体，未用字段置 0/1 占位即可。

---

## 5. 现网参考

| 套路 | 参考 |
|---|---|
| Native-PerChannel 二维 UB tile（kernel） | `ops-nn/quant/quantize/op_kernel/arch35/quantize_per_channel_regbase.h` |
| baseN × baseLen 二路决策（host） | `ops-nn/quant/quantize/op_host/arch35/quantize_tiling_arch35.cpp::CalcPerChannelUBFactor / CalcPerChannelMaxN / CalcMaxBaseLen` |
| 两种 per-channel 共存的算子 | `operators/fake_quant_affine_cachemask/`：`_per_channel_regbase.h` (Native) + `_transpose_perchannel_regbase.h` (TPC) |
