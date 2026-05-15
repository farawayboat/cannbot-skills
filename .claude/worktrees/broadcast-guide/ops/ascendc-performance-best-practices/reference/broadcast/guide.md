# Broadcast 类算子性能优化策略索引

按策略类型查找对应的适用场景与详细设计文档。

适用于 `broadcast` 族所有变体：`add`、`mul`、`sub`、`div`、`masked_scatter`、`scaled_masked_softmax` 等，以及内嵌 broadcast 与 mask 逻辑的 `flash_attention`、`sparse_flash_attention`。

| 策略 | 适用场景 | 核心手段 | 详细文档 |
|------|---------|---------|---------|
| **broadcast_mask** | 含 mask 输入、广播维度、条件选择的算子 | SelectWithBytesMask 高阶 API、BA/AB 广播模式编译期分发、标量 Duplicate 广播、GM 地址冲突规避 | [broadcast_mask_design.md](broadcast_mask_design.md) |
