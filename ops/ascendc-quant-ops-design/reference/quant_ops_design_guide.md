# Quant 算子族通用设计指南（Ascend C / arch35）

> 适用范围：所有量化语义算子（real-quant、fake-quant、dynamic-quant、group-quant、per-tensor / per-channel / per-head / per-group）。
> 目标：固化 quant 族算子在 Ascend C registry-invoke 工程中的通用设计套路，作为后续单算子 DESIGN.md 的输入模板与决策依据。
> 主要参考：`ops-nn/quant/quantize`（核心套路）、`ops-nn/quant/fake_quant_affine_cachemask`（fake-quant + mask 旧版）、`ops-nn/quant/dynamic_quant`（动态量化）、`ops-nn/quant/ascend_quant` / `group_quant`（变体）。

---

## 0. 阅读路线图

| 你正在做什么 | 直接看哪一节 |
|---|---|
| 算子分类、定位本算子在族内的位置 | §1 |
| 选数学公式、Ascend C API | §2 |
| 设计 op_host (Def / Proto / Tiling) | §3、§4 |
| 切分 BlockDim / UB / Buffer | §5 |
| 设计 TilingKey 与 Kernel 模板 | §6 |
| 写 aclnn 接口 | §7 |
| 处理 arch35 / SocVersion 条件编译 | §8 |
| Fake-Quant 专项（含 mask 输出） | §9 |
| 验收/测试关注点 | §10 |
| 决策清单（写 DESIGN.md 时填空） | §11 |

---

## 1. 算子分类轴（Classification Axes）

写 DESIGN.md 第一件事：把目标算子在以下五条轴上各打一个点。

| 轴 | 取值 | 含义 / 影响 |
|---|---|---|
| **粒度** | per-tensor / per-channel / per-head / per-group | 决定 scale/zp 形状、是否需要 axis 属性、core/UB 切分策略 |
| **对称性** | symmetric / asymmetric | symmetric: zero_point 恒为 0 可省；asymmetric: 必传 zp |
| **静/动态** | static (scale/zp 是输入) / dynamic (在 kernel 内由 x 推出) | dynamic 需要先做 reduce(min/max) 再算 scale，TilingKey 多一维 |
| **fake / real** | real-quant: 输出低 bit；fake-quant: 输出仍是浮点，是 QAT 训练用 | fake-quant 通常多一个 `mask` 输出 + dequant 反向乘 scale |
| **输出 dtype** | int8 / uint8 / int4 / int32 / hifloat8 / float8_e4m3fn / float8_e5m2 / 同输入(float) | 影响 Cast 路径、round 模式、UB 字节预算、Tiling Key |

**判定示例**：

- `quantize`：per-tensor + per-channel + per-head 多支 / asymmetric(可选 zp) / static / real / 多种低 bit 输出
- `dynamic_quant`：per-tensor + per-channel / 可选对称 / **dynamic** / real / int8、int4
- `ascend_quant`：per-tensor / asymmetric / static（scale/offset 是 **Attr**，不是输入） / real / int8、int4
- `group_quant`：per-channel + `group_index` 张量 / static / real / int8、int4
- `fake_quant_affine_cachemask`：per-tensor / **asymmetric** / static / **fake** / 输出 `(y, mask)`

写在 DESIGN.md 的"语义与分类"一节即可锁定 §3–§8 的多数实现选择。

---

## 2. 核心数学与 API 模板

### 2.1 数学公式

**Real quant（输出低 bit）**：
```
q  = round(x / scale) + zero_point
y  = Clamp(q, quant_min, quant_max)            // 结果直接落到低 bit
```

**Fake quant（输出仍是 float，附带 mask）**：
```
q       = round(x / scale) + zero_point
mask    = (q >= quant_min) AND (q <= quant_max)        // bool / uint8
q_clip  = Clamp(q, quant_min, quant_max)
y       = (q_clip - zero_point) * scale                // 反量化回浮点
```

**Dynamic quant**：先在 UB 内做 `ReduceMax/ReduceMin(|x|)`，再
```
scale = (max - min) / (qmax - qmin)            // asymmetric
   or  max(|x|) / qmax                         // symmetric
zp    = qmin - round(min / scale)              // asymmetric
```
然后接入 real-quant 公式。

