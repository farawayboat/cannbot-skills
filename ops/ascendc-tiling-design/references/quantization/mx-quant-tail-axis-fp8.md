# DynamicMxQuant 尾轴 + blockSize=32 + FP8：流水 / VF / Tiling 最佳实现参考

> **定位**：本文档是模板 C（尾轴 + blockSize=32）在 FP8(E4M3FN/E5M2) 输出场景下的实现级提炼，作为 mx 公式族「尾轴量化 + blockSize=32 + FP8」高频场景的**可直接照抄的最佳实现参考**，覆盖纯量化与「前置融合 + 量化」两类算子。
>
> **适用准入**：D3=动态 + D4=per-block + D5=mx-floor/mx-cublas + 量化轴=尾轴(-1) + blockSize=32 + y∈{fp8_e4m3fn, fp8_e5m2}。前置可叠加任意逐元素融合（gelu/silu/swish/激活+bias 等），融合段作为可插拔插槽，不影响量化主干。
>
> **与上层 summary 的关系**：[mx-quant-kernel.md](mx-quant-kernel.md) §4 描述模板 C 的"高层流程"；[mx-quant-tiling.md](mx-quant-tiling.md) §3 描述 host 切分；本文档描述 FP8 尾轴的"具体怎么写"——含完整 VF 代码 + AutoTiling 二维切核 + 前置融合插槽契约。
>
> **可信度**：本模式经含前置融合的尾轴 mx-quant 算子 100/100 ST 用例（2D/3D/4D/5-7D rank、fp16/bf16、min-tail/large-hidden/power-of-2 边界）全量精度验证通过。

---

## 一、整体流水（每个 UB tile）

```
Process() 双层循环（行 d0 × 列 d1，各分 normal/tail）
  └─ 每 tile：
       CopyIn(d0,d1,rowNum,colNum,colBlockNum)
         → [可选] ComputePreFusion(xLocal)        ◀ 前置融合插槽（见 §六）
         → ComputeMaxExpOCP(xLocal → maxExp)        ◀ VF：双搬 + 提指数 + block reduce
         → ComputeScaleOCP(maxExp → scale + recipScale)   ◀ VF：共享指数 → E8M0 + 1/scale
         → ComputeData(xLocal, recipScale → yLocal)        ◀ VF：x*recip → Cast fp8 → Pack
       CopyOut(d0,d1,rowNum,colNum,colBlockNum)
```

**插槽契约**：前置融合段（如有）输入是 `xLocal`(T 类型, fp16/bf16)，原位计算后**写回 `xLocal`(同 T 类型)**；后续三段 VF 量化主干对融合无感知，输入语义恒为「T 类型的待量化值」。无融合算子直接删除该段即可。

**关键不变量**：
- 1 个 (1×32) block ↔ 1 个 E8M0 scale 字节
- UB 列段按 **256 字节对齐**（sliceSize 单位），列 block 数补偶（mx E8M0 2-pack 硬约束）
- 三个 VF 段输入输出都按 **block 粒度** 串接，scale 不需要 post 重排（尾轴偶数 block 直写，对应 specifics §4.1 的 K100 直写条件）

---

## 二、Tiling 切分逻辑与参数

### 2.1 合轴

```cpp
rowNum = ∏ shape[0 .. rank-2]      // 倒数第二维及以上全部乘积
colNum = shape[rank-1]             // 尾轴长度（必须 % 32 == 0）
```

### 2.2 sliceSize 选择（核利用率自适应）

```cpp
sliceSize = 512;
if (rowNum * ceil(colNum / 512) <= totalCoreNum * 0.75)
    sliceSize = 256;               // 数据量小 → 用更细列段提升并行度
rowBlockLoopNum = rowNum;                       // 行向以 1 行为块
colBlockLoopNum = ceil(colNum / sliceSize);     // 列向以 sliceSize 为块
```

### 2.3 AutoTiling：(m, n) 二维切核搜索

