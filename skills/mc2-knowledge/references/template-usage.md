# 3rd/ 模板使用关系（聚焦 7 个核心算子）

## 一、3 个核心 MatMul 模板

### mat_mul_v3 — 基础单次矩阵乘法

- **注册名**：`Mc2MatMulV3`
- **输入**：x1, x2, bias, offset_w
- **数据类型**：FP16, FP32, BF16
- **能力**：基础 GEMM、SplitK、ND→NZ 格式转换、AL1/BL1 全加载、arch35 ASW (Adaptive Sliding Window)
- **Kernel 核心**：`Mc2MatmulBaseKernel`, `Mc2MatMulSingleCoreSplitKKernel`
- **Tiling 核心**：`Mc2MatmulV3BaseTiling`, `Mc2MatmulV3Tiling`

### quant_batch_matmul_v3 — 量化批量矩阵乘法

- **注册名**：无（由消费方定义）
- **输入**：x1, x2, scale, offset, bias, pertokenScale
- **数据类型**：INT8×INT8, FP8×FP8, BF16 dequant
- **能力**：per-tensor/per-token 量化、反量化、arch35 mix perblock、cube on-the-fly
- **Kernel 核心**：`BmmDequant`, `BmmDequantBf16`, `BmmDequantPertoken`
- **Tiling 核心**：`Mc2QuantBatchMatmulV3Tiling`, arch35 `adaptive_sliding_window_tiling`

### weight_quant_batch_matmul_v2 — 权重量化矩阵乘法

- **注册名**：无（暴露 aclnn API）
- **输入**：x, weight, antiquantScale, antiquantOffset, quantScale, quantOffset, bias
- **数据类型**：A16W8, A16W4（权重 4/8 bit 量化）
- **能力**：反量化(antiquant)、fixpipe 优化、NZ 格式、MSD 多核、arch35 reg-base/ASW
- **ACLNN API**：`aclnnWeightQuantBatchMatmulV2`, `aclnnWeightQuantBatchMatmulV3`
- **Tiling 核心**：`Mc2WeightQuantBatchMatmulV2Tiling`，按策略分为 custom/splitk/fixpipe/msd 等变体

## 二、算子→模板使用矩阵

标注 `K`=kernel 引用, `T`=tiling 引用, `KT`=kernel+tiling, `-`=未使用。

| 算子 | mat_mul_v3 | quant_batch_ matmul_v3 | weight_quant_ batch_matmul_v2 |
|------|:---:|:---:|:---:|
| **all_gather_matmul** | - | - | - |
| **all_gather_matmul_v2** | KT | KT | T |
| **matmul_all_reduce** | KT | KT | KT |
| **matmul_reduce_scatter** | K | - | - |
| **matmul_reduce_scatter_v2** | KT | KT | - |
| **matmul_allto_all** | KT | KT | - |
| **allto_all_matmul** | KT | KT | - |

### 阅读说明

- `all_gather_matmul`：无直接 3rd/ 模板引用，在 950 上委托给 V2（V2 有模板引用）
- `matmul_reduce_scatter`：仅引用 `mat_mul_v3` 的 Kernel（非 Tiling），在 950 上委托给 V2

## 三、模板→算子反向索引

### mat_mul_v3（6 个算子）

| 使用层次 | 算子 |
|---------|------|
| Kernel + Tiling | all_gather_matmul_v2, matmul_all_reduce, matmul_reduce_scatter_v2, matmul_allto_all, allto_all_matmul |
| Kernel only | matmul_reduce_scatter |

### quant_batch_matmul_v3（5 个算子）

| 使用层次 | 算子 |
|---------|------|
| Kernel + Tiling | all_gather_matmul_v2, matmul_all_reduce, matmul_reduce_scatter_v2, matmul_allto_all, allto_all_matmul |

### weight_quant_batch_matmul_v2（2 个算子）

| 使用层次 | 算子 |
|---------|------|
| Kernel + Tiling | matmul_all_reduce |
| Tiling only | all_gather_matmul_v2 |

## 四、模板的 arch35 (950) 特有优化

| 模板 | arch35 内容 |
|------|------------|
| mat_mul_v3 | ASW kernel, stream-k, full-load, fixpipe 优化 |
| quant_batch_matmul_v3 | ASW block, mix perblock, cube on-the-fly |
| weight_quant_batch_matmul_v2 | reg-base, ASW, N-first basic block, CATLASS pipeline |
