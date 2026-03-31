---
name: mc2-knowledge
description: |
  MC2 通算融合算子知识体系（聚焦 Ascend 950）。梳理 7 个核心算子（all_gather_matmul、all_gather_matmul_v2、
  matmul_all_reduce、matmul_reduce_scatter、matmul_reduce_scatter_v2、allto_all_matmul、matmul_allto_all）
  的分类、950 上的委托转化关系（V1→V2 委托、arch35 原生路径）、以及 3rd/ 基础模板（mat_mul_v3、
  quant_batch_matmul_v3、weight_quant_batch_matmul_v2）的使用关系矩阵。
  当用户提到这些 mc2 算子名、问 950 上用哪个版本、问 V1 vs V2 区别、问委托关系、问"mc2 用了哪些 matmul 模板"、
  问通算融合概念、或在 mc2 目录下工作需要理解 950 架构时，使用此 skill。
  即使用户只说"950 上 all_gather_matmul 走哪条路径"或"matmul_reduce_scatter 和 v2 什么关系"，也应触发。
---

# MC2 通算融合算子知识体系（Ascend 950）

MC2（Matmul Computation and Communication, 通算融合）是昇腾 NPU 上将矩阵乘法与集合通信（AllReduce、ReduceScatter、AllGather、AllToAll）融合执行的算子库，位于 `ops-transformer/mc2/`。

本 skill 聚焦 **Ascend 950 (DAV_3510, arch35)** 平台上的 **7 个核心算子**。

## 四层架构

```
┌──────────────────────────────────────────┐
│  算子层 (7 个核心融合算子)                  │  各自独立的 op_kernel/ op_host/ op_api/
├──────────────────────────────────────────┤
│  common/  共享基础设施                     │  共享 kernel header, tiling 工具
├──────────────────────────────────────────┤
│  3rd/  基础计算模板                        │  mat_mul_v3, quant_batch_matmul_v3, weight_quant_batch_matmul_v2
├──────────────────────────────────────────┤
│  平台层: Ascend 950 (arch35, CCU/Apt)    │  Cube Compute Unit 通信模式
└──────────────────────────────────────────┘
```

## ⚠️ 强制工作流：950 算子委托关系转化

当用户询问 mc2 算子在 950 上的行为、代码路径、或涉及这些算子的开发/调试时，必须按以下流程分析：

### 第一步：识别算子是否有 V2 委托

| 算子 | 950 上行为 | 委托目标 |
|------|-----------|---------|
| `all_gather_matmul` | **委托到 V2** | `all_gather_matmul_v2` (commMode="ccu") |
| `matmul_reduce_scatter` | **委托到 V2** | `matmul_reduce_scatter_v2` (commMode="ccu") |
| `matmul_all_reduce` | 无委托 | 自身 arch35 路径 |
| `allto_all_matmul` | 无委托 | 自身 arch35 路径 |
| `matmul_allto_all` | 无委托 | 自身 arch35 路径 |

### 第二步：对于有委托的算子（all_gather_matmul / matmul_reduce_scatter）

1. 明确告知用户：950 上 V1 会透明转发到 V2
2. 解释转发机制：`IsAscend910A5()` → `GetCurrentPlatformInfo().GetCurNpuArch() == NpuArch::DAV_3510` → 自动填充 `commMode="ccu"`
3. 指出代码路径变化：V1 的 aclnn API → V2 的 aclnn API → V2 的 `_v2_apt.cpp` kernel（arch35 路径）
4. 说明 V2 相对 V1 的增强：
   - 数据类型：FP16/BF16 → +FP8_E4M3FN, FP8_E5M2, HIFLOAT8, INT8, INT4
   - 新增量化：Block quant, per-tensor quant, MX quant
   - 新增输入：x1_scale, x2_scale, quant_scale
   - 新增输出：amax_out
   - Kernel 结构：单一 `.cpp` → 双文件 `_v2.cpp`(AIV) + `_v2_apt.cpp`(CCU)

### 第三步：对于无委托的算子（matmul_all_reduce / allto_all_matmul / matmul_allto_all）