### 2.2 Ascend C 常用 API（按用途归类）

| 用途 | API | 备注 |
|---|---|---|
| 乘标量（除 scale） | `Muls(dst, src, 1/scale, count)` | 习惯把除法预先转倒数 |
| 加标量（加 zp） | `Adds(dst, src, zp, count)` | scalar zp 需先 Cast 成 float |
| 张量乘（per-channel scale） | `Mul(dst, x, scaleBuf, count)` | scale 已 broadcast 至 tile |
| 取整 | `Cast(int32, fp, RoundMode::CAST_RINT, count)` | round-half-to-even 默认 |
| 反 Cast | `Cast(fp, int32, CAST_NONE, count)` | 用于 fake-quant 回浮点 |
| 上下界裁剪 | `Maxs(dst, src, qmin, count)` / `Mins(dst, src, qmax, count)` | 比 Select 更廉价 |
| 生成 mask | `Compare(maskBuf, q, qmin, CMPMODE::GE, count)` 等 | 双侧用 AND 合并 |
| 条件选择 | `Select(dst, maskBuf, trueVal, falseVal, SELMODE_*, mask, repeat, params)` | |
| 流水同步 | `PipeBarrier<PIPE_ALL>()` | 计算 → 输出搬运之间必加 |
| 浮点溢出寄存器（arch3510 + float8） | `GetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL,..>()` / `SetCtrlSpr<...>()` | 见 §8 |

> ⚠️ Round 模式必须根据语义选择，不要省。PyTorch fake-quant 是 round-half-to-even（=CAST_RINT），与默认一致。

参考：
- `ops-nn/quant/fake_quant_affine_cachemask/op_kernel/fake_quant_affine_cachemask_fp32.h:105-146`（最完整的 fake-quant Compute）
- `ops-nn/quant/quantize/op_kernel/arch35/quantize.h:138-159`（CastTrait 选 round 模式）

---

## 3. op_host：OpDef 模板（quantize_def.cpp 范式）

每个 quant 算子的 `*_def.cpp` 都遵循同一骨架：

```cpp
class XxxQuant : public OpDef {
public:
    explicit XxxQuant(const char *name) : OpDef(name) {
        // 1) 输入：x（必）, scales（必/可选）, zero_points（可选）
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BF16, ...})
            .Format({ge::FORMAT_ND, ...})
            .AutoContiguous();
        this->Input("scale").ParamType(REQUIRED). ... ;
        this->Input("zero_point").ParamType(OPTIONAL). ... ;

        // 2) 输出：y（必）, 可能含 mask / scale（dynamic / fake）
        this->Output("y").DataType({...}).Format({...}).AutoContiguous();

        // 3) 属性：axis, quant_min, quant_max, dtype, fake_quant_enabled ...
        this->Attr("quant_min").Int();
        this->Attr("quant_max").Int();
        this->Attr("axis").AttrType(OPTIONAL).Int(1);

        // 4) AICore 配置：按 arch 分别 AddConfig
        OpAICoreConfig cfg950;
        cfg950.DynamicCompileStaticFlag(true)
              .DynamicRankSupportFlag(true)
              .DynamicShapeSupportFlag(true)
              .NeedCheckSupportFlag(false)
              .ExtendCfgInfo("opFile.value", "xxx_quant_apt");
        this->AICore().AddConfig("ascend950", cfg950);   // arch35 平台
    }
};
OP_ADD(XxxQuant);
```

**dtype 矩阵**：DataType 列表必须 **对齐 Format 长度**，列表越多变体越多，但每多一个就要在 Tiling/Kernel 端覆盖。先看 §1 分类轴再决定列表长度。

参考：`ops-nn/quant/quantize/op_host/quantize_def.cpp:19-203`、`ops-nn/quant/fake_quant_affine_cachemask/op_host/fake_quant_affine_cachemask_def.cpp:19-72`。

---

## 4. op_host：Proto / Infer

