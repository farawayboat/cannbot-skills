# Conversion 类算子性能优化策略索引

按策略类型查找对应的适用场景与详细设计文档。

适用于 `conversion` 族所有变体：`transpose`、`concat`、`split`、`datacopy`、`gather`、`scatter`、`nd2nz` 等，以及涉及数据格式转换、内存布局重排的所有算子。

| 策略 | 适用场景 | 核心手段 | 详细文档 |
|------|---------|---------|---------|
| **datacopy_optimization** | 数据搬运与格式转换（ND→NZ、Scatter、Gather、对齐填充、批量输出） | DataCopyPad 自动对齐、ND2NZ 融合格式转换、Scatter/Gather 向量化、批量 DataCopy 合并、512B GM 对齐 | [datacopy_optimization_design.md](datacopy_optimization_design.md) |
| **transpose_fusion** | 输出阶段布局转换（BNSD→NBSD、TND→NTD 等） | DataCopy stride 参数跳写、头尾块单独处理、Transpose buffer 常驻复用 | [transpose_fusion_design.md](transpose_fusion_design.md) |
