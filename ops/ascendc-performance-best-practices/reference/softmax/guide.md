# Softmax 类算子性能优化策略索引

按策略类型查找对应的适用场景与详细设计文档。

适用于 `softmax` 族所有变体：`softmax`、`log_softmax`、`softmax_cross_entropy` 等，以及内嵌 online softmax 的 `flash_attention`、`sparse_flash_attention`。

| 策略 | 适用场景 | 核心手段 | 详细文档 |
|------|---------|---------|---------|
| **online_softmax** | 长序列 Attention（S > 512）的 Softmax 计算 | 逐 tile 计算 QK^T，跨 tile 维护 running m/sum，单 pass 完成 Safe Softmax | [online_softmax_design.md](online_softmax_design.md) |