```cpp
usedCoreNum = min(totalCoreNum, rowBlockLoopNum * colBlockLoopNum);
cutSet = FindSplitCombo(usedCoreNum);   // {1..⌈√used⌉} ∪ {used/m}
对每个 m∈cutSet（m≤rowBlockLoopNum, n=used/m≤colBlockLoopNum）：
    rowNormalBlockNum = ceil(rowBlockLoopNum / m)
    colNormalBlockNum = ceil(colBlockLoopNum / n)
    delta = rowNormalBlockNum * colNormalBlockNum   // 负载不均惩罚
    if m*n == used: 按整除情况修正 delta（四分支，整除→delta=0）
排序键 = (delta ↑, m ↑)   // delta 最小优先，再优先切 M
取 allTiling[0] → (rowTileNum=m, colTileNum=n)
```

`FindSplitCombo`：
```cpp
upbound = ceil(sqrt(usedCoreNum) + 1);
for m in [1, upbound): result.insert(m); result.insert(usedCoreNum / m);
```

### 2.4 切核后派生量

```cpp
rowNormalBlockNum = ceil(rowBlockLoopNum / rowTileNum)
colNormalBlockNum = ceil(colBlockLoopNum / colTileNum)
rowTileNum = ceil(rowBlockLoopNum / rowNormalBlockNum)   // 回算实际核数
colTileNum = ceil(colBlockLoopNum / colNormalBlockNum)
colNormalBlockNum = colNormalBlockNum * sliceSize / 256   // 归一到 256 单位
usedCoreNum = rowTileNum * colTileNum
rowTailLen = rowNum - rowNormalBlockNum * (rowTileNum - 1)
colTailLen = colNum - colNormalBlockNum * 256 * (colTileNum - 1)
```

### 2.5 maxUbBlockNum（UB 能容纳的 (1×32) block 数）

按 per-256 tile 字节预算反推，**带 DB（double buffer）**：

| buffer | 类型 | DB | 每 256-tile 字节 |
|---|---|---|---|
| inQueue (x) | T (fp16/bf16) | ×2 | 256 × 2 × 2 = `256 × BYTES_IN_DB`，BYTES_IN_DB=4 |
| outQueue (y) | uint8 (fp8) | ×2 | 256 × 1 × 2 = `256 × BYTES_OUT_DB`，BYTES_OUT_DB=2 |
| maxExpBuf | uint16 | ×1 | 8 × 2 = `8 × BYTES_MAX` |
| mxScaleQueue | uint8 | ×2 | 8 × 1 × 2 = `8 × BYTES_SCALE_DB` |
| recipScaleBuf | uint16 | ×1 | 8 × 2 = `8 × BYTES_INVSCALE` |
| **[融合插槽临时区]** N 个 fp32 中间 buffer | float ×N | ×1 | `256 × 4 × N`（N 由融合算法定，无融合 N=0）|

```
无融合:   per256 = 256*(4+2) + 8*(2+2+2)
带融合:   per256 = 256*(4+2 + 4*N) + 8*(2+2+2)        // N = 融合所需 fp32 临时 buffer 数
maxUbBlockNum = (ubSize / per256) * 8        // ×8 把 (1×256) 还原到 (1×32)
下限保护：maxUbBlockNum = max(maxUbBlockNum, 8)
```
> 融合插槽每多一个 fp32 临时 buffer，per-256 字节就 +1024，maxUbBlockNum 显著下降——融合算法必须在 tiling 阶段把 N 精确算进预算，否则 UB 欠分配导致 VEC 越界。
> dst_type 分支：FP4(40/41) 时 BYTES_OUT_DB=1；FP8(35/36) 时 =2。

### 2.6 TilingData 15 字段（镜像 `DynamicMxQuantTailAxisTilingData`）

```
tilingKey(=10/11/12 仅 scaleAlg 入低位) | ubSize | roundMode | blockSize(=32)
totalCoreNum | usedCoreNum | rowTileNum | colTileNum
rowNum | colNum | colNormalBlockNum | colTailLen
rowNormalBlockNum | rowTailLen | maxUbBlockNum
dstTypeMax(float) | invDstTypeMax(float)
```
> TilingKey 仅 `10 + scaleAlg`（scaleAlg=0→10），dtype 由 binary `DTYPE_X/DTYPE_Y` 编译宏区分，**不进 TilingKey**（避免实例数翻倍）。融合算法的 attr（如激活类型）也走编译宏或独立字段，不污染 TilingKey。

