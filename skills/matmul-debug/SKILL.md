---
name: matmul-debug
description: MatMul 算子专用调试技能。
---

# MatMul 调试技能

## 调试场景索引

| 场景 | 相关文档 | 关键检查点 |
|------|---------|-----------|
| **精度问题** | [precision-debug.md](references/precision-debug.md) | 数据类型转换、累加精度 |
| **性能问题** | [performance-debug.md](references/performance-debug.md) | Cube 利用率、分块策略 |
| **Buffer 问题** | [buffer-debug.md](references/buffer-debug.md) | L0A/L0B/L0C 大小规划 |
| **对齐问题** | [alignment-debug.md](references/alignment-debug.md) | 32 字节对齐、数据布局 |

## TODO