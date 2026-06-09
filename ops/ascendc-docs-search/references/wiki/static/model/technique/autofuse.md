---
title: AutoFuse 算子自动融合
ID: wiki_static_model_technique_autofuse
tags: [autofuse, inductor, ascend-loopir, schedule, tiling, codegen]
sources: ["raw/static/model/cann-recipes-infer/docs/models/deepseek-v4/deepseek_v4_autofuse_guide.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AutoFuse 算子自动融合

CANN AutoFuse 组件继承 PyTorch Inductor 流程与接口，针对 NPU 架构深度优化，实现从计算图到高效 NPU 算子代码的自动化映射与生成。通过架构感知的融合策略、内存访问优化与指令调度，显著提升算子融合在 NPU 上的执行效率。

Highlights：

- PyTorch 前端增加一行代码即可使能
- NPU 亲和的 schedule 技术、基于硬件建模动态求解的 tiling 技术、基于 AscendLoopIR 的 AscendC kernel 代码生成
- 已支持 152 个 LoopIR 中的 46 个，逐步补齐

## Inductor 与 AutoFuse 对接

扩展 Inductor 在 NPU 上的 Codegen 后端：InductorLoopIR → AscendLoopIR → AutoFuse（Schedule + UB 复用 + Tiling 调优） → AscendC Kernel。

参考实现：[inductor_npu_ext](https://gitcode.com/Ascend/torchair/blob/master/experimental/_inductor_npu_ext/)

### 使能方式

1. 脚本开头导入 `import inductor_npu_ext` 注册基于 Autofuse 的编译后端扩展
2. 函数添加 `@torch.compile` 装饰器

编译范围选择建议：(1) 图结构稳定，不含分支选择/.item()；(2) 避免范围过大导致 dynamo guard 重编译；(3) 选择包含较多 Pointwise/Reduce 计算的范围。

### 典型收益

DeepSeek-V4 hc_post 片段：

| 模型部分 | 未编译 | dynamic=False | 提升 | dynamic=True | 提升 |
|---------|--------|---------------|------|--------------|------|
| hc_post | 30 us | 7.5 us | 4x | 10 us | 3x |

## AutoFuse JIT 算子生成

算子核心交付件为 kernel 源码与 tiling 源码，AutoFuse 将生成过程抽象为：

1. **AscendLoopIR**：抽象算子计算过程的表达 IR，描述计算过程、切分轴、UB 内存等
2. **Schedule**：根据硬件能力提供全量轴切分策略，每个策略由 impl graph 承载
3. **ATT**：根据每个 impl graph 生成 tiling 代码，执行时评估性能选最优模板
4. **Codegen**：根据 impl graph 生成 kernel 代码，每个 impl graph 对应一份模板实现

源码已开源：[AutoFuse](https://gitcode.com/cann/ge/tree/master/compiler/graph/optimize/autofuse)

### NPU 亲和 Schedule 技术

不同输入 shape 亲和不同切分策略（模板）。AutoFuse 采用折中方案：多模板但对适用场景做抽象规约，控制模板数量。

Reduce 融合三类模板：

| 模板类型 | 触发条件 | 调度特点 | 适用场景 |
|---------|---------|---------|---------|
| 全载模板 | Reduce 后节点≤4且 AR/ARA 模式 | 不切 Reduce 轴 | 小数据量 |
| 通用模板 | 默认 | UB+Block 切分 | 中等规模 |
| R 轴分核模板 | 数据规模大且可切分 | Reduce 轴做多核切分 | R 轴较大 |

AutoSchedule 核心思想：将融合图计算节点抽象为 ComputeType（Elementwise/Broadcast/Reduce/Concat），通过 AxisGroup（X/Y/R 组）对轴语义分组，Merge 规则生成公共 AxisGroup，最终生成多种 TilingCase 候选方案。Schedule 对每个 TilingCase 执行 TileSplit/BlockSplit/ReduceBlockTiling/向量化等调度变换。

### 动态求解 Tiling 技术（ATT）

挑战：(1) 不同模板在 GM/UB 非连续性、向量化对齐、循环次数等方面性能差异大；(2) 分核与分块权衡（核启动开销 vs 单核负荷）。

ATT 核心功能：(1) 为每个 ImplGraph 找最优切分结果（核数、GM→UB 数据量、UB 循环次数等）；(2) 选出最优模板。

ATT 核心流程：从 IR 提取约束符号化表达（LocalBuffer 占用、核数占用、切分约束）和各流水耗时符号化表达（瓶颈流水线简化理论），生成轴排序 Tiling 求解器，可选启发式迭代求解器。

性能公式建模：搬运类 API 建模（数据量、非连续性、对齐、带宽等）和计算类 API 建模（稳定基础 API 实测 + 易变 API 逻辑推导）。

轴排序求解器：父轴>子轴、规约轴>非规约轴、广播轴>非广播轴等优先级规则；核内 Tiling（UB 优先贪心）+ 分核 Tiling（核数占用权衡）。

### AscendLoopIR 与 Codegen

AscendLoopIR 基于循环定义的 IR，类型映射到明确的 vector 计算。多个 AscendLoopIR 组成 DAG（AscGraph），表达多层循环中的多步计算。

Codegen 解析 impl_graph 生成 host_code（tiling_func、infer_shape、get_kernel）和 kernel_code（kernel、tiling_data）。根据 tiling_key 调用不同模板函数，不同模板对应不同的 for 循环和每次处理数据量。

## 参考文档

- [AutoFuse 算子自动融合优化（原始文档）](raw/static/model/cann-recipes-infer/docs/models/deepseek-v4/deepseek_v4_autofuse_guide.md)
- [AutoFuse 源码](https://gitcode.com/cann/ge/tree/master/compiler/graph/optimize/autofuse)
- [inductor_npu_ext 参考](https://gitcode.com/Ascend/torchair/blob/master/experimental/_inductor_npu_ext/)
- 相关框架页面：[[wiki/static/model/kernels/ascend_loopir.md]]（AscendLoopIR 表达体系）
- 相关框架页面：[[wiki/static/model/models/deepseek_v4.md]]（DeepSeek-V4 模型实现）