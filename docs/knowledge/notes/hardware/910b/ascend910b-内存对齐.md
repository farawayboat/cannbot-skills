---
type: hardware
platform: "910b"
verified: true
source: "SDK / CANN docs"
tags: [hardware, verified]
related_apis: []
note_id: hw_ascend910b-内存对齐
aliases: [hw_ascend910b-内存对齐]
---

# 内存对齐

- **UB 对齐**: 32B (`ONE_BLK_SIZE = 32`) (来源: SDK 头文件)
- **L1 对齐**: 32B (来源: CANN 文档)
- **L0A/L0B 对齐**: 512B (Fractal 格式) (来源: CANN 文档)
- **L0C 对齐**: 64B (Fractal 格式) (来源: CANN 文档)
- **BiasTable 对齐**: 64B, 容量 1KB (来源: CANN 文档)
- **Fixpipe 对齐**: 128B (来源: CANN 文档)
- **GM 搬运对齐**: 128B/256B/512B, >=16KB 效率最优 (来源: CANN 文档)
