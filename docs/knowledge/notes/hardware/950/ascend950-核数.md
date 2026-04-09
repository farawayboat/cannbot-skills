---
type: hardware
platform: "950"
verified: true
source: "SDK / CANN docs"
tags: [hardware, verified]
related_apis: []
note_id: hw_ascend950-核数
aliases: [hw_ascend950-核数]
---

# 核数

- **AI Core (AIC)**: 32 (来源: platform.cpp, `GetCoreNumAic()`)
- **Vector Core (AIV)**: 64 (来源: platform.cpp, `GetCoreNumAiv()`)
- **AIC:AIV 比**: 1:2 (来源: platform.cpp)
- **`GetCoreNum()` 返回值**: 64 (来源: platform.cpp -- 分离模式返回 AIV 数量)
