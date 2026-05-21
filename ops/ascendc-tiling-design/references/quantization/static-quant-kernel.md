# 静态量化 Kernel 实现总结（arch35）

> **范围**：外部输入 `scale` / `zero_point` 的量化 kernel（real-quant + fake-quant），按粒度 PT / PC / PC_NDDMA / PH 四类模板。
>
> **配套文档**：[static-quant-tiling.md](static-quant-tiling.md)（host 切核 + UB 切分 + TilingData 字段 + 函数拆分，按本文档同样的 PT / PC / PC_NDDMA / PH 顺序一一对应）。
>
> 本文档不含具体文件名 / 类名 / 算子名——只总结上层 kernel 知识，重点在两件事：
> 1. **各场景的切分偏移参数**（GM 偏移、UB 内偏移、scale/zp 索引）；
> 2. **VF 化最优实践**（`__VEC_SCOPE__` + MicroAPI 三段写法、Cast 链、LoadDist 选择、CastTrait 集中、标量预算）。

---

## 一、数学公式

### Real-quant（输出低 bit）

```
q = round(x / scale) + zero_point
y = clamp(q, quant_min, quant_max)              // 直接落到低 bit
```

### Fake-quant（输出仍 float，附 mask）

```
q       = round(x / scale) + zero_point
mask    = (q >= quant_min) AND (q <= quant_max)        // bool / uint8
q_clip  = clamp(q, quant_min, quant_max)
y       = (q_clip - zero_point) * scale                // 反量化回浮点
```

> PyTorch 兼容算子有 `fake_quant_enabled` 旁路：为 false 时 `out = x`、`mask = ones_like(x, bool)`，新算子建议显式接收该 attr。

---

## 二、Kernel 总框架（任何粒度共用 5 段）

```
Init(GM_ADDR x, scale, offset, y, tilingData)
  ├─ SetFloatOverflowModeForRegbase()       ← arch3510 + float8 输出时关溢出寄存器
  ├─ ParseTilingData                         ← 把 TilingData 复制到 kernel 局部 runTilingData
  ├─ ParseCoreBlocks(blockIdx, blockN_, blockLen_)  ← 由 blockAxis + blockUnion 推出当前核处理 (N, Len)
  ├─ SetGlobalBuffer × 4
  └─ pipe_.InitBuffer × 4                    ← inX / inScale / inOffset / outY，BUFF_NUM=2

Process()
  ├─ if (blockIdx >= numCore) return;        ← 越界核保护
  ├─ CalcOffset()                            ← 由 blockAxis + blockUnion 算 gmXOffset / gmSOffset
  ├─ 主循环（按粒度差异化嵌套）
  │     CopyInScale → CopyInOffset →
  │     for column tile :
  │         for row tile :
  │             CopyInX → Compute (VF) → CopyOutY
  └─ FreeTensor

Compute(nRow, dataCount, sLocal, oLocal)
  └─ __VEC_SCOPE__ { 三段：load+cast x/scale/zp → compute → cast+store y }
```

> **核心抽象**：所有粒度都遵循 "**Init → CalcOffset → Process 嵌套 → Compute(VF)**" 四段；差异只在嵌套层数与 `(gmXOffset, gmSOffset, ubInnerOffset)` 三组偏移公式。

---

## 三、UB Queue 分配（4 类模板对照）

| Queue | PT 大小 | PC / PC_NDDMA 大小 | PH 大小 | 说明 |
|---|---|---|---|---|
| `inQueueX_` | `baseLen × sizeof(x)` | `baseN × baseLen × sizeof(x)` | `baseN × baseLen × sizeof(x)` | x 是行相关数据 |
| `inQueueScale_` | **32B** (BLOCK_SIZE) | `baseLen × sizeof(scale)` | `baseLen × sizeof(scale)` | scale 在 PT 是标量 → 32B；PC/PH 是行无关常驻段 → 按 baseLen 加载 |
| `inQueueOffset_` | **32B** | `baseLen × sizeof(zp)` | `baseLen × sizeof(zp)` | zp 同上；`hasZeroPoint=0` 时 0 字节占位（编译期裁掉）|
| `outQueueY_` | `baseLen × sizeof(y)` | `baseN × baseLen × sizeof(y)` | `baseN × baseLen × sizeof(y)` | y 与 x 同形 |
| `outQueueMask_`（仅 fake-quant） | `baseLen × sizeof(uint8)` | `baseN × baseLen × sizeof(uint8)` | `baseN × baseLen × sizeof(uint8)` | mask = bool / uint8，1 byte/elem |

