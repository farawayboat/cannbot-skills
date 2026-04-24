# ascendc-performance-best-practices

性能优化最佳实践库，按算子类型组织性能优化的设计文档和参考代码总结。由 `ascendc-perf-impl-expert` 在方案实施阶段查询使用。

## 目录结构

```
ascendc-performance-best-practices/
├── README.md
├── SKILL.md
└── reference/
    └── matmul/
        ├── pingpong_design.md     ← ✅ pingpong 双缓冲优化设计
        └── swat_design.md         ← ✅ SWAT 负载均衡调度策略
```

## 当前支持

| 算子 | 优化类型 | 状态 |
|------|---------|------|
| matmul | pingpong 双缓冲 | ✅ 已实现 |
| matmul | swat 负载均衡（Serpentine + 尾块合并 + 末轮再切分） | ✅ 已实现 |

## 扩展新算子

本知识库按 **算子类型** 组织，每个算子目录下可包含多种优化类型的设计文档。

### 新增算子的优化知识

以新增 `conv2d` 算子为例：

1. **创建算子目录**：
   ```
   reference/conv2d/
   ```

2. **编写优化设计文档**，每种优化类型一个文件，命名建议为 `<优化类型>_design.md`：
   ```
   reference/conv2d/scalar_precompute_design.md    ← 指令参数预计算优化
   reference/conv2d/pingpong_design.md             ← pingpong 双缓冲优化（如适用）
   ```

3. **设计文档必须包含以下章节**：

   | 章节 | 内容 |
   |------|------|
   | **优化目标** | 优化要达成的效果和预期收益（量化指标） |
   | **架构概览** | 存储层级、数据流、buffer 布局图 |
   | **关键设计** | 核心优化思路、参数调整方法、实现要点 |
   | **参考代码总结** | 需要修改的文件、关键代码片段、修改前后对比 |
   | **注意事项** | 边界条件、兼容性、可能的副作用 |

4. **更新 SKILL.md** 的支持列表。

### 不同算子类别的优化知识侧重

| 算子类别 | 常见优化类型 | 设计文档侧重 |
|---------|------------|-------------|
| MatMul 矩阵乘类 | pingpong 双缓冲、L1 tiling 优化 | L1/L0 buffer 拆分、事件同步流水化、Tiling 参数（baseM/N/K、stepK、nBufferNum） |
| Convolution 卷积类 | 指令参数预计算、地址计算外移、pingpong | TilingData 新增字段、Host 侧预计算逻辑、kernel 侧代码精简 |
| NN 神经网络类（FA 等） | Softmax 分块优化、QKV 流水优化 | 分块策略、中间结果 buffer 管理、多级流水设计 |
| 通用优化 | 头开销优化、标量计算外移 | Host 侧预计算、BlockScheduler 简化、事件初始化精简 |

### 同一算子多种优化类型

一个算子可能同时适用多种优化。目录组织方式：

```
reference/<op_id>/
├── pingpong_design.md           ← 优化类型 1
├── scalar_precompute_design.md  ← 优化类型 2
└── tiling_optimization_design.md ← 优化类型 3
```

实施专家会根据《性能优化方案》中指定的优化措施，加载对应的设计文档。