### 2.7 GM 偏移（kernel `GetGmParams`）

```cpp
coreColIdx = coreIdx % colTileNum;
coreRowIdx = coreIdx / colTileNum;
xGmOffset   = coreRowIdx*rowNormalBlockNum*1*colNum
            + coreColIdx*colNormalBlockNum*8*blockSize;
scaleColNum = ceil(ceil(colNum/blockSize)/2) * 2;          // E8M0 偶数对齐
scaleGmOffet= coreRowIdx*rowNormalBlockNum*1*scaleColNum
            + coreColIdx*colNormalBlockNum*8;
```

> **InferShape 必须与之一致**：scale shape = `x.shape[:-1]` + `SetDim(axis, ceil(n_block/2))` + `AppendDim(2)`，即 `(..., ceil(n_block/2), 2)`，逐行字节数 = `ceil(n_block/2)*2 = scaleColNum`。**禁止** `((n_block+2)//2)*2` 这种额外 +1 padding，会与 kernel 紧凑写出错位（实测 scale 通过率掉到 6-22%）。

---

## 三、VF / MicroAPI 实现（三段，逐段照抄）

> 全部在 `__VEC_SCOPE__` 内；`vfLen16 = VREG/2B`、`vfLen16Double = 2×`、`elementAfterReduce_ = VREG/UBBlock`。
> 命名空间隔离：自有算子改 `DynamicMxQuant` → `Ns<Op>`，**API 调用一字不改**。

### 3.1 ComputeMaxExpOCP（mx-floor，scaleAlg=0）

每 2 个 VF 长度双搬一次（`LoadAlign<DIST_DINTLV_B16>` 双寄存器解交织）：

```
LoadAlign<T, POST_UPDATE, DIST_DINTLV_B16>(vdExp0, vdExp1, xAddr, vfLen16Double)
if T==half:                                  // fp16 需先转 bf16 视图再取指数
    And(sel, x, INVALID_FLOAT16)             // 0x7c00 检测 inf/nan
    Compare<NE>(invalidMask, sel, INVALID_FLOAT16)
    Cast<bf16, half, TRUNC>(xBf16, x)
    And(expExtract, xBf16, MAX_EXP_FOR_BF16) // 0x7f80
    Select(expExtract, expExtract, MAX_EXP_FOR_BF16, invalidMask)
else (bf16):
    And(expExtract, x, MAX_EXP_FOR_BF16)
Max(vdMaxExp, expExtract0, expExtract1)
ReduceMaxWithDataBlock(vdMaxExp, vdMaxExp)   // block(=32)内 reduce → 每 block 1 值
StoreUnAlign<uint16, POST_UPDATE>(maxExpAddr, vdMaxExp, ureg, elementAfterReduce_)
循环外 StoreUnAlignPost(maxExpAddr, ureg, 0)
```

### 3.2 ComputeScaleOCP（共享指数 → E8M0 + 1/scale）

```
preMask = UpdateMask<uint16>(totalScaleInUB)
LoadAlign<uint16, POST_UPDATE>(vdMaxExp, maxExpAddr, vfLen16)
Compare<NE>(cmpInfNan, vdMaxExp, MAX_EXP_FOR_BF16)        // 0x7f80
Compare<LE>(invalidMask, vdMaxExp, f8Emax_)               // f8Emax_=FP8_E4M3_MAX_EXP(0x0400)/E5M2(0x0780)
Select(vdMaxExp, f8Emax_, vdMaxExp, invalidMask)
Sub(sharedExp, vdMaxExp, f8Emax_)
ShiftRights(scaleVal, sharedExp, SHR_NUM_FOR_BF16=7)      // 提 8 位指数 → E8M0
Select(scaleVal, scaleVal, MAX_EXP_FOR_FP8=0x00ff, cmpInfNan)
StoreAlign<uint16, POST_UPDATE, DIST_PACK_B16>(mxScaleAddr, scaleVal, vfLen32, preMask)
// 1/scale（bit 构造）：
Compare<NE>(zeroMask, sharedExp, 0)
Compare<EQ>(specialMask, sharedExp, BF16_EXP_BIAS=0x7f00)
Sub(halfScale, BF16_EXP_BIAS, sharedExp)
Select(halfScale, halfScale, NAN_CUSTOMIZATION=0x7f81, cmpInfNan)
Select(halfScale, halfScale, 0, zeroMask)
Select(halfScale, SPECIAL_EXP_THRESHOLD=0x0040, halfScale, specialMask)
StoreAlign<uint16, POST_UPDATE>(recipScaleAddr, halfScale, vfLen16, preMask)
```

