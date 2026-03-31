# MC2 算子目录（7 个核心算子，聚焦 Ascend 950）

## 一、MatMul + 通信融合（5 个独立算子名 + 2 个 V2 版本）

| 算子 | 描述 | 数据类型 | 950 行为 |
|------|------|---------|---------|
| `matmul_all_reduce` | `y = AllReduce(x1 @ x2 + bias)` | FP16, BF16, FP8, INT8, INT4, HIFLOAT8 | 自身 arch35 路径 |
| `all_gather_matmul` | `y = AllGather(x1) @ x2 + bias` | FP16, BF16 | 委托给 V2 |
| `all_gather_matmul_v2` | V2：扩展量化 + perblock quant | FP16, BF16, FP8, INT8, INT4, HIFLOAT8 | arch35 原生 |
| `matmul_reduce_scatter` | `y = ReduceScatter(x1 @ x2 + bias)` | FP16, BF16 | 委托给 V2 |
| `matmul_reduce_scatter_v2` | V2：扩展量化 + All2All+VecReduce | FP16, BF16, FP8, INT8, INT4, HIFLOAT8 | arch35 原生 |
| `matmul_allto_all` | MatMul + Permute + AllToAll | FP16, BF16, FP8, INT8, INT4 | 自身 arch35 路径 |
| `allto_all_matmul` | AllToAll + MatMul | FP16, BF16, FP8, INT8, INT4 | 自身 arch35 路径 |

## 二、目录约定

每个算子遵循统一的目录结构：

```
{operator}/
├── op_kernel/    # Device 侧 kernel (Ascend C)
│   ├── arch32/   # A2/A3 平台 (AIV 模式)
│   └── arch35/   # 950 平台 (CCU/Apt 模式)
├── op_host/      # Host 侧代码
│   ├── op_tiling/
│   │   ├── arch32/
│   │   └── arch35/
│   └── config/   # 每芯片二进制配置
│       └── ascend950/
├── op_api/       # aclnn 公共接口
├── op_graph/     # 图级操作
├── docs/         # API 文档
├── examples/     # 使用示例
└── tests/        # UT/ST 测试
```
