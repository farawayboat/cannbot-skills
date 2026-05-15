# Softmax 类算子性能优化策略索引

按策略类型查找对应的适用场景与详细设计文档。

适用于 `softmax` 族所有变体：`softmax`、`log_softmax`、`softmax_cross_entropy` 等，以及内嵌 online softmax 的 `flash_attention`、`sparse_flash_attention`。

| 策略 | 适用场景 | 核心手段 | 详细文档 |
|------|---------|---------|---------|
| **state_resident** | Flash Attention / Sparse Attention 的 online softmax S2 循环 | softmaxMax/Sum/Exp 三 buffer 常驻 UB，`loop % preLoadNum` 双缓冲索引 | [state_resident_design.md](state_resident_design.md) |
