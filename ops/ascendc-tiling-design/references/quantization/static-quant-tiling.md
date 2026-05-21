# 静态量化 Tiling 切分逻辑总结（arch35）

> **范围**：外部输入 `scale` / `zero_point` 的量化（real-quant + fake-quant），含 per-tensor (PT) / per-channel (PC) / per-channel-NDDMA (PC_NDDMA) / per-head (PH) **四类模板**。
>
> **粒度路由**：scale.numel + axis 决定 PT / PC / PH；PC 在尾轴 < 32B 时由 host 自动降级到 PC_NDDMA（运行时模板切换，非用户配置）。
>
> **配套文档**：[static-quant-kernel.md](static-quant-kernel.md)（kernel 侧偏移参数 + 主循环嵌套 + VF 化最优实践，按本文档同样的 PT / PC / PC_NDDMA / PH 顺序一一对应）。
>
> 本文档不含具体文件名 / 类名 / 算子名——只总结上层切分知识，便于接入任意 quant 静态算子时直接复用。

---

## 一、Tiling 总流程（任何粒度共用 7 步）

```
GetCompileInfo  → coreNum / ubSize / cacheLine（128B）
GetOpParam      → x/scale/zp shape + dtype + attr(dtype, axis)
CheckDtype/Attrs/Shape  → 准入校验（scale 在 axis 上 == x 或 1，其他轴必须 1）
SelectMode      → 由 scale.numel + axis 决定 PT / PC / PH
MergeInputShape → N 维输入合轴成 2D（PT/PC）或 3D（PH）
CalcTiling      → 按 mode 走切核 + UB 切分
                    PT  : CalcPTBlockFactor + CalcPTUBFactor
                    PC  : CalcPCBlockFactor + (CalcPCUBFactor 或 CalcPCNddmaUBFactor)
                    PH  : CalcPHBlockFactor + CalcPHUBFactor
CalTilingKey    → mode × zpDtype × divMode × roundMode × sqrtMode 编码
WriteTilingData → 15 字段 TilingData 写盘
```

> **函数拆分模式**：CalcXxxBlockFactor 与 CalcXxxUBFactor 解耦，前者吃 shape + coreNum 出 (blockAxis, actCoreNum, blockFactor, blockTailFactor)，后者吃 (blockFactor, ubSize, dtypeBytes) 出 (ubAxis, baseN, baseLen)。规模再大时建议引入 `TilingResult` 中间结构体——见 §六。

---

## 二、SelectMode 三选一

```
eleDim = (scale 一维) ? scale[0] : scale[axis]

if (eleDim == 1)                  → PER_TENSOR     (PT)
elif (axis == xRank - 1)          → PER_CHANNEL    (PC，运行时可降级 PC_NDDMA)
else                              → PER_HEAD       (PH)
```

| 粒度 | 触发条件 | scale/zp 形态 |
|---|---|---|
| **PT** | `scale.numel == 1` | 标量，整核共享一对 (scale, zp) |
| **PC** | `scale.numel == x[-1]`，量化轴 = 尾轴 | 长度 `tailDim` 向量，沿尾轴量化 |
| **PH** | `scale.numel == x[axis]`，量化轴 ∈ 中间维 | 长度 `axisDim` 向量，沿中间维量化 |

> Tiling 决策只有 PT/PC/PH 三类入口；PC_NDDMA 是 PC 的运行时降级模板，不占独立 SelectMode 分支。

---

## 三、合轴规则（统一 2D / 3D 视图）

| Mode | 合轴后 shape | 含义 |
|---|---|---|
| **PT** | `(dim0=1, dim1=∏xShape)` | 全部元素拉平为一维；dim0 占位 |
| **PC** | `(dim0=∏前 n-1 轴, dim1=x[-1])` | 0 轴 = 合轴，1 轴 = 量化轴（尾轴） |
| **PH** | `(dim0=∏前 axis 轴, dim1=x[axis], dim2=∏后 axis 轴)` | 0 轴 = 前合轴，1 轴 = 量化轴，2 轴 = 后合轴 |

