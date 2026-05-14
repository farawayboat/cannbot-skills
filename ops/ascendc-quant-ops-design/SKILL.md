---
name: ascendc-quant-ops-design
description: Ascend C 量化算子族开发补充技能。**准入条件：目标平台是 arch35 / ascend950 + 正在开发 quant 类算子**（新开发或从其他平台迁移均适用）。覆盖 regbase VF 化（__VEC_SCOPE__ + MicroAPI）、静态/动态量化 Tiling 三类场景切分、arch35 编译陷阱、Tiling 函数拆分模式等 arch35 专项知识。
---

# Ascend C 量化算子族开发指南（arch35 / ascend950 专项）

> **准入条件**：目标平台是 **arch35 / ascend950**，且正在开发 **quant 类算子**（real-quant、fake-quant、dynamic-quant，新开发或从旧平台迁移均适用）。
>
> 不满足准入条件时不触发本技能。通用 Tiling 方法论走 `ascendc-tiling-design`，标量级 API 用法走 `ascendc-api-best-practices`，工程目录结构走 `ascendc-registry-invoke-template`。

---

## 工作流

本技能在 `ops-registry-invoke-workflow` 主流程的基础上，**前置一个分类问诊步骤**，确认算子子分类后再加载对应 reference。quant 子分类直接决定 Tiling 策略和 kernel 路径，跳过此步骤会导致加载错误的 reference。

---

### Step 0：分类问诊（⛔ 必须在设计前完成，需用户确认）

收到 quant 算子开发请求后，**先不看 reference**，向用户依次确认以下 4 个问题，并将答案汇总展示让用户确认，确认后再进入 Step 1：

```
Q1. 量化时机（决定静态 vs 动态路径）
    A: 静态量化 — scale/zero_point 是外部输入 tensor（训练后固定）
    B: 动态量化 — scale 在算子内部由 reduce 计算得出

Q2. 量化粒度（决定 Tiling 切分类型，以下为完整枚举）
    静态量化（scale 外部输入）：
    A: per-tensor  — 整个 tensor 共用 1 个 scale（scale.numel == 1）
    B: per-channel — 尾轴量化，scale.shape = [x.shape[-1]]，即 axis == rank-1
    C: per-head    — 非尾轴量化，scale.shape = [x.shape[axis]]，axis ≠ rank-1
                     （含 per-group 中 axis 在中间轴的场景）
    动态量化（scale 内部 reduce 计算）：
    D: per-token   — 按行 reduce，每行 1 个 scale（axis == last dim，scale 在算子内算出）
    E: per-channel — 按列 reduce，每列 1 个 scale（动态版 per-channel）

Q3. 计算公式（决定 kernel Compute 路径）
    A: real-quant    — 输出整数：y = clamp(round(x / scale) + zp, qmin, qmax)，out dtype = int8/uint8
    B: fake-quant    — 输出浮点：y = (clamp(round(x/scale)+zp, qmin, qmax) - zp) × scale，out dtype = fp16/fp32
                       + mask 输出（bool tensor，标记是否在量化范围内）
    C: dequantize    — 逆量化：y = (x - zp) × scale，int → float
    D: smooth-quant  — 带通道缩放预处理：x' = x × smooth_scales，再做 real-quant

Q4. 输入/输出 dtype 组合（决定 TilingKey 实例数和 CastTrait 分支）
    列出：x dtype、scale dtype、zp dtype（可选）、out dtype
    例：fp16 → int8，scale fp32，无 zp
```

**确认格式**（向用户展示后等待确认）：
```
算子分类确认：
  量化时机: 静态量化（scale 外部输入）
  量化粒度: per-channel（axis=N，scale.numel = x.shape[axis]）
  计算公式: fake-quant（浮点输出 + bool mask）
  dtype 组合: x=fp16/fp32, scale=fp16/fp32, zp=int32/fp16/fp32, out=fp16/fp32, mask=bool

以上是否正确？如有偏差请指正，确认后进入方案设计。
```

---

### Step 1：按分类加载 reference

分类确认后，按以下映射表**只加载当前分类需要的 reference**：