**所有 Queue 都按 BUFF_NUM=2 双缓冲**：`InitBuffer(queue, 2, sizePerBuf)`，CopyIn / Compute / CopyOut 三段流水自动重叠。

> **关键不变量**：`scaleQueue` 不乘 `baseN`。这是与"把 scale 当 x 一样处理"的最大差异——scale 沿尾段方向加载，跨 baseN 行复用同一份。

**计算临时区（不 DB，按需）**：

- `calcInt32Buf_`：`tileLength × sizeof(int32_t)`，round 后 int32
- `calcFp32Buf_`：`tileLength × sizeof(float)`，Cast 中间
- `maskBuf_`：`tileLength × sizeof(uint8_t)`（fake-quant）
- `qmin / qmax` 常量（fake-quant，1 个 block）

---

## 四、各场景切分偏移参数

### 4.1 PT：`blockAxis=1, ubAxis=1, baseN=1`

| 参数 | 公式 |
|---|---|
| `gmXOffset` | `blockIdx × blockFactor` |
| `gmSOffset` | 0（标量，整核共享）|
| `blockN_` | 1 |
| `blockLen_` | `(blockIdx == numCore - 1) ? blockTailFactor : blockFactor` |
| 主循环偏移 | `gmXOffset + i × baseLen`（i 为列段索引） |
| UB 内 x 偏移 | `xLocalAddr + i × VL`（VF 内 i 为 VL 分块索引） |
| UB 内 scale 偏移 | 0（标量直接 `DIST_BRC_*` 广播加载） |

**循环嵌套（一层）**：

```
CopyInScale()                                       ← Process 开头一次
CopyInOffset()
sLocal = Deque; oLocal = Deque                      ← 整核复用，主循环不再搬 scale
for i in [0, blockLen_ / baseLen):
    CopyInX(baseLen, gmXOffset + i × baseLen)
    Compute(1, baseLen, sLocal, oLocal)
    CopyOutY(baseLen, gmXOffset + i × baseLen)
if (tail) CopyInX/Compute/CopyOutY(tail, ...)
```

### 4.2 PC：`blockAxis ∈ {0, 1}, ubAxis ∈ {0, 1}, baseN ∈ {1, maxN}`

| 参数 | `blockAxis = 0` 切合轴 | `blockAxis = 1` 切尾轴 |
|---|---|---|
| `gmXOffset` | `blockIdx × blockFactor × dim1` | `blockIdx × blockFactor` |
| `gmSOffset` | 0（所有核共享 scale）| `blockIdx × blockFactor`（scale 也按尾轴切）|
| `blockN_` | `blockFactor`（首核与中间核）/ `blockTailFactor`（尾核）| 1 |
| `blockLen_` | `dim1` | `blockFactor` / `blockTailFactor` |

**循环嵌套（外层尾段、内层 baseN）**：

```
for i in [0, blockLen_ / baseLen):                   ← 外层尾段循环
    CopyInScale(baseLen, gmSOffset + i × baseLen)    ← 重新搬 scale 段
    CopyInOffset(baseLen, gmSOffset + i × baseLen)
    sLocal/oLocal = Deque
    for nIdx in [0, blockN_ / baseN):                 ← 内层 baseN 行循环（复用 scale）
        xOffset = gmXOffset + i × baseLen + nIdx × baseN × dim1
        CopyInX(baseN, baseLen, xOffset)
        Compute(baseN, baseLen, sLocal, oLocal)
        CopyOutY(baseN, baseLen, xOffset)
    if (n tail): ...
if (col tail): ...
```

| UB 内偏移 | 公式 |
|---|---|
| x 行内偏移 | `xLocalAddr + i × VL + j × baseLen`（j 为 baseN 行索引）|
| scale 行内偏移 | `scaleLocalAddr + i × VL`（**不乘 j**，所有行共享）|

### 4.3 PC_NDDMA：尾轴 < 32B 退化路径

**所有偏移公式与 PC 完全相同**；唯一差异在搬运 API：

| 项 | PC 普通 | PC_NDDMA |
|---|---|---|
| CopyInX / CopyInScale 等 | `DataCopyPad`（带跨距）| `DataCopy<T, MULTI_COPY_DIM>` + `MultiCopyParams`（多 loop 一次搬整块）|
| UB 切分对齐 | 必须对齐到 cacheLineElems | 不要求 cacheLineElems 对齐（NDDMA 自带跨距处理）|
| Init Queue 大小 | `baseN × baseLen × sizeof(T)` | `ceilAlign(baseN × baseLen × sizeof(T), 32)` |

