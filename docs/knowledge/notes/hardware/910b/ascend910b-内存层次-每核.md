---
type: hardware
platform: "910b"
verified: true
source: "SDK / CANN docs"
tags: [hardware, verified]
related_apis: []
note_id: hw_ascend910b-内存层次-每核
aliases: [hw_ascend910b-内存层次-每核]
---

# 内存层次 (每核)

- **UB (Unified Buffer)**: 192 KB (来源: platform.cpp, `GetCoreMemSize(CoreMemType::UB)`)
- **L1 Buffer**: 512 KB (来源: platform.cpp)
- **L0A Buffer**: 64 KB (来源: platform.cpp)
- **L0B Buffer**: 64 KB (来源: platform.cpp)
- **L0C Buffer**: 128 KB (来源: platform.cpp)
- **L2 Cache**: 32 MB (来源: platform.cpp)