### 3.3 ComputeData（x × 1/scale → fp8，4-way Cast layout）

```
LoadAlign<T, POST_UPDATE, DIST_DINTLV_B16>(vdExp0, vdExp1, xAddr, vfLen16Double)
LoadAlign<uint16, POST_UPDATE, DIST_E2B_B16>(halfScale, recipScaleAddr, elementAfterReduce_)
                                              // E2B：每 block 1 个 recip 广播到 32 lane
if T==half:
    Cast<float,half,ZERO>(z), Cast<float,half,ONE>(o)   // 解交织两半
    Cast<float,bf16,ZERO>(fScale, halfScale)
    Mul(z, z, fScale); Mul(o, o, fScale)   (vdExp0/1 各一组)
else (bf16):
    Mul(vdExp, vdExp, halfScale)            // bf16 直接乘
    Cast<float,bf16,ZERO/ONE>(z/o)
Cast<U,float,castTrait32to8{0/1/2/3 layout, SAT, RINT}>(fp8_0..3)  // 4 路 RegLayout
Add(uint8 视图：fp8_0 += fp8_1, += fp8_2, += fp8_3)   // 4 路合并
StoreAlign<int8, POST_UPDATE, DIST_NORM_B8>(yAddr, fp8, vfLen16Double, mask)
```

### 3.4 Compute 调度（scaleAlg 分发）

```cpp
ubFactorColBlockNum = ceil(ubFactorColBlockNum, 2) * 2;   // 列 block 补偶（E8M0 2-pack）
totalBlockNum = ubFactorRowBlockNum * ubFactorColBlockNum;
LoopNum2VF    = ceil(totalBlockNum, elementAfterReduce_);  // 双搬 256 个 x
LoopNum1VF    = ceil(totalBlockNum, vfLen16);              // 单搬 128 个 max
[可选] ComputePreFusion(xLocal, totalBlockNum * blockSize);  // 前置融合插槽（§六）
if constexpr (SCALE_ALG == 0) { ComputeMaxExpOCP; ComputeScaleOCP; }
else if (SCALE_ALG == 1)      { ComputeMaxExpcuBLAS; ComputeScalecuBLAS; }  // 见 specifics §6.3
ComputeData;
```

---

## 四、CopyIn / CopyOut 关键点

- **CopyIn 补 Pad**：列 block 数为奇数时先 `Duplicate<T>(xLocal,0,...)` + `V_MTE2` 同步，再 `DataCopyPad`；`padRightNum = (col%32>16) ? 32-col%32 : 16`（保证补到 32 对齐）。
- **CopyOut scale**：`DataCopyPad<uint8_t, PaddingMode::Compact>`，`blockLen = ubFactorColBlockNum + scaleIsNotOdd`，`dstStride = scaleColNum_ - blockLen`（按 scaleColNum 行跨度写出）。
- **CopyOut y**：fp8 按 uint8 视图，`srcStride = scaleIsNotOdd`，`dstStride = (colNum - ubFactorColNum)`。

---

## 五、踩坑速查（实测验证）