**目的**：把任意 rank 压成 2D / 3D，三个切核函数只需面向定长维度编写，不写循环展开。

---

## 四、UB 预算计算（共用）

### 4.1 单行最长元素数 `maxBase`

```
totalBytes = (sizeof(x) + sizeof(y) + scaleZpBytes) × BUFF_NUM(=2)
maxBase    = (ubSize - reservedUB) / totalBytes
```

| Mode | scaleZpBytes | 说明 |
|---|---|---|
| **PT** | 0 | scale/zp 是标量，分配独立 32B Queue，不计入单行 |
| **PC / PH** | `sizeof(scale) + sizeof(zp)` | scale/zp 是行无关常驻段（按 baseLen 加载、跨 baseN 行复用） |
| **fake-quant 叠加** | `+ sizeof(uint8)`（mask）`+ sizeof(int32) + sizeof(float)`（中间 buf） | 多 mask 输出 + 中间 round int32 + select 临时 |

> reservedUB 经验值 2KB，给临时变量 + 栈 + padding。

> **fake-quant 字节预算典型值**：fp32 单元素 ~68 B、fp16 单元素 ~46 B（已含 mask + 中间 int32/fp32 + select buf），是 real-quant 的 2-3 倍，所有 buffer 字节都要算进 `bytesPerData`，否则 UB 越界。

### 4.2 给定一行宽度 base，最多放几行 `maxN`（仅 PC/PH 需要）

```
totalNBytes = base × (sizeof(x) + sizeof(y) + sizeof(scale) + sizeof(zp)) × BUFF_NUM
leftBytes   = (ubSize - reservedUB) - totalNBytes
maxN        = (leftBytes <= 0) ? 1 : leftBytes / totalNBytes
```

> **关键不变量**：scale/zp **不乘 baseN**（行无关常驻）；这是为什么 PC kernel 的 scale Queue 只分配 `baseLen × sizeof(scale)`，跨行复用。

### 4.3 字节模型必须分"行相关 / 行无关"两段（PC/PH）

| 段 | 字节 | 备注 |
|---|---|---|
| 行相关 (per baseN × baseLen) | `(sizeof(x) + sizeof(y) + sizeof(uint8 mask?)) × DB` | 与 baseN 成正比 |
| 行无关 (per baseLen) | `(sizeof(scale) + sizeof(zp)) × DB` | 与 baseN **无关** |
| 固定开销 | `reservedUB`（stack/event/SPR） | ~1024-2048 字节 |

---

## 五、四类切核 + UB 模板

### 5.1 PT 模板：一维拉平 + cacheLine 块切核

| 阶段 | 公式 |
|---|---|
| 切核 | `cacheLineNum = ceilDiv(N, cacheLine / sizeof(x))`<br>`actCore = ceilDiv(cacheLineNum, ceilDiv(cacheLineNum, coreNum))`<br>`blockAxis = 1`（永远切 dim1）<br>`blockFactor = ceilDiv(cacheLineNum, actCore) × cacheLine / sizeof(x)`<br>`blockTailFactor = N - blockFactor × (actCore - 1)` |
| UB 切分 | `maxBase     = floorAlign(CalcMaxBaseLen, cacheLineElems)`<br>`blockBase   = ceilAlign(blockFactor, cacheLineElems)`<br>`ubAxis = 1`（永远切 dim1）<br>`baseN  = 1`（永远 1 行）<br>`baseLen = min(blockBase, maxBase)` |

**UB 形态**：`1 × baseLen`（一维退化）。
**输出 (blockAxis, ubAxis, baseN, baseLen)** 写入 TilingData。

### 5.2 PC 模板：二路竞争 + 二选一 UB

#### 切核