**触发**：尾轴 < 32B 时普通 `DataCopyPad` 跨距搬运效率差（每次只搬几个字节但要对齐到 32B），改 NDDMA 多 loop 显著提速。

### 4.4 PH：`blockAxis ∈ {0, 1, 2}, ubAxis ∈ {0, 1, 2}, baseN ∈ {1, dim1, maxN}`

#### 偏移公式（按 blockAxis 三选一）

| 参数 | `blockAxis = 0` 切前合轴 | `blockAxis = 1` 切量化轴 | `blockAxis = 2` 切后合轴 |
|---|---|---|---|
| `blockS_`（外层 dim0 切片数） | `blockFactor` 或 `blockTailFactor` | 1 | 1 |
| `blockN_`（dim1 维处理量） | `dim1` | `blockFactor` 或 `blockTailFactor` | 1 |
| `blockLen_`（dim2 维处理量） | `dim2` | `dim2` | `blockFactor` 或 `blockTailFactor` |
| `gmXOffset` | `blockIdx × blockFactor × dim1 × dim2` | `(blockIdx / blockUnion) × dim1 × dim2`<br> `+ (blockIdx % blockUnion) × blockFactor × dim2` | `(blockIdx / blockUnion) × dim2`<br> `+ (blockIdx % blockUnion) × blockFactor` |
| `gmSOffset` | 0（同 dim0 切片共享 scale；scale 索引只看 dim1）| `(blockIdx % blockUnion) × blockFactor`（落到 dim1 索引）| `(blockIdx / blockUnion)`（落到 dim1 索引）|

> **`blockUnion` 用法**：用线性 `blockIdx` 编码多维位置。`blockIdx / blockUnion` 取外层维度，`blockIdx % blockUnion` 取被切的内层维度。详见 [tiling §5.3](static-quant-tiling.md)。

#### 循环嵌套（三层）

```
ProcessLoop:                                          ← 外层 dim0 切片循环
    for s in [0, blockS_):
        ProcessParamLoop()
        gmXOffset += dim1 × dim2

ProcessParamLoop:                                     ← dim1 维 baseN 批次循环
    for i in [0, blockN_ / baseN):
        ProcessParamOneLoop(baseN, sOffset, xOffset)
        xOffset += baseN × dim2
        sOffset += baseN
    if (n tail): ProcessParamOneLoop(tail, ...)

ProcessParamOneLoop(nLoopLen, sOffset, xOffset):      ← 一个 baseN 批次内
    CopyInScale(scale, sOffset % dim1)               ← scale 索引按 dim1 取模
    CopyInOffset(offset, sOffset % dim1)
    ProcessInputLoop(nLoopLen, xOffset, sLocal, oLocal)

ProcessInputLoop(nLoopLen, xOffset, ...):             ← dim2 维 baseLen 段循环（必须存在！）
    for i in [0, blockLen_ / baseLen):
        CopyInX(nLoopLen, baseLen, xOffset)
        Compute(nLoopLen, baseLen, sLocal, oLocal)
        CopyOutY(nLoopLen, baseLen, xOffset)
        xOffset += baseLen
    if (len tail): CopyInX/Compute/CopyOutY(nLoopLen, tail, ...)
```

| UB 内偏移 | 公式 |
|---|---|
| x 行内偏移 | `xLocalAddr + i × VL + j × baseLen`（i=VL 分块，j=baseN 行）|
| scale 行内偏移 | `scaleLocalAddr + i × VL`（不乘 j） |

> **重要踩坑**：`ProcessInputLoop` 的内层 baseLen 循环不能漏。`ubAxis=2`（dim2 很大）路径下漏了内层循环 → 静默丢失除首列段外的所有输出。

---

## 五、VF 化最优实践（`__VEC_SCOPE__` + MicroAPI）

VF 段是 quant kernel 的**性能瓶颈**也是**写法最容易出错的部分**。本节把仓库验证过的最佳实践提炼为 5 条。

### 5.1 三段式 Compute 骨架

任何粒度的 Compute 都遵循同一套骨架：

