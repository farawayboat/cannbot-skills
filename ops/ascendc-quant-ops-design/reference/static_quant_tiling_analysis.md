# 静态量化三类模板：Tiling 切分逻辑分析

> 适用范围：外部输入 scale/zero_points 的量化（静态量化）。参考实现：`ops-nn/quant/quantize/op_host/arch35/quantize_tiling_arch35.cpp`。
>
> **不含** transpose-perchannel（该路径在 L2 前置 Transpose，kernel 视图退化为标量逐行处理，独立处理见 [per_channel_two_modes.md](per_channel_two_modes.md)）。

---

## 1. 三类场景定义

| 场景 | scale 外部输入形状 | axis 位置 | 合轴后 x 形状 | scale 访问粒度 |
|---|---|---|---|---|
| **per-tensor** | `[1]` | 无（全局） | `(1, N)` — 全轴合一 | 单个标量，host 端缓存 |
| **per-channel** | `[n]`，n = `x.shape[-1]` | 尾轴 `axis == rank-1` | `(M, N)` — 非尾轴合为 M | 向量，按 `baseLen` 段加载 |
| **per-head** | `[m]`，m = `x.shape[axis]`，axis ≠ 尾轴 | 中间轴 | `(B, M, N)` — axis 前合为 B，axis 本身为 M，axis 后合为 N | 向量，按 B×M 行索引 |

### 1.1 场景判断（SelectMode）

```cpp
int64_t eleDim = (scalesDimNum == 1) ? scale.shape[0] : scale.shape[axis];

if (eleDim == 1)                  → TPL_PER_TENSOR
else if (axis == xDimNum - 1)     → TPL_PER_CHANNEL
else                              → TPL_PER_HEAD
```

---

## 2. 合轴规则（MergeInputShape）

三类场景的合轴是后续切分的基础，统一在 `MergeInputShape` 中完成：

```
per-tensor:
    shape (d0, d1, ..., dk) → (1, d0×d1×...×dk)
    // 全轴合成 N，0 轴置 1

per-channel:
    shape (..., dLast) → (d0×...×d(k-1), dLast)
    //  非尾轴合成 M，尾轴保留 N = x.shape[-1]

per-head:
    shape (d0, ..., d(axis-1), d(axis), d(axis+1), ...) →
        (d0×...×d(axis-1), d(axis), d(axis+1)×...×dLast)
    //  axis 前合成 B，axis 本身为 M，axis 后合成 N
```

---

## 3. 多核切分（Block 切分）

### 3.1 per-tensor

切 dim1（N 轴），以 cacheLine 为最小粒度：

```
cacheLineNum = CeilDiv(N, cacheLine / dtypeSize)
actCoreNum   = GetCoreNum(cacheLineNum, coreNum)   // 使核利用率最高的核数
blockAxis    = 1                                    // 固定切尾轴
blockFactor  = CeilDiv(cacheLineNum, actCoreNum) × (cacheLine / dtypeSize)
blockTailFactor = N - blockFactor × (actCoreNum - 1)
```

### 3.2 per-channel

可切 dim0（M，行轴）或 dim1（N，列轴），取活跃核数更多的一侧：

```
actCoreNum0 = GetCoreNum(M, coreNum)               // 切行：按行分核
actCoreNum1 = GetCoreNum(cacheLineNum_N, coreNum)  // 切列：按 cacheLine 分核

if (actCoreNum0 >= actCoreNum1):
    blockAxis = 0  // 切行，blockFactor = CeilDiv(M, actCoreNum)
else:
    blockAxis = 1  // 切列，同 per-tensor cacheLine 粒度

// 特殊：N < 32（LAST_DIM_NUM）且 blockAxis==0 → 退化 NDDMA 模式（无 cacheLine 对齐）
```

### 3.3 per-head

三路竞争，取活跃核数最多者作为 blockAxis：