```
cacheLineNum = ceilDiv(dim1, cacheLine / sizeof(x))
actCore0     = ceilDiv(dim0,         ceilDiv(dim0,         coreNum))   // 切 dim0 (合轴/行)
actCore1     = ceilDiv(cacheLineNum, ceilDiv(cacheLineNum, coreNum))   // 切 dim1 (尾轴/量化轴/列)

blockAxis    = (actCore0 >= actCore1) ? 0 : 1                         // 取胜者
actCore      = max(actCore0, actCore1)
blockFactor  = (blockAxis == 0) ? ceilDiv(dim0, actCore)              // 切行
                                : ceilDiv(cacheLineNum, actCore)
                                  × cacheLine / sizeof(x)              // 切列（cacheLine 块）
blockTail    = totalSize - blockFactor × (actCore - 1)                // 尾核兜底
```

#### UB 切分（二选一）

```
maxBase   = floorAlign(CalcMaxBaseLen, cacheLineElems)
blockBase = (blockAxis == 0) ? dim1 : blockFactor
blockBase = ceilAlign(blockBase, cacheLineElems)

if (blockBase <= maxBase / 2):                              # 多行模式
    maxN          = CalcMaxN(availableUb, blockBase)
    blockInner    = (blockAxis == 0) ? blockFactor : dim0
    ubAxis = 0;  baseN = min(maxN, blockInner);  baseLen = blockBase
else:                                                       # 单行退化
    ubAxis = 1;  baseN = 1;  baseLen = min(blockBase, maxBase)
```

| UB 形态 | 触发 | 含义 |
|---|---|---|
| `baseN × baseLen`（二维多行） | `blockBase ≤ maxBase / 2` | 整行驻留 UB，跨 baseN 行复用 scale/zp（每 baseLen 段加载一次 scale）|
| `1 × baseLen`（一维退化） | `blockBase  > maxBase / 2` | 尾轴太宽，按列段扫，每列段重新加载 scale 段 |

#### PC → PC_NDDMA 降级

```
if (dim1 < 32 /* tailDim 小于 1 个 32B block */ && blockAxis == 0):
    mode = PER_CHANNEL_NDDMA
    走 NDDMA UB 切分（与 PC 同决策树，但 maxBase / baseLen 不做 cacheLine 对齐）
```

**触发原因**：尾轴 < 32B 时普通 `DataCopyPad` 跨距搬运效率差（每次只搬几个字节但要对齐到 32B），改 NDDMA 多 loop 一次性整块搬运。

### 5.3 PH 模板：三路竞争 + 三级退化 UB

#### 切核（三路竞争）

```
cacheLineNum = ceilDiv(dim2, cacheLine / sizeof(x))
core0 = GetCoreNum(dim0,                          coreNum)   // 仅切 dim0
core1 = GetCoreNumDoubleCut(dim0, dim1,           coreNum)   // 切 dim0 + dim1
core2 = GetCoreNumDoubleCut(dim0 × dim1, cacheLineNum, coreNum)  // 切 dim0+dim1+dim2

blockAxis = 0; actCore = core0
if core1 > actCore:                              blockAxis = 1; actCore = core1
if core2 > actCore && dim2 > 32 /*BLOCK_SIZE*/:  blockAxis = 2; actCore = core2
```

**`GetCoreNumDoubleCut(outerDim, innerDim, totalCore)` 双切公式**：

```
yCore = totalCore / outerDim
return (yCore == 0) ? 0 : outerDim × ceilDiv(innerDim, ceilDiv(innerDim, yCore))
```

外层 `outerDim` 已吃满核 → 内层无空间；否则内层用 `yCore` 切，最终 `outerDim × inner_actCore` 个核。

**`dim2 > BLOCK_SIZE` 限制**：dim2 ≤ 32B 强制不切 dim2，宁可欠并行也不引入 < 32B 跨距搬运。

#### `blockUnion`（PH 专用，线性 blockIdx 多维拆分基数）

| 切核轴 | blockUnion 含义 | kernel CalcOffset 拆分 |
|---|---|---|
| `blockAxis = 0` | `blockUnion = 1` | 单层：`blockIdx → dim0 切片` |
| `blockAxis = 1` | `blockUnion = actCore / dim0` | 双层：外层 `blockIdx / blockUnion → dim0`；内层 `blockIdx % blockUnion → dim1` |
| `blockAxis = 2` | `blockUnion = actCore / (dim0 × dim1)` | 双层：外层 `blockIdx / blockUnion → (dim0×dim1) 拉平索引`；内层 `blockIdx % blockUnion → dim2` |