```
__VEC_SCOPE__
{
    // 1. 声明 RegTensor + MaskReg（编译期决定哪些用得到）
    RegTensor<T>     vregX;        RegTensor<float> vregFloatX;
    RegTensor<T1>    vregS;        RegTensor<float> vregFloatS;
    RegTensor<T2>    vregO;        RegTensor<half>  vregHalfO;   RegTensor<float> vregFloatO;
    RegTensor<float> vregFloatY;   RegTensor<half>  vregHalfY;   RegTensor<U>     vregY;
    RegTensor<float> vregTmp1;
    MaskReg mask = CreateMask<float>();

    for j in [0, nRow):                            // baseN 行循环（PT j=0..0）
        uint32_t count = dataCount;
        uint16_t vfLoopNum = (dataCount + VL - 1) / VL;
        for i in [0, vfLoopNum):                    // VL 分块循环（VL = 256B / sizeof(float) = 64 elem）
            mask = UpdateMask<float>(count);

            // 段 1: load + cast x/scale/zp 到 fp32
            DataCopy<T,  LoadDist::DIST_NORM   或  DIST_UNPACK_B16>(vregX, ...);
            Cast<float, T, CAST_TRAIT_*_TO_FP32>(vregFloatX, vregX, mask);
            DataCopy<T1, LoadDist::DIST_BRC_*  或  DIST_NORM      >(vregS, ...);   // PT 用 BRC，PC/PH 用 NORM
            Cast<float, T1, ...>(vregFloatS, vregS, mask);
            DataCopy<T2, LoadDist::DIST_BRC_*  或  DIST_UNPACK_*  >(vregO, ...);
            Cast<half, T2, ...>(vregHalfO, vregO, mask);   // int8/uint8 走两跳：T2 → half → fp32
            Cast<float, half, ...>(vregFloatO, vregHalfO, mask);

            // 段 2: 算式（fp32）
            if constexpr (SqrtMode == SQRT) Mul(vregFloatS, vregFloatS, vregFloatS, mask);
            if constexpr (DivMode  == DIV)   Div<float, &divModeZeroing>(vregTmp1, vregFloatX, vregFloatS, mask);
            else                              Mul(vregTmp1, vregFloatX, vregFloatS, mask);
            Add<float, ZEROING>(vregFloatY, vregTmp1, vregFloatO, mask);

            // 段 3: cast + store y
            // y dtype 不同，cast 链长度不同（见 §5.3）
            Cast<U or 中间, float, CAST_TRAIT_FP32_TO_*>(vregY, vregFloatY, mask);
            DataCopy<U, StoreDist::DIST_PACK4_B32 或 DIST_NORM>(outAddr + i*VL + j*baseLen, vregY, mask);
}
```

**关键约束**：

- 整个 Compute 在 **一个** `__VEC_SCOPE__` 内，VF 编译器看得到完整数据流，自动分配寄存器
- `count = dataCount` + `mask = UpdateMask<float>(count)` 是 VF 内尾段裁剪机制——尾循环自动 mask 掉超出 count 的 lane
- VL = `VECTOR_REG_WIDTH / sizeof(float) = 64`（arch3510）

### 5.2 LoadDist 选择（决定 scale/zp 是广播还是按列加载）

| 场景 | scale dtype | LoadDist | 含义 |
|---|---|---|---|
| **PT** | fp32 | `DIST_BRC_B32` | 把单标量广播到全 VL，整核只 load 一次 |
| **PT** | fp16 / bf16 | `DIST_BRC_B16` | 单 16-bit 标量广播 |
| **PT** | int8 / uint8 | `DIST_BRC_B8` | 单 8-bit 标量广播 |
| **PC / PH** | fp32 | `DIST_NORM` | 按 VL 顺序加载向量 scale |
| **PC / PH** | fp16 / bf16 | `DIST_UNPACK_B16` | 16-bit → 32-bit lane 解包加载 |
| **PC / PH** | int8 / uint8 (zp) | `DIST_UNPACK4_B8` | 8-bit → 32-bit lane 解包（4 倍展开）|
| **PC / PH** | int32 (zp) | `DIST_NORM` | 已是 32-bit |

**记忆口诀**：标量 → `DIST_BRC_*`（widht-suffix）；向量按列 → `DIST_NORM`；窄 dtype 向量 → `DIST_UNPACK_*`。

### 5.3 Cast 链：input → fp32 算 → output

| 输入 dtype | x → fp32 cast 链 | 备注 |
|---|---|---|
| fp32 | 无（直接 `DIST_NORM` 加载 RegTensor<float>） | 最快 |
| fp16 | 一跳：`Cast<float, half, HALF_TO_FP32>` | |
| bf16 | 一跳：`Cast<float, bf16, BF16_TO_FP32>` | |
| int8 (zp) | 两跳：`Cast<half, int8, INT8_TO_HALF>` → `Cast<float, half, HALF_TO_FP32>` | int8 没有直 cast 到 fp32 |
| uint8 (zp) | 两跳：`Cast<half, uint8, UINT8_TO_HALF>` → `HALF_TO_FP32` | |
| int32 (zp) | 一跳：`Cast<float, int32, INT32_TO_FP32>` | |

