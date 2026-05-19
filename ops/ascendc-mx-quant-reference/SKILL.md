---
name: ascendc-mx-quant-reference
description: 当需要开发 MX 量化类算子（DynamicMxQuant、融合量化算子如 SwigluMxQuant/RmsNormDynamicMxQuant 等）、理解 MX 量化算法实现细节、或排查量化算子精度/性能问题时使用。
---

# Ascend C MX 量化算子开发参考

该技能提供 MX（Microscaling）量化算子族的实现分析、架构设计参考和开发指南，涵盖基础量化算子和融合量化算子。

## 何时使用

满足以下任一条件时使用该技能：

- 需要开发 MX 量化算子（基础或融合）
- 需要理解 MX 量化的算法原理和 Ascend C 实现方式
- 需要参考量化算子的 tiling 切分策略和多路径分发设计
- 排查量化算子的精度问题（scale 计算、舍入模式、NaN 处理）
- 排查量化算子的性能问题（非尾轴优化、尾轴负载均衡、小尾轴优化）
- 需要了解 FP4/FP8/E8M0 等低精度数据类型在 Ascend C 上的处理方式

## 算子族全景

MX 量化算子族分为三大类，全部仅支持 **Ascend 950** 系列（arch35 / DAV_3510）。

### 基础量化算子

| 算子 | 目录 | 功能 | 量化轴 | blocksize |
|------|------|------|--------|-----------|
| DynamicMxQuant | `ops-nn/quant/dynamic_mx_quant/` | 单轴 MX 量化（核心参考实现） | 任意轴 | 32 的倍数, ≤1024 |
| DynamicMxQuantWithDualAxis | `ops-nn/quant/dynamic_mx_quant_with_dual_axis/` | 双轴(-1,-2)独立量化 | -1 和 -2 | 32 |
| GroupedDynamicMxQuant | `ops-nn/quant/grouped_dynamic_mx_quant/` | 按 groupIndex 分组量化 | 尾轴 | 32 |
| DynamicBlockMxQuant | `ops-nn/quant/dynamic_block_mx_quant/` | 2D 块(32×32)量化 | -1 和 -2 | 32×32 |
| DynamicDualLevelMxQuant | `ops-nn/quant/dynamic_dual_level_mx_quant/` | 两级层次量化(512→32) | 尾轴 | L0=512, L1=32 |

### 融合量化算子（前置计算 + MX 量化）

| 算子 | 目录 | 融合的前置计算 | 量化轴 | blocksize |
|------|------|--------------|--------|-----------|
| SwigluMxQuant | `ops-nn/quant/swiglu_mx_quant/` | SwiGLU 激活函数 | -1 或 -2 | 32 |
| SwigluMxQuantWithDualAxis | `ops-nn/quant/swiglu_mx_quant_with_dual_axis/` | SwiGLU + 双轴量化 | -1 和 -2 | 32 |
| RmsNormDynamicMxQuant | `ops-nn/norm/rms_norm_dynamic_mx_quant/` | RmsNorm 归一化 | 尾轴 | 32 |
| AddRmsNormDynamicMxQuant | `ops-nn/norm/add_rms_norm_dynamic_mx_quant/` | Add + RmsNorm 归一化 | 尾轴 | 32 |

### 关键观察

- **融合算子一律固定 blocksize=32、量化轴为尾轴或 -1/-2**，因为融合后数据已在 UB 中，只需在尾轴上做最简路径的量化
- **融合算子使用 RegBase (`_apt.cpp`) 编程模型**，通过 `ExtendCfgInfo("opFile.value", "xxx_apt")` 指定
- **基础 DynamicMxQuant 是唯一支持任意轴和大 blocksize 的算子**，其他算子都是受限子集

---

## 核心工作流

```
阶段 0: 算子类型判定 → 阶段 1: 需求收集与确认 → 阶段 2: 方案设计 → 阶段 3: 实现指导
```

---

## 阶段 0：算子类型判定

**必须**首先确认用户要开发的是哪类 MX 量化算子。使用 `AskUserQuestion` 提问：