> PT / PC 中 `blockUnion = 1`，TilingData 字段保留占位即可。

#### 切核 factor

```
if (blockAxis == 0):  blockFactor = ceilDiv(dim0, actCore);                       blockTail = dim0 - bf × (actCore - 1)
if (blockAxis == 1):  blockFactor = ceilDiv(dim1, blockUnion);                    blockTail = dim1 - bf × (blockUnion - 1)
if (blockAxis == 2):  blockFactor = ceilDiv(cacheLineNum, blockUnion)
                                   × cacheLine / sizeof(x);                       blockTail = dim2 - bf × (blockUnion - 1)
```

#### UB 切分（三级退化）

```
shape2    = ceilAlign(dim2, cacheLineElems)
maxBase   = floorAlign(CalcMaxBaseLen, cacheLineElems)
blockSize = ceilAlign(blockFactor, cacheLineElems)

if (blockAxis == 0):                                             # 切 dim0
    if (dim1 × shape2 <= maxBase):     ubAxis=0; baseN=dim1;            baseLen=shape2    # 整 [dim1×dim2] 块
    elif (shape2 <= maxBase):          ubAxis=1; baseN=maxBase/shape2;  baseLen=shape2    # 整行批
    else:                              ubAxis=2; baseN=1;               baseLen=maxBase   # 部分列
elif (blockAxis == 1):                                           # 切 dim1
    if (shape2 <= maxBase):            ubAxis=1; baseN=min(blockFactor, maxBase/shape2); baseLen=shape2
    else:                              ubAxis=2; baseN=1;               baseLen=maxBase
else:                                                            # blockAxis == 2
                                       ubAxis=2; baseN=1;               baseLen=min(blockSize, maxBase)
```

| ubAxis | UB 形态 | 含义 |
|---|---|---|
| 0 | `dim1 × shape2`（整块） | 整个 [量化轴, 后合轴] 块驻留 UB |
| 1 | `baseN × shape2`（整行批） | 单次处理 baseN 行 × 整尾段 |
| 2 | `1 × baseLen`（部分列） | 单次只搬部分列 |

---

## 六、Tiling 函数拆分模式（强烈推荐）

> 单函数 Tiling 入口随 PT/PC/PH × dtype × hasZp 多模式扩展可膨胀到 400+ 行，难以单独测各分支。推荐：**纯函数 + TilingResult 中间结构体**。

### 6.1 TilingResult 中间结构体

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
    int64_t tileLength      = 0;   // PT 兼容旧 kernel
    // 合轴后形状
    int64_t dim0 = 1, dim1 = 0, dim2 = 0;
};
```

### 6.2 函数拆分结构

```
XxxQuantTilingFunc()       // ~90 行，只做串联
  │
  ├── SelectMode()         //  6 行：scale.numel/axisVal → mode
  ├── CalcPTTiling()       // ~40 行：PT 分核 + UB → TilingResult
  ├── CalcPCTiling()       // ~90 行：PC 双轴 + UB → TilingResult（含 PC ⇄ PC_NDDMA 降级）
  ├── CalcPHTiling()       // ~120 行：PH 三轴 + UB → TilingResult
  └── WriteTilingData()    // ~25 行：TilingResult → TilingData struct
```

**原则**：

- 每个 `CalcXXTiling` 只输入**值参数**（shape 数值、dtype、coreNum、ubSize），输出 `TilingResult`，**无副作用**
- `WriteTilingData` 是**唯一**写 `tiling->` 的地方，集中保证字段不遗漏
- 入口职责：读 context → SelectMode → dispatch → WriteTilingData → SetTilingKey

### 6.3 PH 合轴传参注意

`gert::StorageShape` 没有 `GetDim`，`GetDim` 在其内部的 `gert::Shape` 上。正确传 `gert::StorageShape*` 然后在内部 `->GetStorageShape().GetDim(d)`：

```cpp
// ✅ 正确
static ge::graphStatus CalcPHTiling(
    gert::TilingContext* context,
    const gert::StorageShape* xShapeArg,
    int64_t xRank, int64_t axisVal, ...)
{
    dim0 *= xShapeArg->GetStorageShape().GetDim(d);
    ...
}

