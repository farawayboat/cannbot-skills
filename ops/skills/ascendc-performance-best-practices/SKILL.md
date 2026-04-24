---
name: ascendc-performance-best-practices
trigger: query
description: >-
  性能优化最佳实践库：按算子类型加载不同的性能优化知识（设计文档、参考代码总结）。
  查询某个算子的优化参考实现时调用。当前支持 matmul 算子的 pingpong 双缓冲、swat 负载均衡调度、streamk K 维切分负载均衡、fullload 减少重复载入（A/B-Full-Load）、scale-coalescing 小数据块合并载入、mte2-preload MTE2 预加载 / 指令提前发射六类策略。
  当需要查询算子性能优化参考实现时触发。
---

# 性能优化货架知识库

本 Skill 按 **算子族（operator family）** 组织性能优化知识，每个族目录包含该族通用的性能优化设计文档和参考代码总结。**同一族内的所有算子共享同一份知识** —— 例如 `matmul`、`matmul_mxfp4`、`batch_matmul` 等 matmul 类算子都直接使用 `reference/matmul/` 下的文档，不需要为每个变体单独建目录。工作流程由调用方 `ascendc-perf-impl-expert` 负责编排，本 Skill 仅作为知识查询入口。

## 支持的算子族与优化类型

| 算子族 | 覆盖的算子（示例，非完整列表） | 优化类型 | 知识文档 | 说明 |
|--------|----------------------------|---------|---------|------|
| `matmul` | `matmul`、`matmul_mxfp4`、`batch_matmul`、`matmul_all_reduce` 等所有 matmul 类算子 | pingpong 双缓冲 | [reference/matmul/pingpong_design.md](reference/matmul/pingpong_design.md) | L1/L0 双缓冲 + 事件同步流水化 |
| `matmul` | `matmul`、`matmul_mxfp4`、`batch_matmul`、`matmul_all_reduce` 等所有 matmul 类算子 | swat分核 负载均衡 | [reference/matmul/swat_design.md](reference/matmul/swat_design.md) | Serpentine 行窗口 + 尾块合并 + 末轮二维再切分，解决 B 侧流式带宽、M/N 尾碎片、末轮核浪费三类负载不均问题 |
| `matmul` | `matmul`、`matmul_mxfp4`、`batch_matmul`、`matmul_all_reduce` 等所有 matmul 类算子（当前以 `matmul_a16w16` 为参考实现） | streamk K 维切分负载均衡 | [reference/matmul/streamk_design.md](reference/matmul/streamk_design.md) | SK 与 DP+SK 两种子模式，把空闲核拉去参与 K 维累加，再由 AIV 从 workspace 归约；解决「MN 欠并行 + 长 K」和「MN 不整除 aicNum 且 baseM/N 已到 CUBE 粒度下限」两类 SWAT 机制 C 覆盖不到的负载不均问题 |
| `matmul` | `matmul`、`matmul_mxfp4`、`batch_matmul`、`matmul_all_reduce` 等所有 matmul 类算子（当前以 `matmul_mxfp4` A 全载为参考实现，B 全载对称扩展，适用于一侧矩阵较小的任意 matmul 变体） | **fullload 减少重复载入（A-Full-Load / B-Full-Load）** | [reference/matmul/fullload_design.md](reference/matmul/fullload_design.md) | 把"小侧矩阵 + 随路 Scale"从"每轮流式搬入"改为"一次性驻留 L1"，消除对侧循环中的重复 GM→L1 搬运。核心字段 `isAFullLoad` / `isBFullLoad`、`stepK_side = CeilDiv(K, baseK)`、`scaleFactor_side = 1`、`mTailTile/nTailTile` 强制 1；解决"真 MTE2 bound + 对侧循环次数 T ≥ 2 + 小侧可驻 L1"三条件同时满足时的重复搬运问题 |
| `matmul` | `matmul`、`matmul_mxfp4`、`batch_matmul`、`matmul_all_reduce` 等所有 matmul 类算子（当前以 `matmul_mxfp4` 为参考实现，亦可推广到任何带"小侧输入"的 matmul 变体） | scale-coalescing 小数据块合并载入 | [reference/matmul/scale_coalescing_design.md](reference/matmul/scale_coalescing_design.md) | 把 K 方向上被 `baseK` 切碎的若干份小于 20 KB 的 Scale（/小矩阵/Bias/LUT）合并成一次大 MTE2 搬运。核心字段 `scaleKL1 = SCALE_L1_BUFFER_NUM × kL1`、`scaleKL1Ratio_ = scaleKL1 / kL1`；解决 MTE2 带宽利用率低（< 70%）导致的"假 MTE2 bound"问题 |
| `matmul` | `matmul`、`matmul_mxfp4`、`batch_matmul`、`matmul_all_reduce` 等所有 matmul 类算子 | **mte2-preload MTE2 预加载 / 指令提前发射** | [reference/matmul/mte2_preload_design.md](reference/matmul/mte2_preload_design.md) | 在 **pingpong 双缓冲已启用** 前提下，通过首轮一次性预加载两份 A/B tile 到 L1，使 `MTE2_PONG` 指令提前发射，绕开芯片指令队列深度限制。**零 TilingData 数值改动**（仅改 Kernel 主循环时序）；Kernel 主循环改造为段 1 首轮首分片 PING / 段 2 预取 PONG / 段 3 消费三段结构；解决"pingpong 已开但各流水 busy ≤ 70% 呈准无 bound、流水图显示 MTE2_PING/PONG 间有 gap"的指令队列阻塞问题；与 SWAT / A/B-Full-Load / StreamK / Scale Coalescing 全部正交叠加 |