| 分类组合 | 加载 reference | 核心关注点 |
|---|---|---|
| **静态 + per-tensor** | `quant_ops_design_guide` §3–§6<br>`tiling_dynamic`<br>`static_quant_tiling_analysis` §3.1, §4.2 | PT 分核按 cacheLine；UB 活节点 = inX+outY+outMask+fixed64B |
| **静态 + per-channel（尾轴）** | 同上 + `per_channel_two_modes`<br>`static_quant_tiling_analysis` §3.2, §4.3 | 选 Transpose vs Native；blockAxis=0/1 竞争；baseN×baseLen 二维 tile |
| **静态 + per-head（非尾轴）** | 同上<br>`static_quant_tiling_analysis` §3.3, §4.4, §9 | 三轴枚举；TilingResult 结构体；内层 len 循环不能漏 |
| **动态 + per-token/tensor** | `quant_ops_design_guide` §3–§6<br>`dynamic_quant_tiling_analysis` §1–§2 | reduce 融合；UB 三路决策；Workspace 规划 |
| **动态 + per-channel** | 同上 + `dynamic_quant_tiling_analysis` §3 | 三档模板（fullload/recompute/splitm）选型 |
| **fake-quant（任意粒度）** | 上方对应粒度的 reference<br>+ `quant_ops_design_guide` §9 | mask 链路三跳 cast；fake-quant 公式 round→clamp→dequant |
| **smooth-quant** | 上方对应粒度的 reference<br>+ `dynamic_quant_tiling_analysis` §4 | smooth_scales 预处理融合位置 |

---

### Step 2：阶段推进（reference 已定，走主流程）

| 主流程阶段 | 核心交付 | 用户确认点 |
|---|---|---|
| **1.3 详细设计** | OpDef dtype 矩阵、TilingKey 实例数、TilingData 字段、Tiling 函数拆分方案 | ⛔ CP2 前展示设计摘要让用户确认 |
| **1.3R 方案评审** | `quant_ops_design_guide` §11 的 11 项决策清单 | 评审报告状态 = ✅ 后才进入开发 |
| **迭代一：骨架** | arch35 VF 骨架（`vf_microapi_patterns` 全文）；CastTrait 集中定义 | A1 编译通过 |
| **迭代二：扩 dtype** | 新增 UBLiveNodeProfile 条目 + CastTrait 分支 | UT 通过 |
| **迭代三：全量** | 按分类完成 per-channel/per-head kernel | ST 100% |
| **编译失败** | `arch35_pitfalls`（按报错类型直接定位） | — |
| **3.1 性能验收** | `tiling_dynamic` §8 实测 UB 利用率 | 达标后进入上库 |

---

## 与其他技能的协作边界

| 技能 | 本技能 vs 对方 |
|---|---|
| `ascendc-tiling-design` | 对方给通用 Tiling 方法论（多核切分原则、UB 规划框架）；本技能给 quant 族在 arch35 上的**具体数值**（bytesPerElem 表、TilingResult 结构体、三类场景判断树） |
| `ascendc-api-best-practices` | 对方给标量级 API（`AscendC::Muls/Adds/Cast`）用法；本技能给 arch35 的 **MicroAPI / VF** 等价写法，以及哪些 API 在 dav_3510 上不存在 |
| `ascendc-registry-invoke-template` | 对方给工程目录结构和 CMakeLists；本技能不重复，专注 arch35 quant 算子的**计算逻辑** |
| `ascendc-precision-debug` | mask byte 异常 / Cast round 模式漂移走对方；本技能 `arch35_pitfalls` 给编译期 CastTrait 字段陷阱和运行时 len 循环缺失定位 |
| `ascendc-performance-best-practices` | 对方给通用性能经验；本技能补 quant 族实测见效的两条：VF 化 + tileLength 动态化 |

---

## 核心结论速查（必看）

### A. VF 化（`__VEC_SCOPE__` + MicroAPI）

- arch35 / ascend950 上 Compute 路径**必须** VF 化；标量级 `AscendC::{Muls,Adds,Cast,Maxs,Mins,Compare,Select,Mul,Add,Sub,Div}` 全部替换为 `AscendC::MicroAPI::*`
- 骨架：`__VEC_SCOPE__ { RegTensor + MaskReg + UpdateMask 循环 }`
- per-tensor 标量优化：scale/zp/qmin/qmax host 端 cache 成 `float`，VF 内当标量传，省 per-element 加载
- mask 链路：`CompareScalar(GE) + CompareScalar(LE) + Select(1/0)` → `fp32→int16→half→uint8` cast 链落 `DT_BOOL`
- CastTrait 集中到 `*_base.h`，仿 `quantize.h` 风格
- 详见 [vf_microapi_patterns.md](reference/vf_microapi_patterns.md)

### B. tileLength 动态化

- ❌ 禁止 `constexpr TILE_LENGTH = 2048;` 这类 magic number
- ✅ `UBLiveNodeProfile[]` 结构化活节点（`bytesPerElem × dbFactor + fixedBytes`）
- ✅ `tileLength = floor_to_VL((ubSize - fixedBytes - 1024) / bytesPerElem)`
- ✅ 小数据兜底：`totalNum ≤ 4096` → `tileLen = 512`
- ✅ `blockFactor` 按 VL=64 对齐（不是 32B）
- ✅ VF 内 `RegTensor` **不占 UB**，不计入 bytesPerElem
- 详见 [tiling_dynamic.md](reference/tiling_dynamic.md)

### C. TilingData 约定