// ❌ 错误：const gert::StorageShape& 无法从 GetStorageShape() 的返回值初始化
static ge::graphStatus CalcPHTiling(const gert::StorageShape& xShape, ...) { ... }
```

---

## 七、TilingKey 编码原则

```
tilingKey = encode(mode, zpDtype, divMode, roundMode, sqrtMode)
```

| 维度 | 含义 | 进 TilingKey？ |
|---|---|---|
| `mode` | PT / PC / PH / PC_NDDMA | ✅ |
| `zpDtype` | NONE / int8 / uint8 / int32 / fp32 / bf16 | ✅（kernel 在 `if constexpr` 分支选 cast 链）|
| `divMode` | DIV / MUL | ✅（不同 round 语义；MUL 路径需要 host 把 1/scale 预算）|
| `roundMode` | NONE / ROUND / FLOOR / CEIL / TRUNC / RINT / HYBRID | ✅（CastTrait.RoundMode 不同）|
| `sqrtMode` | 普通 / sqrt（公式带 √scale）| ✅ |
| symmetric / asymmetric | — | 通常通过 `zpDtype = NONE` 表达；symmetric 可省 zp 路径 |
| 是否 fake-quant | — | ✅（多 mask 输出链路）|
| `xDtype` / `scaleDtype` / `yDtype` | — | ❌ 走 binary 实例化（`DTYPE_X / DTYPE_SCALE / DTYPE_Y` 编译宏）|
| `axis` / `shape` / `coreNum` / `tileLength` | — | ❌ 运行时从 TilingData / GM 读 |

**实例数估算**：`mode(4) × zpDtype(6) × divMode(2) × roundMode(7) × sqrtMode(2)` ≈ 上千；通过 `ASCENDC_TPL_SEL` 仅显式列出实际支持组合。

**编码套路**：`GET_TPL_TILING_KEY(field1, field2, ...)` 把每个 field 占若干 bit。

- 静态 real-quant: `(mode, zeroPointType, divMode, roundMode, sqrtMode)`
- fake-quant: `(mode, dtype, zpType, hasMask)`

---

## 八、TilingData 字段（15 项，PT/PC/PH/PC_NDDMA 共享）

| 字段 | 含义 | 不同模式下的取值 |
|---|---|---|
| `numCore` | 实际开核数 | `actCore`；kernel `if (blockIdx >= numCore) return;` |
| `blockAxis` | 切核轴 | PT=1；PC ∈ {0,1}；PH ∈ {0,1,2} |
| `ubAxis` | UB 切分轴 | PT=1；PC ∈ {0,1}；PH ∈ {0,1,2} |
| `dim0 / dim1 / dim2` | 合轴后维度 | PT=(1, N, 1)；PC=(M, N, 1)；PH=(B, M, N) |
| `blockUnion` | 线性 blockIdx 拆分基数 | PT/PC = 1；PH = 1 / `actCore/dim0` / `actCore/(dim0×dim1)` |
| `blockFactor` | 每核处理量（首核与中间核） | 见 §五各公式 |
| `blockTailFactor` | 最后一核处理量 | shape - blockFactor × (核数 - 1)；保证非 0 |
| `baseN` | UB tile 行数 | PT=1；PC ∈ {1, maxN}；PH ∈ {1, dim1, maxN} |
| `baseLen` | UB tile 列数 | min(blockBase, maxBase) 或对齐版本 |
| `hasZeroPoint` | 0/1 | 决定 kernel 是否走 `Adds(zp)` 段 |
| `axis` | 用户原始 axis | 仅 logging/checking，kernel 不读 |
| `roundMode` | 0 / 1..6 | 当前实现多为 0（NONE，由 dst dtype 决定）|
| `sqrtMode` | 0 / 1 | 0 普通，1 取 sqrt |

**约定**：

- `scale` / `zp` **标量值不进** TilingData，kernel 从 GM 输入队列取（PT 也用 GM 路径，per-channel 平滑扩展）
- 未使用字段置 0/1 占位，多 mode 复用同一结构体
- `axis` 即使 PT 不用也保留 → 多 TilingKey 共享同一结构体

---

## 九、完整 Tiling 计算流（伪代码）

```
DoTiling():
  1. GetCompileInfo()                → coreNum, ubSize, cacheLine=128
  2. GetOpParam()                    → xShape, scalesShape, axis (规整到 [0, xRank))
  3. CheckDtype/Attrs/Shape()        → 合法性 + axis 负数归一化
  4. SelectMode()                    → {PER_TENSOR, PER_CHANNEL, PER_HEAD}
  5. MergeInputShape()               → 2D 或 3D
  6. CalcTiling():
       per-tensor:
         cacheLineNum = ceilDiv(N, cacheLine/sizeof(x))
         actCore      = GetCoreNum(cacheLineNum, coreNum)
         blockAxis=1, blockFactor=..., blockTailFactor=...
         ubAxis=1, baseN=1, baseLen=min(blockFactor_aligned, maxBase)
       per-channel:
         比较 actCore0 vs actCore1 → blockAxis ∈ {0,1}
         CalcPCBlockFactor → blockFactor / blockTail
         (dim1 < 32 && blockAxis==0) → mode = PER_CHANNEL_NDDMA
         CalcPC[Nddma]UBFactor → ubAxis / baseN / baseLen
       per-head:
         比较 core0 vs core1 vs core2 → blockAxis ∈ {0,1,2}
         CalcPHBlockFactor → blockFactor / blockTail / blockUnion
         CalcPHUBFactor    → ubAxis / baseN / baseLen
  7. CalTilingKey()                  → key = f(mode, zpDtype, divMode, roundMode, sqrtMode)
  8. WriteTilingData()               → 填充 15 字段 TilingData
  9. SetWorkspace(16~32 MB)          → 同步用