```
❓ 你要开发的 MX 量化算子属于哪一类？

选项：
  1. 基础量化算子（纯量化，无前置计算）
     → 如 DynamicMxQuant, DynamicMxQuantWithDualAxis
     → 适合作为通用量化组件

  2. 融合量化算子（前置计算 + MX 量化）
     → 如 SwigluMxQuant, RmsNormDynamicMxQuant, AddRmsNormDynamicMxQuant
     → 减少内存搬运，适合大模型推理场景
     → 请说明要融合的前置计算（SwiGLU / RmsNorm / Add+RmsNorm / 其他）

  3. 多级量化算子（多级 scale 层次量化）
     → 如 DynamicDualLevelMxQuant
     → 两级 blocksize (512→32)，更高精度的 FP4 量化
```

根据类型选择不同的参考实现和决策点：

| 类型 | 核心参考实现 | 量化部分复杂度 | 主要挑战 |
|------|------------|---------------|---------|
| 基础量化 | `dynamic_mx_quant/` | 高（多路径分发） | Tiling 路径选择、多 blocksize 适配 |
| 融合量化 | `swiglu_mx_quant/` 或 `rms_norm_dynamic_mx_quant/` | 低（固定尾轴+blocksize=32） | 前置计算与量化的 UB 内存协调 |
| 多级量化 | `dynamic_dual_level_mx_quant/` | 中（两级 scale） | 两级 scale 计算、精度累积 |

**融合量化算子的判定进入子流程**：

```
❓ 要融合哪种前置计算？

选项：
  □ SwiGLU 激活函数（sigmoid(gate) * gate * hidden）
    → 参考 swiglu_mx_quant/
    → 额外属性: activate_dim, activate_left, swiglu_mode, group_index
    → 输入 x 在 activate_dim 上尺寸必须能被 2 整除

  □ RmsNorm 归一化（x / sqrt(mean(x²)+ε) * γ + β）
    → 参考 rms_norm_dynamic_mx_quant/
    → 额外输入: gamma (必须), beta (可选)
    → 额外输出: rstd (可选)
    → 多种 Tiling 策略: base / full_load / reduce_empty / recompute

  □ Add + RmsNorm（先逐元素加再归一化）
    → 参考 add_rms_norm_dynamic_mx_quant/
    → 额外输入: x1, x2 两个输入张量
    → 额外输出: x (加法结果), rstd

  □ 其他计算
    → 请描述前置计算的公式和数据流
    → 需要评估前置计算结果在 UB 中的大小是否允许融合
```

---

## 阶段 1：需求收集与确认

### 基础量化算子决策点

以下 5 个决策点仅对基础量化算子需要全部确认。融合量化算子大部分参数已固定（见下方说明）。

#### 决策点 1：量化轴位置

```
❓ 量化轴（axis）的位置是什么？

选项：
  1. 尾轴（axis = -1 或 axis = rank-1）（推荐）
     → 数据在内存中连续，可走尾轴专用优化路径
     → 融合算子一律走此路径

  2. 非尾轴（axis ≠ -1，如 axis=0, axis=1 等）
     → 数据不连续，需要合轴处理，走非尾轴路径

  3. 任意轴（axis 由用户运行时指定）
     → 需要同时支持所有路径，实现最复杂
```

**各选项对实现的影响**：

| 特性 | 尾轴 | 非尾轴 | 任意轴 |
|------|------|--------|--------|
| Kernel 路径数 | 1-2 | 2-4 | 全部（5+） |
| Tiling 复杂度 | 低 | 中 | 高 |
| 性能优化空间 | 大（专用优化路径） | 中（大尾/小尾优化） | 受限于最差路径 |
| Scale 存储 | 直接 interleave | 需交织处理 | 两种都需支持 |

#### 决策点 2：blocksize 支持范围

```
❓ blocksize（量化分组大小）支持哪些值？

选项：
  1. 仅支持 32（固定 blocksize = 32）（推荐）
     → ✓ 可走尾轴专用负载均衡模板，二维切分性能最优
     → ✓ 可走非尾轴小尾优化模板（postAxisSize >= 64 时）
     → ✓ 支持 scaleAlg = 2
     → ✓ 融合算子一律使用此值

  2. 32 的倍数，上限 1024（32, 64, 96, ..., 1024）
     → ⚠ blocksize > 320 时无法走非尾轴优化路径
     → ⚠ UB 容量估算需动态适配

  3. 自定义范围
```

