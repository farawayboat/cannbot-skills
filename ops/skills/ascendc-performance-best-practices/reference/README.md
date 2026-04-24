# ascendc-performance-best-practices

性能优化最佳实践库，按 **算子族（operator family）** 组织性能优化的设计文档和参考代码总结。由 `ascendc-perf-impl-expert` 在方案实施阶段查询使用。

> **组织原则**：同一族内的所有算子共享同一份知识 —— 例如 `matmul`、`matmul_mxfp4`、`batch_matmul`、`matmul_all_reduce`、`matmul_a16w16` 等 matmul 类算子都直接使用 `reference/matmul/` 下的文档，不为每个变体单独建目录。

## 目录结构

```
ascendc-performance-best-practices/
├── README.md
├── SKILL.md
└── reference/
    └── matmul/
        ├── pingpong_design.md          ← ✅ pingpong 双缓冲
        ├── swat_design.md              ← ✅ SWAT 分核负载均衡
        ├── streamk_design.md           ← ✅ StreamK K 维切分负载均衡
        ├── fullload_design.md          ← ✅ A/B-Full-Load 减少重复载入
        ├── scale_coalescing_design.md  ← ✅ 小数据块合并载入
        └── mte2_preload_design.md      ← ✅ MTE2 预加载 / 指令提前发射
```

## 当前支持

| 算子族 | 优化类型 | 文档 | 状态 |
|--------|---------|------|------|
| `matmul` | pingpong 双缓冲（L1/L0 双缓冲 + 事件同步流水化） | [matmul/pingpong_design.md](matmul/pingpong_design.md) | ✅ 已实现 |
| `matmul` | SWAT 分核负载均衡（Serpentine 行窗口 + 尾块合并 + 末轮二维再切分） | [matmul/swat_design.md](matmul/swat_design.md) | ✅ 已实现 |
| `matmul` | StreamK K 维切分负载均衡（SK / DP+SK 两种子模式，AIV 从 workspace 归约） | [matmul/streamk_design.md](matmul/streamk_design.md) | ✅ 已实现（以 `matmul_a16w16` 为参考实现） |
| `matmul` | A/B-Full-Load 减少重复载入（小侧矩阵 + 随路 Scale 一次性驻 L1） | [matmul/fullload_design.md](matmul/fullload_design.md) | ✅ 已实现（以 `matmul_mxfp4` A 全载为参考实现，B 全载对称扩展） |
| `matmul` | scale-coalescing 小数据块合并载入（把 K 向 < 20 KB 的 Scale 合并成一次大 MTE2） | [matmul/scale_coalescing_design.md](matmul/scale_coalescing_design.md) | ✅ 已实现（以 `matmul_mxfp4` 为参考实现） |
| `matmul` | mte2-preload MTE2 预加载 / 指令提前发射（首轮一次性发 PING+PONG，绕开指令队列深度限制） | [matmul/mte2_preload_design.md](matmul/mte2_preload_design.md) | ✅ 已实现（零 TilingData 数值改动） |

**叠加关系速查**：

- `pingpong` 是大多数其它优化的默认基线，与 SWAT / StreamK / Full-Load / Scale Coalescing / MTE2 Preload 正交可叠加
- `mte2_preload` 必须在 `pingpong` 已启用前提下才有意义（未开 pingpong 时无 PING/PONG 概念）
- `fullload` 与 `scale_coalescing` 都作用在"小侧矩阵"上，一侧选一种即可（`fullload` 彻底驻留 L1；`scale_coalescing` 合并小块但仍流式搬入）
- `streamk` 与 `swat` 互补：`swat` 处理 MN 够并行但尾碎片负载不均；`streamk` 处理 MN 欠并行 + 长 K 或已到 CUBE 粒度下限的尾碎片

详细叠加语义见 `matmul/mte2_preload_design.md §10`。

## 扩展新算子族

