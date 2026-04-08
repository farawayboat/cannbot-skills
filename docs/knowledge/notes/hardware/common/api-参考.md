---
type: hardware
platform: "common"
verified: true
source: "SDK / CANN docs"
tags: [hardware, verified]
related_apis: []
note_id: hw_api-参考
aliases: [hw_api-参考]
---

# API 参考

硬件参数应通过 API 动态获取，不应硬编码：

```cpp
#include "tiling/platform/platform_ascendc.h"

auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());

// 核数
uint32_t coreNum = platform.GetCoreNum();        // 分离模式返回 AIV 数量
uint32_t aicNum = platform.GetCoreNumAic();       // AIC 数量
uint32_t aivNum = platform.GetCoreNumAiv();       // AIV 数量

// 内存大小
uint64_t ubSize;
platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);

// 带宽
uint64_t bw;
platform.GetCoreMemBw(platform_ascendc::CoreMemType::HBM, bw);

// blockDim
uint32_t blockDim = platform.CalcTschBlockDim(sliceNum, aicNum, aivNum);
context->SetBlockDim(blockDim);
```

来源: `tiling/platform/platform_ascendc.h` SDK 头文件