| Infer | 量化族通用做法 |
|---|---|
| **InferShape** | `y.shape = x.shape`；若有 `mask` → `mask.shape = x.shape`；dynamic 多输出 scale → per-tensor 是 `[1]`，per-channel 是 `[C]` |
| **InferDataType** | `y.dtype = Attr("dtype")`（如果是字符串属性，需要 map）；fake-quant 时 `y.dtype = x.dtype`；mask 固定 `bool` / `uint8`；dynamic scale 固定 `float32` |
| **InferShapeRange** | dynamic_shape 透传 |

`dtype` 属性是字符串时（如 `torch.qint8`），在 aclnn 层做映射；ge proto 层只暴露最终 `op::DataType`。

---

## 5. Tiling 设计

### 5.1 决策三件套

每个 quant 算子的 Tiling 都要回答三个问题：

1. **多核切谁**（BlockDim）：x 的哪一根/几根轴拆给核？
2. **UB 切几行/几列**（tileLength + baseN）：UB 一次能放多少元素？
3. **TilingKey 编几位**：哪些选择会影响 kernel 模板？

下面分粒度给出推荐套路。

### 5.2 BlockDim：多核切分

| 粒度 | 切分对象 | 例子 |
|---|---|---|
| **per-tensor** | 把 x 拉平后等分给核 | `quantize` per-tensor: `blockAxis=1`, `coreNum = min(numel/blockBase, platformCores)` |
| **per-channel** | 在 `merged_head × C` 二维上选 blockAxis（0 或 1） | `quantize` per-channel: `CalcTiling per-channel` 第 630-656 行；`baseN×baseLen` 双层 |
| **per-head** | 三维 `H0×axis×H2`，可单切或双切 | `quantize` per-head: `GetCoreNumDoubleCut` |
| **per-group** | 按 `group_index` 在 group 维度上切 | `group_quant` |
| **fake-quant per-tensor (旧版)** | 直接按 `headNum`（第 0 维）切 | `fake_quant_affine_cachemask_tiling.cpp:77-84`，简单但浪费在小 headNum 时 |

> 推荐：fake-quant 在 arch35 重做时，按 **拉平后的 numel** 切分，避免 headNum 小导致欠并行。

### 5.3 UB 切分（tileLength / baseN）

通用预算公式：

```
ubAvailable   = UB_SIZE - RESERVED_FOR_TMP
bytesPerData  = sum(每个常驻 buffer 的元素字节)
                = sizeof(xType) + sizeof(yType)           // in / out
                + sizeof(scaleType) + sizeof(zpType)      // per-tensor 占 1 个 block
                + tmp_int32 + tmp_fp32 + ...              // fake-quant 多
                + (double_buffer ? ×2 : ×1)
dataPerRepeat = 256 / sizeof(dominant_type)              // 向量指令对齐
tileLength    = align_down(ubAvailable / bytesPerData, dataPerRepeat)
```

参考常量：
- fake-quant fp32: `BYTES_PER_DATA_FP32 = 68`、`BYTE_REPEAT = 256`（`fake_quant_affine_cachemask_tiling.cpp`）
- fake-quant fp16: `BYTES_PER_DATA_FP16 = 46`
- dynamic_quant arch35 per-tensor + DB: `DB_REQUIRED_BYTES_SIZE = 14`

**per-channel 两级 UB**：当 `blockBase ≤ maxBase/2` 时改成 **行切（ubAxis=0, baseN=多行）**，否则单行 + `baseLen=列切`。见 `quantize_tiling_arch35.cpp:480-515`。

### 5.4 Buffer 规划

| Buffer | 谁需要 | 大小 | DoubleBuffer |
|---|---|---|---|
| `inQueueX` | 所有 | `baseN * baseLen * sizeof(xType)` | ✅ |
| `outQueueY` | 所有 | `baseN * baseLen * sizeof(yType)` | ✅ |
| `inQueueScale` | per-tensor: 1 block；per-channel: 同 baseLen | 视粒度 | ✅ |
| `inQueueZp` | 同上 | 视粒度 | ✅ |
| `outQueueMask` | **fake-quant** | `tileLength * sizeof(uint8_t)` | ✅ |
| `calcInt32Buf` | round 后存 int32 中间值 | `tileLength * 4` | ❌（临时） |
| `calcHf16Buf` / `calcFp32Buf` | Cast 中间 | `tileLength * sizeof(...)` | ❌ |
| `maskBuf` / `selectBuf` | fake-quant 比较结果 | `tileLength * sizeof(uint8_t)` | ❌ |
| `quantMinQueueBuf` / `quantMaxQueueBuf` | fake-quant 常量 | 1 个 block | ❌ |