| 现象 | 根因 | 处理 |
|---|---|---|
| 编译 `use of undeclared identifier 'ops'` | 参考实现使用了 `ops::CeilDiv` / `ops::FloorDiv` 等私有命名空间工具函数，自有工程无此命名空间 | 在自有 common.h 内本地定义 `CeilDiv` / `FloorDiv`；只 include Ascend C 标准头 `kernel_operator.h`，不引参考工程的私有 platform 头 |
| 编译 `use of undeclared identifier 'platform'` | 参考用 `platform::GetVRegSize()` / `platform::GetUbBlockSize()` 私有 API | 改用 Ascend C 标准宏 `AscendC::VECTOR_REG_WIDTH` / `UB_BLOCK_SIZE` |
| scale 通过率 6-22%，y 100% | InferShape / 标杆的 scale 末维公式与 kernel `scaleColNum_` 不一致（行宽错位） | 三方统一为 `ceil(n_block/2)*2` 字节/行，InferShape = `(..., ceil(n_block/2), 2)` |
| 个别 shape y/scale 整体偏 1 档（如某些输入区间 E8M0 全差 1）| 前置融合在 fp32 域算完后 `Cast<T>` 回 fp16/bf16 才提共享指数；当融合输出落在 2 的幂边界附近，RNE 舍入跨界使共享指数 ±1 | 这是 kernel 真实语义（**T 精度的量化**，不是 fp32 量化）；标杆必须重现 `fp32→T→fp32` 回程，否则误判精度 fail。**任何前置融合算子通用** |
| ttk 并发跑偶发 `OPTILING_FAILURE`（C++ tiling 实际成功） | 测试框架 Python parse 在多进程下偶发竞争 | 串行或单用例独立复跑确认，非算子缺陷 |

---

## 六、前置融合插槽（通用复用契约）

任意「逐元素融合 + 尾轴 mx 量化」算子（gelu/silu/swish/激活+bias/RMSNorm 等）均可在本模式上叠加一个 `ComputePreFusion` 段，约束如下：

| 维度 | 契约 |
|---|---|
| **输入/输出** | 原位：读 `xLocal`(T)，写回 `xLocal`(同 T 类型)。后续 VF 量化主干零改动。 |
| **实现方式** | 推荐高层 AscendC API（`Cast`/`Muls`/`Mul`/`Adds`/`Erf`/`Exp`...）在 fp32 临时区算，末尾 `Cast<T,float,CAST_RINT>` 写回 xLocal。避免在量化 VF 段内手写融合，降低耦合。 |
| **fp32 临时区** | 融合算法需要 N 个 `float` 中间 buffer，**必须**在 §2.5 maxUbBlockNum 公式里把 N 计入 per-256 预算（每个 +1024 字节/256-tile），否则 UB 欠分配。 |
| **精度语义** | fp32 算完 cast 回 T，再被量化提指数——量化精度是 **T 精度**而非 fp32 精度。标杆/golden 必须重现该回程（见 §五第 4 行），这是所有前置融合算子的通用精度基准约定，与具体融合公式无关。 |
| **编译期分发** | 融合的算法选择（激活类型/是否带 bias 等）走 binary 编译宏或模板参数，**不进 TilingKey**。 |

> 纯 DynamicMxQuant（无融合）：删除 `ComputePreFusion` 段 + 全部 fp32 临时 buffer，maxUbBlockNum 公式回到 `256*(4+2)+8*6`，其余完全不变。

---

## 七、其他维度增量裁剪

| 目标算子特征 | 在本模式上的增量 |
|---|---|
| scaleAlg=1 (mx-cublas) | 增 `ComputeMaxExpcuBLAS/ComputeScalecuBLAS`（cuBLAS 风格 calcMode=3 分支，公式参见 [mx-quant-kernel.md](mx-quant-kernel.md) §3 模板 B-大尾 内的 `ComputeScaleCuBlas`），TilingKey 加 11 |
| y=fp8_e5m2 | `f8Emax_=FP8_E5M2_MAX_EXP`，`dtypeMax=FP8_E5M2_MAX`；其余不变 |
| y=fp4_*（非本文档范围）| 不复用本尾轴模板；走模板 B-小尾 4Optimize 特化（见 [mx-quant-kernel.md](mx-quant-kernel.md) §2 + [mx-quant-tiling.md](mx-quant-tiling.md) §2.3 B-小尾）|
| blockSize≠32 / 非尾轴 | 不适用本特化；回模板 A 通用路径（TilingKey 100-121，见 [mx-quant-tiling.md](mx-quant-tiling.md) §1）|