```
usedCore0 = GetCoreNum(B, coreNum)
              // 切 dim0（B 轴），每核负责若干 B

usedCore1 = GetCoreNumDoubleCut(B, M, coreNum)
              // 双轴：先按 B 分 batch，再切 M 轴
              // blockUnion = coreNum / B；blockFactor = CeilDiv(M, blockUnion)

usedCore2 = GetCoreNumDoubleCut(B×M, cacheLineNum_N, coreNum)
              // 双轴：先按 B×M 分，再切 N 的 cacheLine
              // 仅在 N > 32（BLOCK_SIZE）时参与竞争

blockAxis = argmax(usedCore0, usedCore1, usedCore2)
```

`blockUnion` 字段：记录有多少个核联合负责同一 B 或 B×M 单元（per-tensor/per-channel 中置 1）。

---

## 4. UB 切分（ubAxis / baseN / baseLen）

### 4.1 通用前置：maxBase 计算

```
bytesPerElem（按场景）:
    per-tensor  : (xBytes + yBytes) × BUFF_NUM
    per-channel : (xBytes + yBytes + scaleBytes + zpBytes) × BUFF_NUM
    per-head    : (xBytes + yBytes + scaleBytes + zpBytes) × BUFF_NUM

maxBase = FloorAlign((ubSize - reservedUB) / bytesPerElem, cacheLineNum)
          // cacheLineNum = cacheLine / dtypeSize，以 cacheLine 向下对齐
```

### 4.2 per-tensor

固定单行单段：

```
ubAxis  = 1
baseN   = 1
baseLen = min(CeilAlign(blockFactor, cacheLineNum), maxBase)
```

### 4.3 per-channel

`blockBase` 是列方向的工作宽度：

```
blockBase = (blockAxis == 0) ? N : blockFactor
blockBase = CeilAlign(blockBase, cacheLineNum)

if (blockBase <= maxBase / 2):   // 一次能放 ≥2 行
    maxN    = CalcPerChannelMaxN(ubSize, blockBase)   // 剩余 UB 能多装几行
    ubAxis  = 0
    baseN   = min(maxN, blockInnerSize)               // 本核块内的行数
    baseLen = blockBase                               // 整行宽度

else:                            // 列太宽，单行也要切段
    ubAxis  = 1
    baseN   = 1
    baseLen = min(blockBase, maxBase)
```

NDDMA 分支（N < 32 且 blockAxis==0）：逻辑相同但 baseLen 无 cacheLine 对齐。

### 4.4 per-head

三级递降，由 blockAxis 和各维度大小共同决定：

```
shape2 = CeilAlign(N, cacheLineNum)   // N 方向对齐后大小

─── blockAxis == 0（切 B 轴）───
    if (M × shape2 ≤ maxBase):
        ubAxis=0, baseN=M, baseLen=shape2      // 一次装整个 [M, N]
    elif (shape2 ≤ maxBase):
        ubAxis=1, baseN=maxBase/shape2, baseLen=shape2  // 按行切 M
    else:
        ubAxis=2, baseN=1, baseLen=maxBase     // 按列切 N

─── blockAxis == 1（切 M 轴）───
    if (shape2 ≤ maxBase):
        ubAxis=1, baseN=min(blockFactor, maxBase/shape2), baseLen=shape2
    else:
        ubAxis=2, baseN=1, baseLen=maxBase

─── blockAxis == 2（切 N 轴）───
    ubAxis=2, baseN=1, baseLen=min(CeilAlign(blockFactor, cacheLineNum), maxBase)
```

---

## 5. TilingData 字段总结

```cpp
struct QuantizeTilingData {
    int64_t numCore;          // 实际活跃核数
    int64_t blockAxis;        // 多核切分轴（0/1/2）
    int64_t blockFactor;      // 非尾核的块大小
    int64_t blockTailFactor;  // 尾核的块大小（=blockFactor 时说明整除）
    int64_t blockUnion;       // per-head 专用：联合处理同一 B 的核数；其他路径=1
    int64_t ubAxis;           // UB 切分轴（0/1/2）
    int64_t baseN;            // UB 块行数
    int64_t baseLen;          // UB 块列宽（cacheLine 对齐）
    int64_t axis;             // 原始 axis 属性（per-tensor 不使用但保留占位）
    int64_t dim0;             // 合轴后 shape[0]（B 或 M 或 1）
    int64_t dim1;             // 合轴后 shape[1]（M 或 N）
    int64_t dim2;             // 合轴后 shape[2]（N，仅 per-head 有效）
    int64_t hasZeroPoint;     // 是否有 zero_point 输入
};
```