> ⚠️ **必须把所有 buffer 字节加进 §5.3 的 bytesPerData**，否则 UB 越界。fake-quant fp32 单元素需要 ~68B，是 real-quant 的 2–3 倍。

### 5.5 Tail（尾块）

- `tailNum = numel % tileLength`
- 对 tail 做单独 `Compute(...)` + `tail mask` 即可，无需单独 TilingKey

---

## 6. TilingKey 与 Kernel 模板

### 6.1 TilingKey 编码原则

**只把"会改变 kernel 模板/代码路径"的维度编进 TilingKey**，纯参数化的（如 tileLength、coreNum、shape）放进 TilingData。

| 维度 | 编 / 不编 | 理由 |
|---|---|---|
| 粒度（per-tensor/channel/head/group） | ✅ | 不同模板 |
| 输出 dtype | ✅ | Cast trait 不同 |
| zero_point 类型（含 "无"） | ✅ | 是否做 Adds |
| symmetric/asymmetric | 通常 ✅ | symmetric 可省 zp 路径 |
| 是否 dynamic | ✅ | 多 reduce 步骤 |
| double-buffer on/off | 视情况 ✅ | buffer init 不同 |
| 是否有 smooth_scales | ✅（dynamic） | 多一根 Mul |
| coreNum / tileLength | ❌ | 走 TilingData |

### 6.2 编码套路

`GET_TPL_TILING_KEY(field1, field2, ...)` 把每个 field 占若干 bit，参考：
- quantize: `(mode, zeroPointType, divMode, roundMode, sqrtMode)` —— `quantize_tiling_arch35.cpp:695-701`
- dynamic_quant: `(useDb, quantMode, hasSmooth, isSymmetrical)` —— `dynamic_quant_tiling_arch35.cpp:83-90`
- fake_quant_affine_cachemask 旧版：直接用 1/2 表示 fp32/fp16，**不推荐** 新版仍这么写

新版 fake-quant 推荐：`(mode=PerTensor, dtype, zpType, hasMask)`，与 quantize 同一套 `TPL_*` 常量。

### 6.3 Kernel 入口分发

```cpp
extern "C" __global__ __aicore__ void xxx_quant(...) {
    GET_TILING_DATA(tilingData, tiling);
    if (TILING_KEY_IS(KEY_PER_TENSOR_FP32_ZP_INT32_HAS_MASK)) {
        QuantizePerTensor<float, int32_t, /*hasMask=*/true> op;
        op.Init(...); op.Process();
    } else if (TILING_KEY_IS(...)) { ... }
}
```

模板类放在 `op_kernel/arch35/xxx_per_tensor_regbase.h` 等头文件，**Regbase 风格**（寄存器常驻，arch35 推荐）。

---

## 7. op_api（aclnn）模板

### 7.1 接口签名

```cpp
aclnnStatus aclnnXxxQuant(
    const aclTensor *x,
    const aclTensor *scale,           // 可空时 nullptr
    const aclTensor *zeroPoint,       // 可空时 nullptr
    int64_t quantMin, int64_t quantMax,
    int64_t axis,
    bool fakeQuantEnabled,            // 仅 fake-quant
    aclTensor *out,
    aclTensor *mask,                  // 仅 fake-quant
    uint64_t *workspaceSize,
    aclOpExecutor **executor);
```

PyTorch 兼容算子保留 PyTorch 函数名风格，如 `_fake_quantize_per_tensor_affine_cachemask_tensor_qparams`。

### 7.2 必做的 Check