**blocksize 对路径选择的影响**：

| blocksize | 尾轴路径 | 非尾轴小尾优化 | 非尾轴大尾优化 | 通用路径 |
|-----------|---------|---------------|---------------|---------|
| 32 | ✓ 专用负载均衡 | ✓ 可用 | ✓ 可用 | ✓ 兜底 |
| 64-320 | ✓ 通用路径 | ✗ 不可用 | ✓ 可用 | ✓ 兜底 |
| 352-1024 | ✓ 通用路径 | ✗ 不可用 | ✗ 不可用 | ✓ 兜底 |

#### 决策点 3：目标数据类型

```
❓ 需要支持哪些目标量化类型？（可多选）

  □ FLOAT4_E2M1 (dstType=40) — 4bit, 最大值 6.0
  □ FLOAT4_E1M2 (dstType=41) — 4bit, 最大值 1.75
  □ FLOAT8_E4M3FN (dstType=36) — 8bit, 最大值 448
  □ FLOAT8_E5M2 (dstType=35) — 8bit, 最大值 57344
  □ 全部支持

注意：FP4 与 FP8 使用不同的 Kernel 模板（编译期分离）
```

#### 决策点 4：scale 计算算法

```
❓ 需要支持哪些 scaleAlg？（可多选）

  □ scaleAlg=0（标准 MX / OCP）— 适用所有类型（推荐）
  □ scaleAlg=1（cuBLAS 风格）— 仅 FP8
  □ scaleAlg=2（扩展 FP4）— 仅 FP4_E2M1 + blocksize=32
```

| scaleAlg | FP4_E2M1 | FP4_E1M2 | FP8_E4M3FN | FP8_E5M2 |
|----------|----------|----------|------------|----------|
| 0 | ✓ | ✓ | ✓ | ✓ |
| 1 | ✗ | ✗ | ✓ | ✓ |
| 2 | ✓ (blocksize=32) | ✗ | ✗ | ✗ |

#### 决策点 5：输入数据类型

```
❓ 需要支持哪些输入数据类型？（可多选）

  □ BFLOAT16（推荐）
  □ FLOAT16
  □ 全部支持
```

### 融合量化算子：参数固定说明

融合算子的量化部分参数通常已固定，**只需确认前置计算相关的参数**：

```
⚙️ 融合量化算子：量化部分参数自动固定

  ✓ 量化轴: 尾轴 (axis = -1)
  ✓ blocksize: 32（固定）
  ✓ 编程模型: RegBase (_apt.cpp)

  仍需确认：
  [?] 目标类型: {FP4/FP8 组合}
  [?] scaleAlg: {0 / 0+1}
  [?] 输入类型: {BF16 / FP16 / 全部}
  [?] 前置计算特有参数（见下方）
```

**各融合算子特有参数**：

| 融合算子 | 特有输入 | 特有属性 | 特有输出 |
|---------|---------|---------|---------|
| SwigluMxQuant | group_index(可选) | activate_dim, activate_left, swiglu_mode, clamp_limit, glu_alpha, glu_bias, group_mode | — |
| RmsNormDynamicMxQuant | gamma(必须), beta(可选) | epsilon, output_rstd | rstd(可选) |
| AddRmsNormDynamicMxQuant | x1, x2, gamma, beta(可选) | epsilon, output_rstd | x(加法结果), rstd |

### 确认清单

```
✅ MX 量化算子需求确认:

  [?] 算子类型: {基础量化 / 融合量化 / 多级量化}
  [?] 算子名称: {name}
  [?] 融合的前置计算: {无 / SwiGLU / RmsNorm / Add+RmsNorm / 其他}
  [?] 量化轴: {尾轴 / 非尾轴 / 任意轴}
  [?] blocksize: {仅32 / 32的倍数(上限1024) / 自定义}
  [?] 目标类型: {FP4_E2M1, FP4_E1M2, FP8_E4M3FN, FP8_E5M2}
  [?] scaleAlg: {0 / 0+1 / 0+1+2}
  [?] 输入类型: {BF16 / FP16 / 全部}

⚙️ 自动推断:
  • mxscale 输出类型: FLOAT8_E8M0（固定）
  • mxscale shape: rank(x)+1，axis 维度 = ceil(ceil(x[axis]/blocksize)/2)，最后一维 = 2
  • 数据格式: ND（固定）

❓ 以上信息是否正确？
```

