# quant_matmul_gelu_example 算子 ST 测试

## 概述

系统测试验证量化矩阵乘+GELU融合算子的正确性和精度。

| 测试方式 | 说明 |
|----------|------|
| **C++ 原生测试** | Mock/Real 双模式 |
| **PyTorch 接入测试** | Real 模式，需 NPU |

## 快速开始

```bash
bash run.sh                    # Real 模式（需 NPU Ascend950）
bash run.sh --mock             # Mock 模式（CPU golden，无需 NPU）
bash run.sh --torch            # PyTorch 测试
```

## 测试用例

| # | M | K | N | 描述 |
|---|---|---|---|------|
| 1 | 16 | 16 | 16 | 最小对齐 |
| 2 | 64 | 64 | 64 | 基础形状 |
| 3 | 256 | 256 | 256 | 标准形状 |
| 4 | 128 | 64 | 32 | 非对称形状 |
| 5 | 512 | 512 | 512 | 大形状 |

## Golden 公式

out = gelu_tanh( matmul(x1, x2^T) * scale * pertoken_scale + bias )

- x1[M,K] int8, x2[N,K] int8
- scale[N] float, pertoken[M] float, bias[N] bf16→float
- 输出 bf16

## 精度标准

BF16: threshold = 2^-7 ≈ 7.81e-3 (MERE/MARE)