| Check | 内容 |
|---|---|
| `CheckNotNull` | 必填指针 |
| `CheckDtypeValid` | x ∈ {fp16, fp32, bf16}；scale 同；zp ∈ {int32, int8, uint8, bf16}；out 由 dtype Attr 决定；mask = bool |
| `CheckShape` | per-tensor: scale/zp 必须是 scalar (numel==1)；per-channel: numel == x.dim(axis)；out.shape == x.shape；mask.shape == x.shape |
| `CheckFormat` | ND（通过 `AutoContiguous` 处理非连续） |
| `CheckMathType` | quantMin < quantMax |
| `CheckEmptyTensor` | numel==0 直接返回，不走 kernel |

参考：`ops-nn/quant/fake_quant_affine_cachemask/op_host/op_api/aclnn_fake_quant_per_tensor_affine_cachemask.cpp:45-96`。

### 7.3 Workspace

- real quant: 16–32 MB（同步用）
- fake quant: 16 MB
- dynamic quant: 视 reduce 中间结果而定，留 32 MB 较稳

---

## 8. arch35 / SocVersion 条件编译

### 8.1 平台开关

`OpDef` 内：
```cpp
OpAICoreConfig cfg950;
cfg950.ExtendCfgInfo("opFile.value", "xxx_apt");
this->AICore().AddConfig("ascend950", cfg950);
```
> arch35 在内部对应 `ascend950`。

### 8.2 Kernel 端

```cpp
#if (__NPU_ARCH__ == 3510)
    int64_t ori = GetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL>();
    SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL>(0);     // float8 输出需要禁用 saturate
    // ... compute ...
    SetCtrlSpr<FLOAT_OVERFLOW_MODE_CTRL>(ori);
#endif
```
**仅 float8 / hifloat8 输出需要**，普通 fp16/fp32→int8/int32 不必。

### 8.3 Tiling 端

```cpp
auto soc = context->GetPlatformInfo()->GetSocVersion();
if (soc == SocVersion::ASCEND910) {
    // 旧平台 UB 预算
} else {
    // arch35 多预留 8000B（如 dynamic_quant SELECT_MODE_GE_ZERO_TMP_UB）
}
```

---

## 9. Fake-Quant 专项

放在最后单独一节，因为 fake-quant 是 quant 族里最容易写错的一类（多一个 mask、要回乘 scale、要正确产出 bool）。

### 9.1 语义对齐 PyTorch

PyTorch：`_fake_quantize_per_tensor_affine_cachemask_tensor_qparams(self, scale, zero_point, quant_min, quant_max) -> (out, mask)`
- `scale`、`zero_point` 都是 **scalar tensor**（shape `[1]`）
- `mask = (round(x/scale)+zp) ∈ [quant_min, quant_max]`，dtype = bool
- `out = (clamp(round(x/scale)+zp) - zp) * scale`，dtype 同 x

PyTorch 还有一个变体 `fake_quant_enabled`：当为 false 时 `out = x`、`mask = ones_like(x, bool)`。新算子建议显式接收这个参数。

### 9.2 mask 输出落盘

- UB 内用 `uint8_t` 写，DataCopy 到 GM 前不再 Cast；ge proto 声明 `DT_BOOL`，但二进制存储就是 1 byte，可以直通。
- `mask` queue 大小与 `tileLength` 对齐；尾块单独处理。

### 9.3 数值陷阱

| 陷阱 | 规避 |
|---|---|
| `round(x/scale)` fp16 精度不足，造成 mask 错位 | 内部一律 Cast 到 fp32 算，最后 Cast 回 yType |
| `scale` 为 0 / 极小 | aclnn 层校验 `scale > 0`，kernel 不再容错 |
| `quant_min/max` 类型 | 进 kernel 时存 fp32 标量；不要用 int 直接 Compare fp |
| `zero_point` 是 int32，但要参与 fp 运算 | Cast 成 fp32 再 Adds |
| mask 输出 dtype | `aclnn` 必须确认 out tensor dtype = `DT_BOOL`，shape = x.shape |

### 9.4 Tiling 关键点（重做版）

- **不要再用 `headNum` 作为唯一切分轴**，按 `numel` 拉平切（per-tensor），充分并行
- 双 buffer：x、y、mask 三个 queue 都开
- UB 预算预留：fp32 单元素 ~68B、fp16 单元素 ~46B，已含 mask + 中间 int32/fp32 + select buf
- TilingKey：`(dtype=fp16/fp32, hasZeroPoint=1, hasMask=1)`，至少 2 个 Key

