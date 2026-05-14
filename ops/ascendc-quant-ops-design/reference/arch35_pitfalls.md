# arch35 / DAV_3510 MicroAPI 实施陷阱（编译期 / 链接期）

> 适用范围：arch35 regbase kernel 开发中遇到的**潜伏编译/链接错误**。这些错误大多在单 TilingKey 路径正常但扩展到多 dtype / 多模板实例时才显现。
> 实战来源：`operators/fake_quant_affine_cachemask/` 在引入 fp16 路径与多 PER_MODE 模板后逐一踩出来。

---

## 1. CastTrait 的 RegLayout / RoundMode 必须按 dtype 对查

CastTrait 不是"魔法常量"——`vcvt(f162f32)` / `vcvt(f322f16)` / `vcvt(f322s32)` 等具体指令在 dav_3510 上对 `RegLayout` 和 `RoundMode` 有 **static_assert** 检查。错配字段值会触发：

```
static assertion failed: vcvt(f162f32): unsupported reg layout / round mode
```

### ✅ 必须以 quantize.h 现网值为准

```cpp
// ✅ half → fp32 （RegLayout::ZERO + RoundMode::UNKNOWN）
static constexpr CastTrait CAST_TRAIT_HALF_TO_FP32 = []() {
    CastTrait t;
    t.regLayout = AscendC::MicroAPI::RegLayout::ZERO;
    t.satMode   = AscendC::MicroAPI::SatMode::NO_SAT;
    t.roundMode = AscendC::MicroAPI::RoundMode::UNKNOWN;   // ← 不是 CAST_RINT
    t.maskMode  = AscendC::MicroAPI::MaskMergeMode::ZEROING;
    return t;
}();

// ✅ fp32 → int32 banker's rounding
//    regLayout = UNKNOWN, roundMode = CAST_RINT
```

### ❌ 反模式

| 字段 | ❌ 错值 | ✅ 应取 |
|---|---|---|
| half↔fp32 的 `regLayout` | `UNKNOWN` | `ZERO` 或 `ONE` |
| half↔fp32 的 `roundMode` | `CAST_RINT` / `CAST_NONE` | `UNKNOWN` |
| fp32→intN 的 `roundMode` | `CAST_NONE`（默认截断） | `CAST_RINT`（PyTorch round-half-to-even） |
| fp8 输出的 `satMode` | `NO_SAT` | `SAT` |

### 排查路径

报错先打开 `ops-nn/quant/quantize/op_kernel/arch35/quantize.h:138-159`，把对应方向的 CastTrait 字段一字不差复制；不要凭印象写。

---

## 2. dav_3510 不存在的 MicroAPI

部分常用算子在 dav_3510 上**没有**直接 MicroAPI 实现，需要换路径：

| 想用的 API | dav_3510 状态 | 替代 |
|---|---|---|
| `MicroAPI::Reciprocal(vregInv, vregS, mask)` | 不存在 | `MicroAPI::Div<float, ZEROING>(vregF, vregX, vregS, mask)` 直接除 |
| `MicroAPI::Rsqrt` | 视版本 | `Reciprocal(Sqrt(...))` 或直接 `Div(1, ...)` |
| `MicroAPI::Erf` | 不存在 | 多项式逼近或退到标量级 API |

### 选型权衡

- **per-tensor 标量 `1/scale`**：host 端一次性算成 `invScale` float，VF 内 `Muls(F, X, invScale)`，**不**碰 `Reciprocal`
- **per-channel 向量 scale**：用 `Div(F, X, S)` 直接除，吞吐与 `Reciprocal + Mul` 接近；不要因为想"省一条指令"去写不存在的 API

---

## 3. namespace-scope `constexpr` 用 `#ifndef` 防护无效

多个 arch35 头文件想各自"防御性"定义 `constexpr int32_t FQ_BUFFER_NUM = 2;`，常见错误写法：

