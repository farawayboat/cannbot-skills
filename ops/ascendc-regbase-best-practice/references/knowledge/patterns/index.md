# RegBase 模式索引

该目录收集 RegBase 设计和实现中可复用的结构模式。需要回答“kernel 如何组织”“buffer 放在哪里”“VF 如何承接 UB 数据流”“reduction/broadcast 如何落地”时，先读这里。

## 选择表

| 文档 | 用途 | 何时阅读 | 关键词 |
|---|---|---|---|
| [Kernel 设计模式](./kernel_design_patterns.md) | 设计 Host / Kernel / UB / VF 分层 | 需要搭建整体结构 | kernel、route、shell |
| [Tiling 模式](./tiling_patterns.md) | 规划 block、tile、tail 和 dtype route | Host/tiling 尚不清楚 | tiling、tail |
| [RegBase 数据流模式](./regbase_kernel_dataflow_patterns.md) | 组织 `CopyIn -> Compute -> CopyOut` 与 VF body | 需要从 UB 进入寄存器计算 | 数据流、VF |
| [Buffer 划分模式](./regbase_buffer_partitioning.md) | 区分 GM、UB、寄存器域 | buffer 归属不清楚 | GM、UB、RegTensor |
| [算子模式](./regbase_operator_patterns.md) | 总结 unary、binary、fused、activation 等常见形态 | 需要选择算子结构 | operator、fusion |
| [Reduction 模式](./reduction_patterns.md) | 处理 reduction 维度、partial result 和 mask | 设计含 reduce | reduction |
| [Broadcast 模式](./broadcast_patterns.md) | 处理 scalar、row/col broadcast 和 shape 扩展 | 设计含 broadcast | broadcast |
| [同步模式](./regbase_sync_patterns.md) | 按层选择 queue、flag、barrier、跨核同步 | 有同步或 overlap 问题 | 同步 |

## 使用原则

- 先读最接近当前问题的一篇，不要一次打开全部模式文档。
- 每个模式都必须落回 DESIGN.md 的 API 映射、buffer 规划或伪代码边界。
- 如果模式与真实参考实现冲突，以当前平台和源码为准，并说明差异。

## 相关文档

- [[../regbase_development_guide]]
- [[../api/index]]
- [[../pitfalls/index]]