```

---

## 十、四类粒度本质差异速查

| 维度 | PT | PC | PC_NDDMA | PH |
|---|---|---|---|---|
| **合轴后维数** | 2D `(1, N)` | 2D `(M, N)` | 2D `(M, N)`（同 PC） | 3D `(B, M, N)` |
| **scale 访问** | 标量，host 端 cache 成 fp32 | 向量，按 `baseLen` 段加载 | 同 PC | 向量，按行索引 `scale[m]` |
| **blockAxis** | 固定 dim1 | dim0 / dim1 二选一 | 同 PC | dim0 / dim1 / dim2 三路竞争 |
| **blockUnion** | 1 | 1 | 1 | ≥1，多核联合负责同一 dim0 / dim0×dim1 单元 |
| **UB tile 形状** | `1 × baseLen` 一维 | `baseN × baseLen` 二选一 | 同 PC（无 cacheLine 对齐） | 三级退化（整块 / 整行 / 部分列） |
| **触发条件** | `scale.numel==1` | axis = 尾轴，`dim1 ≥ 32` | axis = 尾轴，`dim1 < 32` 且切 dim0 | axis ∈ 中间维 |
| **特殊限制** | 无 | 尾轴 cacheLine 对齐 | 不要求 cacheLine 对齐（NDDMA 自带跨距）| dim2 ≤ 32B 时 dim2 不参与切核竞争 |

---

## 十一、可复用切分模式总结（接入静态 quant 算子时直接套用）

1. **合轴**：N 维 → 2D（PT/PC）或 3D（PH），统一切核函数面向定长维度
2. **cacheLine 块切核**：`blockFactor` 永远是 `cacheLine / sizeof(x)` 元素的整数倍（PT 与 PC 切尾轴时强制；PC 切合轴 / PH 切 dim0 dim1 不强制）
3. **UB 二选一（PC）**：`baseN × baseLen` vs `1 × baseLen`，阈值 `blockBase ≤ maxBase / 2`
4. **UB 三选一（PH）**：整块 / 整行 / 部分列，阈值 `dim1 × shape2 ≤ maxBase` → `shape2 ≤ maxBase` → 兜底
5. **PC → PC_NDDMA 降级**：尾轴 < 32B 且切合轴时走 NDDMA 多 loop
6. **PH 三路竞争**：`core0` vs `core1` vs `core2` 取最大者，且 dim2 ≤ 32B 不允许切 dim2
7. **`blockUnion` 拆 blockIdx**：用线性 blockIdx 编码多维位置，kernel 用 `blockIdx / blockUnion` + `blockIdx % blockUnion` 拆出多维（offset 公式见 [static-quant-kernel.md §三](static-quant-kernel.md)）
8. **scale/zp 行无关常驻**：UB 字节预算 = `baseN × (x+y) + 1 × (scale+zp)`，**不乘 baseN**
9. **dtype 不进 TilingKey**：x/scale/y dtype 走 binary 实例化；TilingKey 只编码模板维度（mode / zpDtype / divMode / roundMode / sqrtMode）
10. **TilingResult + 函数拆分**：单函数入口超过 ~150 行立即拆，便于单测各分支

---

## 十二、反模式速查（切分阶段开发踩坑）

| ❌ 反模式 | ✅ 正确做法 |
|---|---|
| 静态量化 Tiling 入口单函数 400+ 行 | 链式拆分：`Calc*BlockFactor` + `Calc*UBFactor` + `CalTilingKey` + `WriteTilingData`；规模更大引入 TilingResult 中间结构体 |
| PT 写 `blockAxis=0, ubAxis=0` | PT 必须 `blockAxis=1, ubAxis=1`（切拉平后的 N 轴）。PT kernel 不读这两字段不报错，但与规范不符，kernel 演进若开始读会误判 |
| PC 把 `[tailDim]` scale 一次性整段装 UB + 硬限 `tailDim ≤ tileLength` | `baseN × baseLen` 二维 tile，scale/zp 按 baseLen 段加载，跨 baseN 行复用 |
| 行无关字节（scale/zp）按 `× baseN` 计入 UB 预算 → `maxN` 算错 | scale/zp 单独计入"行无关常驻"段，不乘 baseN |
| 跨 baseN 行重复加载 scale/zp | scale/zp 在 lenBlk 层加载一次，内层 baseN 子行共用 |
| `baseLen` / `baseN` 写死 magic | 字节模型 + 二路决策（多行 / 单行）动态求 |
| PC 与 PC_NDDMA 混在一个模板里 if 分支 | 拆 `mode`：`PER_CHANNEL` vs `PER_CHANNEL_NDDMA` 各一份模板 + 各自 TilingKey |
| PH 中 dim2 ≤ 32B 也切 dim2 | `if (core2 > actCore && dim2 > 32)` 才允许切 dim2 |
| `numCore` 不写入 TilingData | kernel 必须读 `numCore` 判断 `if (blockIdx >= numCore) return;`，否则越界核读垃圾偏移 |
| `scale` / `zp` 标量值写进 TilingData | 让 kernel 从 GM 经 inQueueScale 取（per-channel 平滑扩展） |
| dtype 编进 TilingKey | dtype 一律走 binary `DTYPE_X / DTYPE_SCALE / DTYPE_Y` 编译宏 |
| `blockTailFactor = 0`（最后一核刚好整除） | 兜底 `blockTail = (blockTail == 0) ? blockFactor : blockTail`，保证非 0 |
| `tileLength = 2048` 硬编码 | 按字节模型 + 平台 UB 动态求；小数据兜底 `numel ≤ 4096` 走 512 |
| `blockFactor` 按 32 B 对齐 | 按 VL（=64）对齐（覆盖 32B） |
| 多 arch35 头各放 `#ifndef FOO\nconstexpr ...` 防护 | constexpr 是变量不是宏，宏防护无效，改单点定义 |
| fake-quant 沿用 `headNum` 切核 → 小 headNum 欠并行 | 按拉平后 `numel` 切（per-tensor），充分利用核数 |
