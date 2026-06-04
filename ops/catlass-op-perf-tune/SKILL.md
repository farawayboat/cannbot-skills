---
name: catlass-op-perf-tune
description: "CATLASS 算子性能调优技能。通过调整 TileShape、DispatchPolicy、Swizzle、Kernel type 参数优化性能。触发：优化 CATLASS 算子性能、分析 profiler 瓶颈、探索 tiling 配置时。每次只改一个变量以便归因。"
---

# Catlass Kernel Tuning

## Source Code Locations

```
catlass/
├── docs/zh/1_Practice/11_matmul_optimization.md    # ★ 调优主文档
├── docs/zh/2_Design/01_kernel_design/04_matmul_summary.md  # 模板清单
├── docs/zh/2_Design/01_kernel_design/03_dispatch_policies.md  # DispatchPolicy 详解
├── docs/zh/2_Design/01_kernel_design/02_swizzle.md  # Swizzle 策略
├── tools/tuner/                                     # Tiling 自动寻优工具
└── examples/                                        # 可参考的优化配置
```

## Tunable Parameters

| 参数 | 说明 | 调节建议 |
|------|------|----------|
| TileShape.M/N/K | 分块大小 | 先调 M/N 再调 K |
| DispatchPolicy | 核间分配策略 | 根据 shape 选择 |
| BlockSwizzle | 核内调度策略 | 避免 bank conflict |
| Kernel Type | BasicMatmul/MatmulActivation | 有激活选后者 |

## 调优流程

1. **Profile 基准**：记录原始性能
2. **单变量调节**：每次只改一个参数
3. **归因分析**：对比 profiler 数据确定瓶颈
4. **迭代优化**：循环直到性能达标

**重要**：每次只改一个变量，以便准确归因！