---

## 10. 测试与验收关注点

| 维度 | 必测项 |
|---|---|
| **dtype** | x ∈ {fp16, fp32, bf16}；out 覆盖所有声明输出 dtype；mask 覆盖 bool |
| **粒度** | per-tensor + 至少一种 per-channel（如有） |
| **对称/非对称** | 各覆盖 1 次（zero_point 全 0 / 非 0） |
| **shape** | 1D / 2D / 高维；含非对齐尾块；含空张量 |
| **数值边界** | x 包含 ≥ qmax、≤ qmin 的元素以触发 clamp + mask=0 分支；包含 NaN/Inf（如允许） |
| **scale** | per-tensor: 普通正数 / 极大 / 极小（仍合法）；per-channel: 每通道不同 scale |
| **精度** | fake-quant: rtol/atol 参 `ops-precision-standard`（fp32 1e-6 / fp16 1e-3） |
| **mask 正确性** | 至少一条用例 100% 元素都在范围内（mask=全1）+ 至少一条全溢出（mask=全0） |
| **dynamic 形状** | dynamic_shape_support_flag=true，跑 dynamic shape ST |
| **多核** | numel 大到能用满 platformCores；numel 小到只用 1 个核 |

---

## 11. DESIGN.md 决策清单（写新算子时填空）

> 把以下 11 项写进 `operators/<op>/docs/DESIGN.md`，就完成了 quant 算子的设计冻结。

1. **算子族定位**：把 §1 五条轴各打一个点，列在表格里。
2. **语义对齐**：是否对齐 PyTorch / TF / 自定义？给出参考函数签名。
3. **输入/输出契约**：每个 tensor 的 name / dtype / shape / 可选性 / Format。
4. **属性列表**：name / type / 默认值 / 取值范围。
5. **数学公式**：从 §2.1 选一个，写出 final formula；标明 round 模式。
6. **Kernel API 路线**：Muls/Cast/Compare/... 流水图（伪代码即可）。
7. **多核切分策略**：BlockDim 怎么算，按 §5.2 选一个。
8. **UB 切分 & Buffer 表**：填 §5.4 的表 + §5.3 的 bytesPerData 计算。
9. **TilingKey 编码**：列出每个 field 的 bit 宽 + 含义。
10. **arch35 条件分支**：是否要 float overflow mode？SocVersion 分支？
11. **测试矩阵**：照 §10 把必测项打钩，给出 ST 用例 ID 列表。

---

## 12. 引用文件速查

| 类别 | 路径 |
|---|---|
| OpDef 模板 | `ops-nn/quant/quantize/op_host/quantize_def.cpp` |
| Tiling 主体（arch35） | `ops-nn/quant/quantize/op_host/arch35/quantize_tiling_arch35.cpp` |
| Tiling 模板常量 | `ops-nn/quant/quantize/op_kernel/arch35/quantize_tpl_def.h` |
| Kernel 入口 + 模板分发 | `ops-nn/quant/quantize/op_kernel/quantize_apt.cpp` |
| Kernel per-tensor | `ops-nn/quant/quantize/op_kernel/arch35/quantize_per_tensor_regbase.h` |
| Kernel per-channel | `ops-nn/quant/quantize/op_kernel/arch35/quantize_per_channel_regbase.h` |
| Kernel 基类 / CastTrait | `ops-nn/quant/quantize/op_kernel/arch35/quantize.h` |
| aclnn 接口 | `ops-nn/quant/quantize/op_api/quantize.cpp` |
| Fake-Quant 旧版（语义参考） | `ops-nn/quant/fake_quant_affine_cachemask/**` |
| Dynamic 参考 | `ops-nn/quant/dynamic_quant/op_host/dynamic_quant_tiling_arch35.cpp` |
| Group 参考 | `ops-nn/quant/group_quant/op_host/group_quant_def.cpp` |
| Ascend (attr-style) 参考 | `ops-nn/quant/ascend_quant/op_host/ascend_quant_def.cpp` |
