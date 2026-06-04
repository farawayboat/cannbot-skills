---
name: catlass-op-design
description: "CATLASS 算子设计技能。分析算子需求，选择 CATLASS 组件（ArchTag、DispatchPolicy、TileShape、BlockMmad、BlockEpilogue、BlockScheduler、Kernel type）。触发：设计新的 CATLASS 算子、选择 DispatchPolicy、确定 TileShape、选择 Kernel type、挑选 Epilogue 组件时。输出：组件选型表、epilogue 槽位分析、分支实例化条件、workspace 估算。"
---

# CATLASS Kernel Design

## Source Code Locations

CATLASS 源码位于工作区根目录 `./catlass/`。

```
catlass/
├── include/catlass/
│   ├── arch/arch.hpp              # ArchTag: AtlasA2, Ascend950
│   ├── gemm/
│   │   ├── dispatch_policy.hpp    # DispatchPolicy 定义
│   │   ├── block/block_mmad.hpp   # BlockMmad 模板
│   │   ├── block/block_swizzle/   # GemmIdentityBlockSwizzle
│   │   ├── kernel/                # BasicMatmul, MatmulActivation, SplitK 等
│   │   └── tile/                  # TileCopy, TileMmad
│   └── kernels/                   # Kernel 实现参考
├── docs/zh/                       # 中文文档
└── examples/                      # 示例代码
```

## 核心工作流程

1. **需求分析**：分析算子的 shape、dtype、layout、 quantization 等
2. **组件选型**：根据需求选择合适的 ArchTag、DispatchPolicy、TileShape
3. **Epilogue 规划**：确定后处理流水线（Activation、Bias、Scale 等）
4. **Workspace 估算**：计算算法所需的临时内存

输出格式：
- 组件选型表
- Epilogue 槽位分析
- 分支实例化条件
- Workspace 估算结果
