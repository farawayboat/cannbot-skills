---
name: catlass-op-develop
description: "CATLASS 算子开发技能。根据设计选型生成 CATLASS kernel 代码。产出：using 链（BlockMmad/BlockEpilogue/BlockScheduler/Kernel）、Kernel::Params 构造、Device 侧调用代码、自定义 Tile Epilogue 头文件、MatmulEpilogue 和 QuantMatmul 特殊处理。触发：使用 catlass 模板实现 op_kernel、编写 Device 侧 kernel 调用、创建自定义 Tile Epilogue、处理 QuantMatmul AIC/AIV 协同时。"
---

# CATLASS Kernel Code Generation

## Source Code Locations

```
catlass/
├── include/catlass/
│   ├── arch/arch.hpp              # ArchTag 尺寸常量
│   ├── gemm/
│   │   ├── dispatch_policy.hpp    # DispatchPolicy
│   │   ├── block/block_mmad.hpp   # BlockMmad
│   │   ├── block/block_swizzle/   # BlockScheduler
│   │   ├── kernel/                # ★ Kernel 头文件（写代码时核心参考）
│   │   ├── tile/                  # TileCopy, TileMmad
│   │   └── gemm_coord.hpp         # GemmCoord
│   └── kernels/                   # Kernel 实现
└── examples/                     # 参考示例
```

## 代码生成流程

1. **构建 Using 链**：BlockMmad → BlockEpilogue → BlockScheduler → Kernel
2. **构造 Kernel::Params**：设置 M、N、K、lda、ldb、ldc 等参数
3. **编写 Host 侧代码**：kernel 调度、内存分配、Stream 同步
4. **编写 Device 侧代码**：TPing、PingPong 缓冲切换

## QuantMatmul 特殊处理

- AIC/AIV 内存布局转换
- INT8/INT4 quantization 参数传递
- AIV kernel 特殊 epilogue
