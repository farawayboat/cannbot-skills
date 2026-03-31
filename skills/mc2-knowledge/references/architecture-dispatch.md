# 架构分发规则（聚焦 Ascend 950）

## 一、V1 → V2 委托机制

在 950 (NpuArch::DAV_3510) 上，两个 V1 算子会在 aclnn API 层透明转发到 V2：

### all_gather_matmul → all_gather_matmul_v2

- 检测方式：`IsAscend910A5()` → `GetCurrentPlatformInfo().GetCurNpuArch() == NpuArch::DAV_3510`
- 转发时自动填充 `commMode = "ccu"`
- 其他平台走 `aclnnInnerAllGatherMatmul*` 老路径
- 950 上的完整调用链：用户调用 `aclnnAllGatherMatmul*` → 检测到 950 → 调用 `aclnnAllGatherMatmulV2*` → V2 tiling → V2 kernel (`_v2_apt.cpp`)

### matmul_reduce_scatter → matmul_reduce_scatter_v2

- 同上模式，转发到 `aclnnMatmulReduceScatterV2*`
- 其他平台走 `aclnnInnerMatmulReduceScatter*` 老路径
- 950 上的完整调用链：用户调用 `aclnnMatmulReduceScatter*` → 检测到 950 → 调用 `aclnnMatmulReduceScatterV2*` → V2 tiling → V2 kernel (`_v2_apt.cpp`)

### V1 vs V2 关键差异

| 特性 | V1 | V2 |
|------|----|----|
| 数据类型 | FP16, BF16 | + FP8_E4M3FN, FP8_E5M2, HIFLOAT8, INT8, INT4 |
| 量化 | 无 | Block quant, per-tensor quant, MX quant |
| Kernel 入口 | 单一 `.cpp` | 双文件：`_v2.cpp`(AIV) + `_v2_apt.cpp`(CCU) |
| 通信模式 | 平台默认 | 显式 `commMode` 参数 (`"ccu"`) |
| 额外输入 | x1, x2, bias | + x1_scale, x2_scale, quant_scale |
| 额外输出 | y, gather_out | + amax_out |

## 二、arch35 (950) 架构详解

V2 算子内有两套独立的 kernel 和 tiling 实现：

| 维度 | arch32 (AIV 模式) | arch35 (CCU 模式) |
|------|-------------------|----------------------|
| 适用平台 | Ascend 910B, 910_93 | **Ascend 950** |
| 代码目录 | `op_kernel/arch32/`, `op_host/op_tiling/arch32/` | `op_kernel/arch35/`, `op_host/op_tiling/arch35/` |
| Kernel 入口 | `{name}_v2.cpp` | `{name}_v2_apt.cpp` |
| 选择方式 | 默认 | `ExtendCfgInfo("opFile.value", "*_apt")` |
| 计算单元 | AI Vector (AIV) | Cube Compute Unit (CCU) |

950 上 arch35 kernel 的选择通过 `ExtendCfgInfo("opFile.value", "*_apt")` 在 host 侧完成，运行时自动路由到 `_apt.cpp` 文件。

在 tiling 层也有 arch 分支分发，例如 `all_gather_matmul_v2` 的 tiling 中：

- `is910C` → A3 路径 (`SetTilingDataA3`)
- 否则 → A2 路径 (`SetTilingDataA2`)

## 三、通信算法选择

V2 算子（如 `matmul_reduce_scatter_v2`）支持两种通信算法：

| 算法 | 模板参数 | 说明 |
|------|---------|------|
| native ReduceScatter | `TPL_CCU_REDUCESUM` | 直接调用 ReduceScatter 原语 |
| All2All + VecReduce | `TPL_CCU_ALL2ALL_VEC_REDUCE` | 用 AllToAll + 向量规约替代，某些场景性能更优 |

选择在编译期通过模板参数决定，由 tiling 阶段根据数据形状和平台能力选择。

## 四、950 平台信息

| 平台名 | SocVersion | NpuArch | 架构目录 |
|--------|-----------|---------|---------|
| Ascend 950 | SOC950 | DAV_3510 | arch35 |

在算子注册的 `_def.cpp` 中，通过 `AddConfig("ascend950", aicore_config)` 配置 950 专用参数。

## 五、无委托算子的 950 路径

以下算子没有 V2 版本，通过自身内部的 arch32/arch35 分支适配 950：

| 算子 | 950 代码路径 | 说明 |
|------|------------|------|
| `matmul_all_reduce` | `op_kernel/arch35/` | 自带 arch35 kernel，支持 FP16/BF16/FP8/INT8/INT4 |
| `allto_all_matmul` | `op_kernel/arch35/` | 自带 arch35 kernel |
| `matmul_allto_all` | `op_kernel/arch35/` | 自带 arch35 kernel |

这些算子无需经过委托，直接在 950 上运行 arch35 路径的 kernel。