- `scale` / `zp` 标量值**不存**进 TilingData，让 kernel 从 GM 取 → per-channel 平滑扩展
- `axis` 即使 per-tensor 不用也保留占位 → 多 TilingKey 共享同一结构体
- `tileLength` 必写，VL 对齐
- 见 [tiling_dynamic.md §6](reference/tiling_dynamic.md)

---

## 反模式清单

| ❌ 反模式 | ✅ 正确做法 |
|---|---|
| arch35 Compute 写标量级 API，事后重构成 VF | 一开始就在 `__VEC_SCOPE__` 内写 |
| `tileLength = 2048` 硬编码 | 按活节点 + 平台 UB 动态求 |
| RegTensor 计入 UB 预算 | RegTensor 在寄存器，不算 UB |
| OpDef dtype 矩阵新增一行但 ASCENDC_TPL_SEL 不增 | 行数严格对齐，未实现的用 `if constexpr` stub |
| scaleVal / zpVal 标量写进 TilingData | 让 kernel 从 GM 经 inQueueScale 取 |
| fp16 路径在 fp16 上直接 round | 升 fp32 → CAST_RINT → 反 cast 回 fp16 |
| mask 走 fp32→uint8 一跳直 Cast | 走 fp32→int16→half→uint8 三跳，确保 ∈ {0,1} |
| Compare 不做 256B padding 论证 | 按 VL=64 对齐自动满足 |
| blockFactor 按 32B 对齐 | 按 VL=64 对齐（覆盖 32B） |
| 没小数据兜底 | numel ≤ 4096 走经验值 512 |
| Native-PerChannel 一次性把完整 `[tailDim]` scale/zp 装 UB + 硬限 `tailDim ≤ tileLength` | baseN × baseLen 二维 tile，scale/zp 按 baseLen 段加载 |
| 同算子两种 per-channel 路径混在一个模板里 if 分支 | 拆 PER_MODE：transpose-perchannel 与 native-perchannel 各一份模板 |
| CastTrait 字段（RegLayout/RoundMode）凭印象写 | 对照 `quantize.h:138-159` 现网值一字不差复制；half↔fp32 用 `ZERO + UNKNOWN` |
| 多 arch35 头各放 `#ifndef FOO\nconstexpr ...` 防护 | constexpr 是变量不是宏，宏防护无效；改单点定义 |
| dav_3510 用 `MicroAPI::Reciprocal` | 该 API 不存在；per-tensor 用 host `1/scale` 标量、per-channel 用 `Div<float, ZEROING>` 直接除 |
| kernel `*_regbase.h` 不 include `*_tiling_key.h` | codegen 解析不到 `ASCENDC_TPL_ARGS_DECL` → "couldn't infer D_T_X"；每份 kernel 头都 include |
| per-head kernel `ProcessParamOneLoop` 没有内层 baseLen 循环 | `ProcessParamLoop` 外层 n 批次内**必须**有 `blockLen_/baseLen_` 的 len 内循环；漏掉时 ubAxis=2 路径（N 很大）静默丢失除首列段外的所有输出。详见 [arch35_pitfalls.md §8](reference/arch35_pitfalls.md) |
| 静态量化 Tiling 入口单函数 400+ 行 | 用 **TilingResult 中间结构体 + 函数拆分**：SelectMode / CalcPTTiling / CalcPCTiling / CalcPHTiling / WriteTilingData，入口只做串联。详见 [static_quant_tiling_analysis.md §9](reference/static_quant_tiling_analysis.md) |
| per-tensor 写 `blockAxis=0, ubAxis=0` | 应为 `blockAxis=1, ubAxis=1`（PT 切 dim1/N 轴）。PT kernel 不读这两字段不报错，但与规范不符。详见 [static_quant_tiling_analysis.md §10](reference/static_quant_tiling_analysis.md) |

---

## 参考工程

| 用途 | 路径 |
|---|---|
| 最完整 VF Compute（多 dtype 全分支） | `ops-nn/quant/quantize/op_kernel/arch35/quantize_per_channel_regbase.h` |
| per-tensor 标量优化范式 | `ops-nn/quant/quantize/op_kernel/arch35/quantize_per_tensor_regbase.h` |
| CastTrait 集中范式 | `ops-nn/quant/quantize/op_kernel/arch35/quantize.h` |
| Tiling 套路（含多 dtype 切换） | `ops-nn/quant/quantize/op_host/arch35/quantize_tiling_arch35.cpp` |
| Dynamic 量化（reduce + VF） | `ops-nn/quant/dynamic_quant/op_kernel/arch35/dynamic_quant_regbase_*.h` |
| 模板分发入口 | `ops-nn/quant/quantize/op_kernel/quantize_apt.cpp` |
| 本技能实战来源 | `operators/fake_quant_affine_cachemask/`（fp32 + int32 + per-tensor 完整实现） |