| 输出 dtype | fp32 → y cast 链 | 备注 |
|---|---|---|
| int8 / uint8 | 三跳：`fp32 → int16 → half → int8/uint8` | round 默认 RINT，三跳保证范围与精度 |
| int32 | 一跳：`Cast<int32, float, FP32_TO_INT32>` | |
| int4 | 多跳 + Pack：`fp32 → int16 → half → Pack(uint16) → int4x2` | int4 半 byte，需要 Pack 合并相邻 lane |
| hifloat8 / fp8_e4m3fn / fp8_e5m2 | 一跳：`Cast<U, float, FP32_TO_*>` | arch3510 原生支持 |
| **fake-quant mask** (uint8 / bool) | 三跳：`fp32 → int16 → half → uint8` | 走三跳确保 mask ∈ {0, 1}；一跳直 cast 会出 0/255 等异常值 |

> **数值陷阱**：fp32 → int8 一跳直 cast 会溢出且不做 round；必须三跳走 int16/half 中转。

### 5.4 CastTrait 集中定义

不同 (src, dst) 对的 round/saturate/relu 行为通过 **CastTrait** 编译期常量传入 `Cast<dst, src, CAST_TRAIT>`：

```
constexpr CastTrait CAST_TRAIT_HALF_TO_FP32 = {RoundMode::ZERO, RegLayout::UNKNOWN, ...};
constexpr CastTrait CAST_TRAIT_FP32_TO_INT16 = {RoundMode::CAST_RINT, ...};
...
```

**最优实践**：

1. **集中放在 base 类**（不是每个粒度的派生类内重复定义），所有派生 kernel `using` 引用
2. **half ↔ fp32 用 `ZERO + UNKNOWN`**（无 round 语义，仅做位宽变换）
3. **凡涉及 round 的 cast（fp32 → int8/int16/int32）用 `CAST_RINT`**（round-half-to-even），避免 `CAST_FLOOR` 与 PyTorch reference 行为差异
4. **不要对 CastTrait 用宏防护**——`constexpr` 是变量不是宏，`#ifndef FOO #define FOO` 无效；改用单点 base 头定义

### 5.5 标量 host 端预算（per-tensor 专属优化）

PT 场景下 scale/zp 是标量。两种写法：

| 写法 | 性能 | 备注 |
|---|---|---|
| ❌ kernel 每次 `DIST_BRC_*` 加载 + `Div<float>` | 慢 | 每 VL 分块都 broadcast 一次，且 `Div` 比 `Mul` 慢 |
| ✅ host 端把 `1/scale` 算成 fp32 标量传入；kernel 用 `Mul` | 快 | scale 在 TilingData 外通过 `gmSOffset=0` 取一次（或复用 GM 标量）；公式从 `x/scale + zp` 改 `x × inv_scale + zp` |

> **arch3510 限制**：`MicroAPI::Reciprocal` 在 dav_3510 上不存在。PT 必须 host 端预算 `1/scale`，PC/PH 必须 `Div<float, ZEROING>` 直接除。

---

## 六、关键 VF 写法 vs 标量写法对照（迁移参考）

| 标量 API（旧 / arch3210）| MicroAPI VF（新 / arch3510）|
|---|---|
| `Muls(dst, src, 1/scale, count)` | `Mul(vregTmp, vregX, vregFloatS, mask)`（PT 内 vregFloatS 是 BRC 的标量寄存器）|
| `Adds(dst, src, zp, count)` | `Add<float, ZEROING>(vregY, vregTmp, vregFloatO, mask)` |
| `Mul(dst, x, scaleBuf, count)`（PC scale broadcast）| `Mul(vregTmp, vregX, vregFloatS, mask)`（vregFloatS 是 `DIST_NORM` 加载的向量寄存器）|
| `Cast(int32, fp, RoundMode::CAST_RINT, count)` | `Cast<int16, float, CAST_TRAIT_FP32_TO_INT16>(...)` + 后续两跳 |
| `Maxs(dst, src, qmin, count)` / `Mins(dst, src, qmax, count)` | fake-quant 才需要；走 `Compare + Select` 或 cast saturate |
| `Compare(maskBuf, q, qmin, GE, count)` | `MaskReg + Cmp<float, GE>(mask, vregX, vregBound)`，VF 内 mask 即结果 |
| `Select(dst, mask, trueVal, falseVal, ..., params)` | `Select<float>(vregY, vregTrue, vregFalse, mask)` |
| `PipeBarrier<PIPE_ALL>()` | `__VEC_SCOPE__` 内不需要（VF 自动调度）；scope 与 CopyOut 之间用 Queue 自动同步 |