1. 说明该算子自身通过内部 arch32/arch35 分支适配 950
2. 指出 arch35 的代码路径：`op_kernel/arch35/` 下的 kernel
3. 说明该算子在 950 上的特有优化（如适用的模板特性）

## 核心关系图谱

### 1. 950 上的委托链

```
all_gather_matmul ──IsAscend910A5()──→ all_gather_matmul_v2 (commMode="ccu")
matmul_reduce_scatter ─IsAscend910A5()──→ matmul_reduce_scatter_v2 (commMode="ccu")
matmul_all_reduce ────────────────────→ 自身 arch35 路径 (无委托)
allto_all_matmul ─────────────────────→ 自身 arch35 路径 (无委托)
matmul_allto_all ─────────────────────→ 自身 arch35 路径 (无委托)
```

### 2. CMake 算子间依赖

```
all_gather_matmul → all_gather_matmul_v2
matmul_reduce_scatter → matmul_reduce_scatter_v2
allto_all_matmul → matmul_allto_all
```

无额外算子依赖的（仅依赖 common + 3rd）：
- `matmul_all_reduce`, `all_gather_matmul_v2`, `matmul_reduce_scatter_v2`, `matmul_allto_all`

### 3. 3rd/ 模板速查

| 模板 | 用途 | 被哪些算子使用 |
|------|------|---------------|
| `mat_mul_v3` | 基础单次 MatMul (FP16/BF16/FP32) | all_gather_matmul_v2, matmul_all_reduce, matmul_reduce_scatter_v2, matmul_allto_all, allto_all_matmul |
| `quant_batch_matmul_v3` | 量化批量 MatMul (FP8/INT8) | all_gather_matmul_v2, matmul_all_reduce, matmul_reduce_scatter_v2, matmul_allto_all, allto_all_matmul |
| `weight_quant_batch_matmul_v2` | 权重量化 MatMul (W4/W8) | matmul_all_reduce, all_gather_matmul_v2(tiling) |

### 4. V1 vs V2 关键差异

| 特性 | V1 | V2 |
|------|----|----|
| 数据类型 | FP16, BF16 | + FP8_E4M3FN, FP8_E5M2, HIFLOAT8, INT8, INT4 |
| 量化 | 无 | Block quant, per-tensor quant, MX quant |
| Kernel 入口 | 单一 `.cpp` | 双文件：`_v2.cpp`(AIV) + `_v2_apt.cpp`(CCU) |
| 通信模式 | 平台默认 | 显式 `commMode` 参数 (`"ccu"`) |
| 额外输入 | x1, x2, bias | + x1_scale, x2_scale, quant_scale |
| 额外输出 | y, gather_out | + amax_out |

### 5. arch35 (950) 特有优化

| 维度 | arch35 (CCU 模式) |
|------|-------------------|
| 适用平台 | Ascend 950 |
| 代码目录 | `op_kernel/arch35/`, `op_host/op_tiling/arch35/` |
| Kernel 入口 | `{name}_v2_apt.cpp` |
| 选择方式 | `ExtendCfgInfo("opFile.value", "*_apt")` |
| 计算单元 | Cube Compute Unit (CCU) |

模板层在 arch35 也有特有优化：ASW (Adaptive Sliding Window)、stream-k、fixpipe、reg-base 等。

## 详细参考文档

| 文档 | 内容 | 阅读时机 |
|------|------|---------|
| [算子目录](references/operator-catalog.md) | 7 个算子的分类、描述、数据类型 | 需要了解某个算子的基本信息 |
| [架构分发规则](references/architecture-dispatch.md) | V1→V2 委托机制、arch35 双核架构详解 | 需要理解 950 上的平台适配逻辑 |
| [算子间关系](references/operator-relationships.md) | 版本演进、CMake 依赖图 | 需要理解算子间的依赖和演进 |
| [模板使用矩阵](references/template-usage.md) | 3 个核心 3rd/ 模板的功能和被引用关系 | 需要知道算子使用了哪个底层 matmul 模板 |