约定：
- `dim2` 在 per-tensor / per-channel 中由 kernel 侧忽略（值为合轴后 shape，不影响逻辑）
- `scale` / `zp` 标量值**不进** TilingData，kernel 从 GM 输入队列取

---

## 6. 完整 Tiling 计算流（伪代码）

```
DoTiling():
    1. GetCompileInfo()         → coreNum, ubSize
    2. GetOpParam()             → xShape, scalesShape, axis
    3. CheckDtype/Attrs/Shape() → 合法性验证 + axis 负数归一化
    4. SelectMode()             → mode = {PER_TENSOR, PER_CHANNEL, PER_HEAD}
    5. MergeInputShape()        → xShape 变为 2D 或 3D
    6. CalcTiling():
        per-tensor:
            cacheLineNum = CeilDiv(N, cacheLine/dtypeSize)
            actCoreNum   = GetCoreNum(cacheLineNum, coreNum)
            blockAxis=1, blockFactor=..., blockTailFactor=...
            ubAxis=1, baseN=1, baseLen=min(blockFactor_aligned, maxBase)

        per-channel:
            比较 actCoreNum0 vs actCoreNum1
            选 blockAxis ∈ {0, 1}
            CalcPerChannelBlockFactor(...)
            if (N < 32 && blockAxis==0): mode = PER_CHANNEL_NDDMA
            CalcPerChannel[Nddma]UBFactor(...)   → ubAxis, baseN, baseLen

        per-head:
            比较 usedCore0 vs usedCore1 vs usedCore2
            选 blockAxis ∈ {0, 1, 2}
            CalcPerHeadBlockFactor(...)           → blockFactor, blockTailFactor, blockUnion
            CalcPerHeadUBFactor(...)              → ubAxis, baseN, baseLen

    7. CalcTilingKey()          → key = f(mode, zpDtype, divMode, roundMode, sqrtMode)
    8. WriteTilingData()        → 填充 TilingData 结构体
    9. SetWorkspace(32MB)       → 同步用
```

---

## 7. 三类场景的本质差异速查

| 维度 | per-tensor | per-channel | per-head |
|---|---|---|---|
| **合轴后维数** | 2D `(1, N)` | 2D `(M, N)` | 3D `(B, M, N)` |
| **scale 访问** | 标量，host 端 cache | 向量，按 `baseLen` 段加载 | 向量，按行索引 `scale[m]` |
| **blockAxis** | 固定 dim1 | dim0 或 dim1 二选一 | dim0/dim1/dim2 三路竞争 |
| **blockUnion** | 1（不用） | 1（不用） | ≥1，多核联合负责同一 B |
| **UB tile 形状** | `1 × baseLen` 一维 | `baseN × baseLen` 二维 | 三级退化（整块/整行/部分列） |
| **NDDMA 分支** | 无 | N < 32 且切行时触发 | 无 |
| **特殊限制** | 无 | scale 尾轴对齐问题 | N ≤ 32 时 dim2 不参与竞争 |

---

## 8. 参考来源

| 函数 | 文件 |
|---|---|
| `SelectMode` / `MergeInputShape` | `quantize_tiling_arch35.cpp:290-357` |
| `CalcPerTensorBlockFactor/UBFactor` | `quantize_tiling_arch35.cpp:411-490` |
| `CalcPerChannelBlockFactor/UBFactor` | `quantize_tiling_arch35.cpp:422-537` |
| `CalcPerHeadBlockFactor/UBFactor` | `quantize_tiling_arch35.cpp:540-603` |
| `CalcTiling`（三路入口） | `quantize_tiling_arch35.cpp:616-678` |
| `WriteTilingData` | `quantize_tiling_arch35.cpp:703-727` |