```cpp
// ❌ 在多个 .h 文件中各放一份
#ifndef FQ_BUFFER_NUM
constexpr int32_t FQ_BUFFER_NUM = 2;
#endif
```

C++ `#ifndef` 防护的是**宏**，但 `constexpr` 是**变量**，宏检查不到变量名 → 多个 TU 同时 include 时仍触发 **namespace-scope 重定义**。

### ✅ 正确做法

| 方案 | 适用 |
|---|---|
| **单点定义**：只在最早被 include 的头（如 `*_per_tensor_regbase.h` 或专用 `*_base.h`）里写一次；其它头**不要重复声明** | 推荐 |
| 用 `inline constexpr`（C++17） | 若编译器支持，可放多份 |
| 用宏 `#define FQ_BUFFER_NUM 2` | 不推荐（无类型） |

实战教训：本工程曾在 3 个 arch35 头里分别写 `#ifndef FQ_BUFFER_NUM constexpr ...`，单 TilingKey 时只 include 一份不出错，扩到多模板后必报"redefinition"。

---

## 4. Kernel 头必须 include `*_tiling_key.h`

报错：

```
error: couldn't infer template argument 'D_T_X'
```

### 根因

`__global__` kernel 入口（`*_apt.cpp`）上的 `ASCENDC_TPL_ARGS_DECL(...)` 是 host 端 codegen 解析模板参数的入口；如果 kernel 头（如 `*_regbase.h`）**没有** `#include "*_tiling_key.h"`，codegen 在解析时找不到对应的 `ASCENDC_TPL_DATATYPE_DECL`，模板推导失败。

### ✅ 正确做法

每个 arch35 kernel 头都加上：

```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "fake_quant_affine_cachemask_tiling_data.h"
#include "fake_quant_affine_cachemask_tiling_key.h"   // ← 必须
#include "fake_quant_affine_cachemask_base.h"
```

不是写写就行——`*_apt.cpp` 也要在 `#if (__NPU_ARCH__ == 3510)` 内 include 这一份。

---

## 5. OpDef dtype 矩阵与 ASCENDC_TPL_SEL 严格行对齐

OpDef 中 `Input/Output.DataType({...})` 列出 N 行 dtype 矩阵 → 对应 `ASCENDC_TPL_SEL` **必须**有 N 行实例（或 N × M_perMode 行）。少一行 codegen 会缺实例 → 链接期 undefined reference；多一行编译时找不到 OpDef 入口。

### 实操规则

- 迭代一只实现 1 个 dtype 组合时，其它 N-1 行仍要写 ASCENDC_TPL_SEL **stub 实例**（kernel 内 `if constexpr` no-op 兜底）
- 引入 PER_MODE 多值后，TPL_SEL 行数 = `dtype_组合数 × perMode_数`
- 修改 OpDef dtype 矩阵后**立刻**同步 TPL_SEL，否则远期 debug 难度极高

---

## 6. 排查 Checklist（编译失败时按顺序过一遍）

| 现象 | 优先检查 |
|---|---|
| `static assertion failed: vcvt(...)` | CastTrait RegLayout / RoundMode（对照 quantize.h） |
| `'MicroAPI::Reciprocal' is not a member of ...` | API 在 dav_3510 是否存在；用 Div 替代 |
| `redefinition of 'constexpr ...'` | 多 TU include 同一 namespace-scope constexpr；改单点定义 |
| `couldn't infer template argument 'D_T_X'` | kernel 头未 include `*_tiling_key.h` |
| `undefined reference to fake_quant_affine_cachemask<...>` | TPL_SEL 行数与 OpDef dtype 矩阵不对齐；或缺少模板实例 |
| `opbuild op_build: No such file or directory` | CANN 安装包内 `tools/opbuild/op_build` 缺失，环境问题非代码问题 |

---

## 7. 现网参考

