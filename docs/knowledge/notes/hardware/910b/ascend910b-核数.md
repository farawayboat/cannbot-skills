---
type: hardware
platform: "910b"
verified: true
source: "SDK / CANN docs"
tags: [hardware, verified]
related_apis: []
note_id: hw_ascend910b-核数
aliases: [hw_ascend910b-核数]
---

# 核数

- **910B1/B2 AI Core (AIC)**: 24 (来源: platform.cpp, `GetCoreNumAic()`)
- **910B1/B2 Vector Core (AIV)**: 48 (来源: platform.cpp, `GetCoreNumAiv()`)
- **910B3 AI Core (AIC)**: 20 (来源: platform.cpp)
- **910B3 Vector Core (AIV)**: 40 (来源: platform.cpp)
- **AIC:AIV 比**: 1:2 (来源: platform.cpp)
- **910B1/B2 `GetCoreNum()` 返回值**: 48 (来源: platform.cpp)
- **910B3 `GetCoreNum()` 返回值**: 40 (来源: platform.cpp)
