# RegBase 模式索引

该目录只保留需要单独展开的 RegBase 结构模式。数据流、buffer、tiling 和同步边界已收敛到开发经验文档，避免把短 checklist 拆成过多文件。

## 选择表

| 文档 | 用途 | 何时阅读 | 关键词 |
|---|---|---|---|
| [Kernel 设计模式](./kernel_design_patterns.md) | 设计 Host / Kernel / UB / VF 分层 | 需要搭建整体结构 | kernel、route、shell |
| [Reduction 模式](./reduction_patterns.md) | 处理 reduction 维度、partial result 和 mask | 设计含 reduce | reduction |

## 使用原则

- 先读最接近当前问题的一篇，不要一次打开全部模式文档。
- 每个模式都必须落回 DESIGN.md 的 API 映射、buffer 规划或伪代码边界。
- tiling、dataflow、buffer 和 sync 的实现级检查见 [[../dev-experience/regbase_programming_notes]] 与 [[../dev-experience/tiling_review_notes]]。
- 如果模式与真实参考实现冲突，以当前平台和源码为准，并说明差异。

## 相关文档

- [[../regbase_development_guide]]
- [[../api/index]]
- [[../pitfalls/index]]