### 置信度规则

| 标记 | 含义 | 处理方式 |
|------|------|---------|
| ✓ | 用户明确指定或可从上下文确定 | 展示确认即可 |
| ⚠ | 从参考算子或场景推断 | 必须让用户确认 |
| ❓ | 无法推断，需要用户提供 | 主动提问 |

---

## 阶段 2：方案设计

### 基础量化算子路径选择

```
if 量化轴 == 尾轴:
    if blocksize == 32:
        → 尾轴负载均衡路径 (DynamicMxQuantTailAxisTiling)
        → tilingKey: 10/11/12
    else:
        → 通用路径, isTailAxis=true → tilingKey: 100/101
elif 量化轴 == 非尾轴:
    if IsOptForNotLastQuantAxis:
        if postAxisSize > 128:
            → 非尾轴大尾优化 → tilingKey: 2xxxx
        else:
            → 非尾轴小尾优化 → tilingKey: 1xxxx
    else:
        → 通用路径, isTailAxis=false → tilingKey: 110/111 或 120/121
elif 量化轴 == 任意轴:
    → 实现以上所有路径
```

### 融合量化算子方案模板

融合算子的结构模式：

```
{fused_op}/
├── op_host/
│   ├── {op}_def.cpp            # 含前置计算 + 量化的属性定义
│   ├── {op}_infershape.cpp     # 含前置计算对 shape 的影响
│   ├── arch35/
│   │   ├── {op}_tiling_arch35.h
│   │   └── {op}_tiling_arch35.cpp  # 单路径或少量路径
│   └── config/ascend950/
│       └── {op}_binary.json
├── op_kernel/
│   ├── {op}_apt.cpp            # RegBase 入口
│   └── arch35/
│       ├── {op}_common.h
│       ├── {op}_tiling_data.h
│       └── {op}_last_last.h    # 尾轴量化 kernel（通常只需这一个）
└── op_graph/
    └── {op}_proto.h
```

**融合算子的 UB 内存规划关键**：
前置计算结果需要留在 UB 中直接给量化使用，因此 UB 需同时容纳：
- 前置计算的输入 buffer
- 前置计算的中间结果
- 量化的输出 buffer（y + mxscale）

### 模块清单

| 模块 | 基础量化 | 融合量化 |
|------|---------|---------|
| 算子定义 def.cpp | 必须 | 必须（含前置计算属性） |
| Shape 推导 infershape.cpp | 必须 | 必须（含前置计算 shape 变换） |
| Tiling | 多路径(3+ 文件) | 通常单文件 |
| Kernel 入口 | `.cpp`(多 tilingKey 分发) | `_apt.cpp`(RegBase, 少量路径) |
| Kernel 模板 | 5-10 个头文件 | 1-3 个头文件 |
| Scale Post | 可能需要 | 通常不需要（blocksize=32, 尾轴） |

---

## 阶段 3：实现指导

### 算子定义参考

**基础量化算子**（以 DynamicMxQuant 为例）：
```cpp
this->Input("x").ParamType(REQUIRED).DataType({...}).AutoContiguous();
this->Output("y").ParamType(REQUIRED).DataType({...});
this->Output("mxscale").ParamType(REQUIRED).DataType({/* 全部 FLOAT8_E8M0 */});
this->Attr("axis").AttrType(OPTIONAL).Int(-1);
this->Attr("blocksize").AttrType(OPTIONAL).Int(32);
this->Attr("scale_alg").AttrType(OPTIONAL).Int(0);
// ...
```