> Round 模式必须按语义选，不可默认。PyTorch fake-quant 是 round-half-to-even = `CAST_RINT`。

---

## 七、tileLength 动态化（VF 友好）

VF 化要求 tileLength（即 baseLen）按平台 UB 动态求出，不能 magic number：

| ❌ 旧写法 | ✅ 新写法 |
|---|---|
| `constexpr TILE_LENGTH = 2048;` | host 端按活节点表算：`baseLen = floor_to_VL((ubSize - fixedBytes - reservedUB) / bytesPerElem)` |
| `bytesPerElem` 凭印象写 | 用 `UBLiveNodeProfile[]` 结构化活节点：每节点贡献 `bytesPerElem × dbFactor + fixedBytes` |
| RegTensor 计入 UB 预算 | RegTensor 在寄存器，**不算 UB**；UB 只算 Queue + Workspace |
| `blockFactor` 按 32B 对齐 | 按 VL=64 对齐（覆盖 32B；对不齐时 VF 内 mask 兜底）|
| 没小数据兜底 | `numel ≤ 4096` 走经验值 `baseLen = 512` |

---

## 八、各场景 Compute 关键写法差异速查

| 项 | PT | PC | PC_NDDMA | PH |
|---|---|---|---|---|
| 外层循环数（Process 层）| 1（列段）| 2（列段 × 行批）| 2 | 3（dim0 × dim1 批 × dim2 段）|
| Compute 内 `nRow`（j 循环上界）| 1 | baseN | baseN | baseN |
| Compute 内 `dataCount` | baseLen | baseLen | baseLen | baseLen |
| scale LoadDist | `DIST_BRC_*` | `DIST_NORM` / `DIST_UNPACK_B16` | 同 PC | 同 PC |
| scale UB 偏移 | 0（标量） | `i × VL`（**不乘 j**） | 同 PC | 同 PC |
| x UB 偏移 | `i × VL` | `i × VL + j × baseLen` | 同 PC | 同 PC |
| y UB 偏移 | `i × VL` | `i × VL + j × baseLen` | 同 PC | 同 PC |
| scale GM 偏移（CalcOffset）| 0 | `0` 或 `blockIdx × blockFactor` | 同 PC | `0` / `(blockIdx % blockUnion) × blockFactor` / `blockIdx / blockUnion` |
| scale 重复加载频次 | 整核 1 次 | 每列段 1 次（baseN 行复用）| 同 PC | 每 baseN 批次 1 次 |

---

## 九、fake-quant 专项

### 9.1 语义对齐 PyTorch

PyTorch：`_fake_quantize_per_tensor_affine_cachemask_tensor_qparams(self, scale, zero_point, quant_min, quant_max) -> (out, mask)`

- `scale`、`zero_point` 都是 **scalar tensor**（shape `[1]`）
- `mask = (round(x/scale)+zp) ∈ [quant_min, quant_max]`，dtype = `bool`
- `out = (clamp(round(x/scale)+zp) - zp) × scale`，dtype 同 x

### 9.2 mask 输出落盘

- UB 内用 `uint8_t` 写，DataCopy 到 GM 前不再 Cast
- ge proto 声明 `DT_BOOL`，但二进制存储就是 1 byte，可以直通
- mask queue 大小与 `tileLength` 对齐；尾块单独处理

### 9.3 fake-quant VF 段（在通用三段式骨架基础上扩展）

```
// 段 2（fp32 算式）扩展为：
Div<fp32, ZEROING>(vregF, vregX, vregS);          // q = x / scale
Add(vregF, vregF, vregZ);                          //     + zp
Cast<int32, fp32, CAST_RINT>(vregQ, vregF);       // round-half-to-even

// fake-quant 分支：生成 mask + Clamp + 回乘
if constexpr (HAS_MASK) {
    Compare<CMPMODE::GE>(maskGe, vregQ, qmin);
    Compare<CMPMODE::LE>(maskLe, vregQ, qmax);
    And(maskAll, maskGe, maskLe);                  // mask = (q ≥ qmin) AND (q ≤ qmax)
    Cast<uint8>(vregMask, maskAll);                // 写 outQueueMask_

    Maxs(vregQ, vregQ, qmin);                      // q_clip
    Mins(vregQ, vregQ, qmax);
    Cast<fp32, int32>(vregF, vregQ);
    Sub(vregF, vregF, vregZ);
    Mul(vregY, vregF, vregS);                       // y = (q_clip - zp) × scale
}
// real-quant 分支：直接 Clamp + cast 到 yType（如 int8）
```

### 9.4 数值陷阱速查