本知识库按 **算子族** 组织，每个族目录下可包含多种优化类型的设计文档。

### 新增算子族的优化知识

以新增 `conv2d` 算子族为例：

1. **创建算子族目录**（以族名命名，而非单个算子变体）：

   ```
   reference/conv2d/
   ```

2. **编写优化设计文档**，每种优化类型一个文件，命名为 `<优化类型>_design.md`：

   ```
   reference/conv2d/scalar_precompute_design.md   ← 指令参数预计算优化
   reference/conv2d/pingpong_design.md            ← pingpong 双缓冲优化（如适用）
   ```

3. **设计文档必须包含以下章节**（与现有 6 份 matmul 文档结构对齐）：

   | 章节 | 内容 |
   |------|------|
   | **1. 优化目标** | 要达成的效果和预期收益（量化指标，如 kernel μs 变化、MTE2 段变化、CUBE busy 变化） |
   | **2. 架构概览** | 存储层级、数据流、buffer 布局图、事件同步模型 |
   | **3. 关键参数配置 / TilingData 字段** | 新增 / 调整的 TilingData 字段，Host 侧计算方式 |
   | **4. 核心计算循环（关键代码）** | 改造前后对照，含事件同步语句 |
   | **5. 从基线到优化的关键修改点** | 表格形式列出所有修改点（代码位置、原值、新值、语义） |
   | **6. 注意事项 / 约束** | 前置条件、L1 / L0 预算、边界场景、兼容性 |
   | **7. 实施常见问题与解决方案** | 高频踩坑点、根因、解决方案、影响 |
   | **8. 实测性能**（可选） | 典型 shape 下的各段 μs 对照 |
   | **9. 选型决策**（可选） | 什么场景该开 / 不开，与策略专家共享 |
   | **10. 与其他优化的叠加关系**（可选） | 兼容性矩阵 |
   | **11. 自检清单**（可选） | 实施专家提交代码前的 checklist |

4. **更新 SKILL.md** 的「支持的算子族与优化类型」表格，添加新行。

5. **更新本 README.md** 的目录结构与「当前支持」表格。

### 不同算子类别的优化知识侧重

| 算子类别 | 常见优化类型 | 设计文档侧重 |
|---------|------------|-------------|
| MatMul 矩阵乘类 | pingpong、SWAT、StreamK、Full-Load、Scale Coalescing、MTE2 Preload | L1/L0 buffer 拆分、事件同步流水化、Tiling 参数（`baseM/N/K`、`stepK`、`nBufferNum`、`kL1`、`scaleKL1`）、分核调度策略 |
| Convolution 卷积类 | 指令参数预计算、地址计算外移、pingpong | TilingData 新增字段、Host 侧预计算逻辑、kernel 侧代码精简 |
| NN 神经网络类（FA 等） | Softmax 分块优化、QKV 流水优化 | 分块策略、中间结果 buffer 管理、多级流水设计 |
| 通用优化 | 头开销优化、标量计算外移 | Host 侧预计算、BlockScheduler 简化、事件初始化精简 |

### 同一算子族多种优化类型

一个算子族通常适用多种优化。目录组织方式（参照现有 `matmul/`）：

```
reference/<family>/
├── pingpong_design.md           ← 优化类型 1（通常是双缓冲基线）
├── swat_design.md               ← 优化类型 2（分核调度）
├── streamk_design.md            ← 优化类型 3（K 维负载均衡）
├── fullload_design.md           ← 优化类型 4（减少重复载入）
├── scale_coalescing_design.md   ← 优化类型 5（小数据块合并）
└── mte2_preload_design.md       ← 优化类型 6（指令级增强）
```

实施专家会根据《性能优化方案》中指定的优化措施，加载对应的设计文档；多种优化可叠加时，按"基线（pingpong）→ Tiling 层（fullload / scale_coalescing / swat / streamk）→ 指令层（mte2_preload）"的顺序依次实施。