**融合量化算子**（以 SwigluMxQuant 为例）：
```cpp
// 前置计算输入
this->Input("x").ParamType(REQUIRED).DataType({...}).AutoContiguous();
this->Input("group_index").ParamType(OPTIONAL).DataType({...});
// 量化输出（与基础算子一致）
this->Output("y").ParamType(REQUIRED).DataType({/* FP4/FP8 */});
this->Output("mxscale").ParamType(REQUIRED).DataType({/* FLOAT8_E8M0 */});
// 前置计算属性
this->Attr("activate_dim").AttrType(OPTIONAL).Int(-1);
this->Attr("activate_left").AttrType(OPTIONAL).Bool(false);
// 量化属性（与基础算子一致）
this->Attr("axis").AttrType(OPTIONAL).Int(-1);
this->Attr("dst_type").AttrType(OPTIONAL).Int(40);
this->Attr("scale_alg").AttrType(OPTIONAL).Int(0);
// RegBase 配置
OpAICoreConfig cfg;
cfg.ExtendCfgInfo("opFile.value", "{op}_apt");
this->AICore().AddConfig("ascend950", cfg);
```

### Shape 推导

**基础量化**：
```
y.shape = x.shape
mxscale.shape[axis] = ceil(ceil(x.shape[axis] / blocksize) / 2)
mxscale.shape[-1] = 2
```

**融合量化（以 SwigluMxQuant 为例）**：
```
// SwiGLU 阶段：在 activate_dim 上减半
y.shape = x.shape, 但 y.shape[activate_dim] = x.shape[activate_dim] / 2
// 量化阶段：mxscale 基于 y.shape 计算
mxscale.shape[axis] = ceil(ceil(y.shape[axis] / 32) / 2)
mxscale.shape[-1] = 2
```

### Kernel 关键注意事项

1. **NaN 处理**: 自定义 NaN 值 `0x7f81`（BF16），需在量化前检测并传播
2. **负零保留**: 量化结果为 0 且原始值为负时，恢复负零
3. **溢出控制**: DAV_3510 需保存/恢复浮点溢出模式控制寄存器（SPR 60）
4. **FP4 偶数约束**: 目标为 FP4 时，输入最后一维必须为偶数
5. **Scale Interleave**: mxscale 按 2-interleave 存储
6. **融合算子 UB 协调**: 前置计算结果需留在 UB 中直接供量化使用

## 阅读入口

- 算子整体实现分析：`references/implementation-analysis.md`
- 算法原理与公式详解：`references/algorithm-guide.md`
- Tiling 切分策略详解：`references/tiling-strategy.md`
- 融合量化算子参考：`references/fused-operators.md`

## 开发 Checklist

### 通用
- [ ] 算子类型已确认（基础 / 融合 / 多级）
- [ ] 目标数据类型已确认
- [ ] scaleAlg 支持范围已确认
- [ ] 输入数据类型已确认
- [ ] 算子定义完成，dtype 组合正确
- [ ] Shape 推导完成，mxscale shape 公式正确
- [ ] Binary 配置覆盖所有 dtype 组合
- [ ] NaN/负零/Inf 特殊值处理正确

### 基础量化算子额外
- [ ] 量化轴位置已确认（尾轴/非尾轴/任意轴）
- [ ] blocksize 支持范围已确认（仅32/32的倍数/自定义）
- [ ] Tiling 路径选择逻辑正确，tilingKey 与 Kernel 一一对应
- [ ] Kernel 路径全覆盖，FP4/FP8 模板分离
- [ ] Scale post 处理已实现（blockSizeNumInAxis 奇数场景）

### 融合量化算子额外
- [ ] 前置计算的公式和 Shape 变换正确
- [ ] UB 内存规划已协调（前置计算 + 量化）
- [ ] RegBase 编程模型（_apt.cpp）配置正确
- [ ] 前置计算特有属性和输入输出定义完整

## 相关技能

- `ascendc-regbase-best-practice` - RegBase 编程模型参考（融合算子和优化路径使用 RegBase）
- `ascendc-tiling-design` - Tiling 设计通用方法论
- `ascendc-registry-invoke-template` - 算子工程模板（def/infershape/tiling/kernel 完整结构）
- `ascendc-precision-debug` - 精度调试（量化算子精度问题排查）
- `npu-arch` - NPU 架构知识（arch35 特性确认）
