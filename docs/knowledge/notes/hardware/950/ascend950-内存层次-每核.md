---
type: hardware
platform: "950"
verified: true
source: "SDK / CANN docs"
tags: [hardware, verified]
related_apis: []
note_id: hw_ascend950-内存层次-每核
aliases: [hw_ascend950-内存层次-每核]
---

# 内存层次 (每核)

- **UB (Unified Buffer)**: 248 KB (来源: platform.cpp, `GetCoreMemSize(CoreMemType::UB)`)
- **L1 Buffer**: 512 KB (来源: platform.cpp, `GetCoreMemSize(CoreMemType::L1)`)
- **L0A Buffer**: 64 KB (来源: platform.cpp)
- **L0B Buffer**: 64 KB (来源: platform.cpp)
- **L0C Buffer**: 256 KB (来源: platform.cpp)
- **L2 Cache**: 128 MB (来源: platform.cpp)