| 陷阱 | 参考 |
|---|---|
| CastTrait 各方向标准值 | `ops-nn/quant/quantize/op_kernel/arch35/quantize.h:138-159` |
| dav_3510 实际可用 MicroAPI 集合 | `ops-nn/quant/quantize/op_kernel/arch35/quantize_per_channel_regbase.h`（看里面用到的 API 即基线） |
| TilingKey 头 + apt 入口 + base 头联合模板 | `ops-nn/quant/quantize/op_kernel/quantize_apt.cpp` + `quantize_tiling_key.h` |

---

## 8. per-head kernel 必须有内层 baseLen 循环（运行时精度 bug）

> 来源：`operators/fake_quant_affine_cachemask/op_kernel/arch35/fake_quant_affine_cachemask_per_head_regbase.h` 重构后发现。

### 问题描述

`ProcessParamLoop`（中层 dim1 按 baseN 分批）调用 `ProcessParamOneLoop` 时，若**缺少内层沿 dim2/baseLen 的 len 循环**，每批次只处理前 `baseLen` 列，剩余列被 `xOff += baseN * dim2_` 直接跳过，**静默丢失输出**。

```cpp
// ❌ 缺 len 循环：只处理了第一个 baseLen 列段
for (int64_t i = 0; i < fullLoops; ++i) {
    ProcessParamOneLoop(baseN_, sOff, xOff);  // ← xOff 固定在列 0
    sOff += baseN_;
    xOff += baseN_ * dim2_;  // ← 直接跳到下一批次行，中间列全丢
}

// ✅ 正确：外层 n 批次 × 内层 len 段
for (int64_t i = 0; i < fullLoops; ++i) {
    for (int64_t lenIdx = 0; lenIdx < lenLoopNum; ++lenIdx) {
        ProcessParamOneLoop(baseN_, baseLen_, sOff, xOff + lenIdx * baseLen_);
    }
    if (lenLoopTail > 0) {
        ProcessParamOneLoop(baseN_, lenLoopTail, sOff, xOff + lenLoopNum * baseLen_);
    }
    sOff += baseN_;
    xOff += baseN_ * dim2_;
}
```

### 触发条件

tiling 选出 `ubAxis=2`（`blockLen_ > maxBase / 2`，即 N 维度很大）时，`baseLen_ < dim2_`，内层循环有多次迭代，bug 才暴露。

当 `ubAxis=0` 或 `ubAxis=1` 时 `baseLen_ >= dim2_`，len 循环只有 1 次（全列一次装完），当前代码碰巧正确。**这也是 bug 长期潜伏的原因**：小 N 的 ST 用例不覆盖 ubAxis=2 路径。

### ProcessParamOneLoop 签名必须带 curLen

修复后函数签名增加 `curLen` 参数（尾段时 `< baseLen_`），内部所有 `baseLen_` 换为 `curLen`（DataCopyExtParams 的 blockLen、srcStride/dstStride、ComputeRow 的元素数）；UB 内行 stride 仍用 `baseLen_`（按预分配大小寻址）：

```cpp
__aicore__ inline void ProcessParamOneLoop(
    int64_t nLoopLen, int64_t curLen,   // ← 新增 curLen
    int64_t sOff, int64_t xOff)
{
    // DataCopyExtParams 使用 curLen，不是 baseLen_
    DataCopyExtParams xParams{blockCount, (uint32_t)(curLen * sizeof(T)), srcStride, 0, 0};
    ...
    // UB 行寻址仍用 baseLen_（预分配步长）
    int64_t rowOff = n * baseLen_;
    ComputeRow(curLen, scaleVal, zpVal, xBatch[rowOff], yBatch[rowOff], mBatch[rowOff]);
}
```

### ST 覆盖要点

新增用例需覆盖 `dim2 > maxBase` 的场景（触发 ubAxis=2），例如：
- shape `[2, 4, 256]`，axis=1 → dim2=256，maxBase 通常 ~100，确保 ubAxis=2
- 或直接在 UT 中构造 `baseLen=64, blockLen_=256` 验证 len 循环次数