| 陷阱 | 规避 |
|---|---|
| `round(x/scale)` fp16 精度不足，造成 mask 错位 | 内部一律 Cast 到 fp32 算，最后 Cast 回 yType |
| `scale` 为 0 / 极小 | aclnn 层校验 `scale > 0`，kernel 不再容错 |
| `quant_min/max` 类型 | 进 kernel 时存 fp32 标量；不要用 int 直接 Compare fp |
| `zero_point` 是 int32，但要参与 fp 运算 | Cast 成 fp32 再 Adds |
| mask 输出 dtype | aclnn 必须确认 out tensor dtype = `DT_BOOL`，shape = `x.shape` |
| dav_3510 用 `MicroAPI::Reciprocal` | **该 API 不存在**；PT 用 host `1/scale` 标量、PC/PH 用 `Div<float, ZEROING>` 直接除 |

### 9.5 UB 预算（fake-quant 字节模型典型值）

- fp32 单元素 ~68 B（含 mask + 中间 int32/fp32 + select buf）
- fp16 单元素 ~46 B
- 比 real-quant 多 2-3 倍，**所有 buffer 字节都要算进 `bytesPerData`**，否则 UB 越界

---

## 十、arch35 / SocVersion 条件分支

### 10.1 平台开关

`OpDef` 内：

```cpp
OpAICoreConfig cfg950;
cfg950.DynamicCompileStaticFlag(true)
      .DynamicRankSupportFlag(true)
      .DynamicShapeSupportFlag(true)
      .NeedCheckSupportFlag(false)
      .ExtendCfgInfo("opFile.value", "xxx_apt");
this->AICore().AddConfig("ascend950", cfg950);   // arch35 内部对应 ascend950
```

### 10.2 浮点溢出模式（仅 float8 / hifloat8 输出）

```cpp
#if (__NPU_ARCH__ == 3510)
    int64_t ori = GetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL>();
    SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL>(0);     // float8 输出需要禁用 saturate
    // ... compute ...
    SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL>(ori);
#endif
```

普通 fp16/fp32 → int8/int32 不需要。

### 10.3 Tiling 端 SocVersion 分支

```cpp
auto soc = context->GetPlatformInfo()->GetSocVersion();
if (soc == SocVersion::ASCEND910) {
    // 旧平台 UB 预算
} else {
    // arch35 多预留（如 dynamic_quant SELECT_MODE_GE_ZERO_TMP_UB 多 8000B）
}
```

---

## 十一、aclnn 接口要点

### 11.1 必做的 Check

| Check | 内容 |
|---|---|
| `CheckNotNull` | 必填指针 |
| `CheckDtypeValid` | x ∈ {fp16, fp32, bf16}；scale ∈ {fp32, bf16}；zp ∈ {int32, int8, uint8, bf16}；out 由 dtype Attr 决定；mask = `bool` |
| `CheckShape` | PT: scale/zp 必须 scalar (`numel==1`)；PC: `numel == x.dim(axis)`；out.shape = x.shape；mask.shape = x.shape |
| `CheckFormat` | ND（通过 `AutoContiguous` 处理非连续） |
| `CheckMathType` | `quantMin < quantMax` |
| `CheckEmptyTensor` | `numel == 0` 直接返回，不走 kernel |

### 11.2 Workspace

- real-quant: 16-32 MB（同步用）
- fake-quant: 16 MB
- dynamic-quant: 视 reduce 中间结果而定，留 32 MB 较稳

---

## 十二、反模式速查（kernel 阶段）