其他算子族在补齐对应 `reference/<family>/` 目录内容前，返回 **该算子族优化知识暂未收录**。

## 查询方式

| 输入 | 必需 | 说明 |
|------|------|------|
| 算子名 | **是** | 调用方传入的具体算子名，如 `matmul`、`matmul_mxfp4`、`batch_matmul` |
| 优化类型 | **否** | 如 `pingpong`、`swat`、`streamk`、`fullload`（A/B 全载，减少重复载入）、`scale_coalescing`（小数据块合并载入）、`mte2_preload`（MTE2 预加载 / 指令提前发射）、`tiling_optimization` 等；不提供则加载全部 |

## 查询流程

1. 将算子名映射到算子族（`family`）：
   - 精确匹配：如果算子名本身就是族名（如 `matmul`），直接命中
   - 前缀/后缀匹配：如果算子名以已收录族名为前缀或核心词（如 `matmul_mxfp4`、`batch_matmul`、`matmul_all_reduce` 都归入 `matmul` 族），归到该族
   - 语义匹配：其他形态由调用方按算子功能显式指定所属族
2. 根据 `family` 定位 `reference/<family>/` 目录
3. 如目录不存在 → 返回「该算子族优化知识暂未收录」
4. 读取该目录下的优化设计文档
5. 根据优化类型筛选相关内容（如指定）
6. 返回设计文档内容

## 知识内容

每个算子的优化知识文档包含：

- **优化目标**：优化要达成的效果和预期收益
- **架构概览**：存储层级、数据流、buffer 布局
- **关键设计**：pingpong 索引、事件同步、Tiling 参数调整、负载均衡调度等
- **参考代码总结**：关键代码修改点和实现方式

## 扩展新算子族

1. 创建 `reference/<family>/` 目录（以算子族名命名，而非单个算子）
2. 编写该族通用的优化设计文档（含架构设计、关键代码、修改点）
3. 更新本 SKILL.md 的「支持的算子族」列表，在「覆盖的算子」列出该族下常见的算子变体

## 依赖

无外部依赖，所有知识以 Markdown 文档形式内置。