---

## 9. Tiling 函数拆分模式（来自 fake_quant_affine_cachemask 实战）

> 单函数 Tiling 入口随着多模式（PT/PC/PH）和多 dtype 扩展会膨胀到 400+ 行，难以单独测试各分支。quantize 的做法是类封装，但也可以用**纯函数 + TilingResult 中间结构体**达到同等效果（无需改继承关系）。

### 9.1 TilingResult 中间结构体

将各分支的计算结果统一收到一个 struct，避免各分支分别手写 15+ 个 `tiling->xxx = ...` 且容易遗漏字段：

```cpp
struct TilingResult {
    // 核切分
    int64_t blockFactor     = 0;
    int64_t blockTailFactor = 0;
    int64_t blockAxis       = 0;
    int64_t blockUnion      = 1;
    int64_t numCore         = 0;
    // UB 切分
    int64_t ubAxis          = 0;
    int64_t baseN           = 1;
    int64_t baseLen         = 0;
    int64_t tileLength      = 0;   // per-tensor 专用，兼容旧 kernel
    // 合轴后形状
    int64_t dim0 = 1, dim1 = 0, dim2 = 0;
    // 旧字段兼容（渐进迁移期间 kernel 仍在读）
    int64_t axisDim = 0, tailNum = 0, headNum = 0, tailDim = 0, scaleLen = 0;
};
```

### 9.2 函数拆分结构

```
FakeQuantAffineCachemaskTilingFunc()  // ~90 行，只做串联
│
├── SelectMode()         // 6 行：scaleNumel/axisVal → perMode
├── CalcPTTiling()       // ~40 行：PT 分核 + UB → TilingResult
├── CalcPCTiling()       // ~90 行：PC 双轴 + UB → TilingResult
├── CalcPHTiling()       // ~120 行：PH 三轴 + UB → TilingResult
└── WriteTilingData()    // ~25 行：TilingResult → TilingData struct
```

原则：
- 每个 `CalcXXTiling` 函数只输入**值参数**（shape 数值、dtype、coreNum、ubSize），输出 `TilingResult`，无副作用
- `WriteTilingData` 是唯一写 `tiling->` 的地方，集中保证字段不遗漏
- 入口函数的职责：读 context → SelectMode → dispatch → WriteTilingData → SetTilingKey

### 9.3 per-head 合轴时 gert::StorageShape 的正确传参方式

`CalcPHTiling` 需要按轴访问 x 的各维度。`gert::StorageShape` 没有 `GetDim` 方法，`GetDim` 在其内部的 `gert::Shape` 上。正确写法是传 `gert::StorageShape*` 然后在内部 `->GetStorageShape().GetDim(d)`：

```cpp
// ✅ 正确
static ge::graphStatus CalcPHTiling(
    gert::TilingContext* context,
    const gert::StorageShape* xShapeArg,   // 从 context->GetInputShape() 得到
    int64_t xRank, int64_t axisVal, ...)
{
    dim0 *= xShapeArg->GetStorageShape().GetDim(d);
    ...
}

// ❌ 错误：const gert::StorageShape& 无法从 GetStorageShape() 的返回值初始化
static ge::graphStatus CalcPHTiling(const gert::StorageShape& xShape, ...) { ... }
```

---

## 10. per-tensor 的 blockAxis / ubAxis 约定

per-tensor 切的是拉平后的 N 轴（dim1），规范值：

```
blockAxis = 1   // 切 dim1（N 轴）
ubAxis    = 1   // UB tile 沿 dim1 方向
```

早期实现中误用 `blockAxis=0, ubAxis=0`。PT kernel 本身不读这两个字段（只读 blockFactor/tileLength），所以功能正确，但与 quantize 规范不符，在未来 kernel 演进时若开始读 blockAxis 会误判。新实现时务必用 1/1。