| ❌ 反模式 | ✅ 正确做法 |
|---|---|
| arch35 Compute 写标量级 API（Muls/Adds/Cast/Compare），事后重构 VF | 一开始就在 `__VEC_SCOPE__` 内写 MicroAPI |
| `tileLength = 2048` 硬编码 | 按活节点 + 平台 UB 动态求 |
| `RegTensor` 计入 UB 预算 | RegTensor 在寄存器，不算 UB |
| OpDef dtype 矩阵新增一行但 `ASCENDC_TPL_SEL` 不增 | 行数严格对齐，未实现的用 `if constexpr` stub |
| `scaleVal / zpVal` 标量写进 TilingData | 让 kernel 从 GM 经 `inQueueScale_` 取（PT 走 `DIST_BRC_*`；PC/PH 走 `DIST_NORM`）|
| 多 arch35 头各放 `#ifndef FOO\nconstexpr ...` 防护 | constexpr 是变量不是宏，宏防护无效；改 base 类单点定义 |
| `dav_3510` 用 `MicroAPI::Reciprocal` | 该 API 不存在；PT 用 host `1/scale` 标量、PC/PH 用 `Div<float, ZEROING>` 直接除 |
| kernel `*_regbase.h` 不 include `*_tiling_key.h` | codegen 解析不到 `ASCENDC_TPL_ARGS_DECL` → "couldn't infer D_T_X"；每份 kernel 头都 include |
| fp16 路径在 fp16 上直接 round | 升 fp32 → `CAST_RINT` → 反 cast 回 fp16 |
| mask 走 `fp32 → uint8` 一跳 | 走 `fp32 → int16 → half → uint8` 三跳，确保 mask ∈ {0, 1} |
| `Compare` 不做 256B padding 论证 | VL=64 对齐 → 256B 自动满足 |
| `blockFactor` 按 32B 对齐 | 按 VL=64 对齐（覆盖 32B）|
| 没小数据兜底 | `numel ≤ 4096` 走经验值 512 |
| PC/PH 把 scale 当 x 一样按 `baseN × baseLen` 加载 | scale 只占 `baseLen × sizeof(scale)`，跨 baseN 行复用 |
| 跨 baseN 行重复加载 scale/zp | scale/zp 在 lenBlk 层加载一次，内层 baseN 子行共用 |
| PH `ProcessParamOneLoop` 没有内层 baseLen 循环 | `ProcessInputLoop` 必须有 `blockLen / baseLen` 内层循环；漏掉时 `ubAxis=2` 路径静默丢输出 |
| CastTrait（RegLayout / RoundMode）凭印象写 | 对照 base 类一字不差复制；half ↔ fp32 用 `ZERO + UNKNOWN`，所有 round cast 用 `CAST_RINT` |
| 越界核读垃圾 | Process 第一行 `if (blockIdx >= numCore) return;`，必须存在 |
| float8 输出未关浮点溢出寄存器 | arch3510 + (hifloat8 / fp8_e4m3fn / fp8_e5m2) 输出时，Init 中 `SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL>(0)` |
| fake-quant 标量 `quantMin / quantMax` 用 `int` 直接 Compare fp | 进 kernel 前先 Cast 成 fp32 标量 |

---

## 十三、测试与验收关注点

| 维度 | 必测项 |
|---|---|
| **dtype** | x ∈ {fp16, fp32, bf16}；out 覆盖所有声明输出 dtype；mask = `bool` |
| **粒度** | PT + PC + PH 各至少 1 条；尾轴 < 32 时显式触发 PC_NDDMA |
| **对称/非对称** | 各覆盖 1 次（zp 全 0 / 非 0） |
| **shape** | 1D / 2D / 高维；含非对齐尾块；含空张量 |
| **数值边界** | x 含 ≥ qmax、≤ qmin 的元素以触发 clamp + mask=0；含 NaN/Inf（如允许） |
| **scale** | PT: 普通正数 / 极大 / 极小；PC: 每通道不同 scale |
| **精度** | fake-quant: fp32 rtol/atol ~ 1e-6；fp16 ~ 1e-3 |
| **mask 正确性** | 至少一条 100% 在范围内（mask 全 1）+ 至少一条全溢出（mask 全 0） |
| **dynamic 形状** | `DynamicShapeSupportFlag=true`，跑 dynamic shape ST |
| **多核** | `numel` 大到能用满 platformCores；`numel` 小到只用 1 个核 |

---

## 十四、与 mx 量化 kernel 的边界

| 项 | 静态量化（本文档）| 动态 MX 量化（[mx-quant-kernel.md](mx-quant-kernel.md)）|
|---|---|---|
| Compute 段数 | 1 段（Cast x → 算式 → Cast y） | 3 段（MaxExp / Scale / Data，模板 C 显式分段）|
| scale 来源 | GM 输入（外部传入）| kernel 内动态算（提共享指数 / E8M0 编码）|
| scale dtype | fp32 / bf16 | E8M0 (uint8) |
| scale UB 形态 | PT 32B 标量 / PC·PH 按 baseLen 段 | mx group 每 B 元素 1 个 E8M0，紧凑写出 |
| Cast 链 | 主路径单跳；y 端最多三跳 | 含 fp32 ↔ E8M0 编解码 + fp32 ↔ T 回程 |
| `__VEC_SCOPE__` 数量 | 1 个（整 Compute）| 通常 3 个（每段独立 scope）|

> **共性**：`__VEC_SCOPE__` 内三段写法（load+cast → 算 → cast+store）、CastTrait 集中、tileLength 动态化、VL=64 对齐、`UpdateMask` 尾段裁剪——这些 VF 化最优实践静态与动态共用。
