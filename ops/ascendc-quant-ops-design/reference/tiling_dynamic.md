# tileLength 动态化与 UB 预算（Ascend C arch35 / Quant 算子族）

> 适用范围：所有 quant 类算子（real/fake/dynamic），尤其 arch35 regbase 实现。
> 目标：把 Tiling 中 `tileLength` 从 magic number（如 2048）改造为按"同一时刻 UB 最大存活节点 + 芯片 UB 总大小"动态求值，并给小数据兜底。
> 主要参考：fake_quant_affine_cachemask 本工程实测；`ops-nn/quant/quantize/op_host/arch35/quantize_tiling_arch35.cpp` 的 `CalcMaxBaseLen / CalcPerTensorUBFactor / CalcPerChannelUBFactor`。

---

## 0. 总原则

| ❌ 反模式 | ✅ 推荐做法 |
|---|---|
| `constexpr TILE_LENGTH = 2048;` 硬编码 | 用平台 API 查 UB 大小，按活节点字节预算反推 |
| `blockFactor` 按 32B（8 elem）对齐 | 按 **VL=64**（fp32 VF 步）对齐 |
| 小数据照旧用大 tileLength 浪费启动开销 | 经验阈值兜底（如 totalNum ≤ 4096 → tileLen=512） |
| 把 scale/zp 标量值写进 TilingData | 让 kernel 从 GM 读，per-channel 可平滑扩展 |
| 把 VF 寄存器 (`RegTensor`) 计入 UB 预算 | RegTensor 在向量寄存器里，**不占 UB** |

---

## 1. UB 活节点分析（数据流 → 字节预算）

### 1.1 定义

**"同一时刻最大存活节点"**：指 Compute 一个 tile 周期内、UB 中同时存在的 LocalTensor / TBuf。

枚举范围：
- 所有 `pipe_.InitBuffer(queue, bufferNum, size)` 申请的 queue tensor
- 所有 `pipe_.InitBuffer(buf, size)` 申请的常驻 TBuf
- **不算**：VF 内部 `RegTensor`（在寄存器，非 UB）

### 1.2 字节模型

对每个 UB 活节点：

```
node_total_bytes = node.bytesPerElem × tileLength × node.dbFactor + node.fixedBytes
```

- `bytesPerElem` —— 该 tensor 单元素字节
- `dbFactor` —— DoubleBuffer 用 2，单 buffer 用 1
- `fixedBytes` —— 与 tileLength 无关的固定开销（如标量 queue 取 32B/个）

### 1.3 数据结构（**可粘贴模板**）

把活节点写成 `constexpr` 数组，扩展 TilingKey 时只增条目、不改算法：

```cpp
struct UBLiveNodeProfile {
    const char* name;      // 仅用于日志/排查
    int32_t bytesPerElem;  // 0 表示纯固定开销
    int32_t dbFactor;      // 1 或 2
    int32_t fixedBytes;    // tileLength 无关
};

// K_PT_FP32_INT32：per-tensor + x/scale=fp32 + zp=int32
constexpr UBLiveNodeProfile kPTFp32Int32Nodes[] = {
    {"inQueueX",      sizeof(float),    2, 0   },  // DB
    {"outQueueY",     sizeof(float),    2, 0   },  // DB
    {"outQueueMask",  sizeof(uint8_t),  2, 0   },  // DB
    {"inQueueScale",  0,                1, 32  },  // 标量 1 个 block
    {"inQueueZp",     0,                1, 32  },  // 标量 1 个 block
};
// → bytesPerElem 总和 = (4 + 4 + 1) × 2 = 18 B/elem
// → fixedBytes 总和  = 64 B
```

**多 TilingKey 路径** 各列一份 `UBLiveNodeProfile[]`：

| TilingKey | 主要差异 |
|---|---|
| K_PT_FP32_INT32 | 上表，标量 scale/zp |
| K_PT_FP16_INT32 | inQueueX/outQueueY 改 `sizeof(half)`；中间 fp32 寄存器不入 UB |
| K_PC_FP32_INT32 | scale/zp 变 tile-scaled 向量：`{"inQueueScale", sizeof(float), 2, 0}` |
| K_PC_FP32_INT32 + `scaleInvBuf_` | 多一个 `{"scaleInvBuf", sizeof(float), 1, 0}` 存 1/scale |

> per-channel 的 scale 走 vector 路径时 `scaleInvBuf_` 用单 buffer 即可（reciprocal 一次性算完不变），无需 DB。

---

## 2. 求 tileLength（**可粘贴函数**）

```cpp
constexpr int64_t VL_FP32             = 64;   // fp32 VF 通道数 = VECTOR_REG_WIDTH / sizeof(float)
constexpr int64_t RESERVED_UB         = 1024; // 安全余量：stack/event/SPR/未识别开销
constexpr int64_t EMPIRICAL_SMALL_THRESHOLD = 4096;  // 小数据阈值
constexpr int64_t EMPIRICAL_SMALL_TILE_LEN  = 512;   // 小数据兜底 tileLength

// 编译期求和（C++14 不支持 constexpr 循环，手动展开 + static_assert 兜底）
constexpr int64_t SumBytesPerElem(const UBLiveNodeProfile* arr, size_t n) {
    return (n == 0) ? 0
         : (arr[0].bytesPerElem * arr[0].dbFactor) + SumBytesPerElem(arr + 1, n - 1);
}
constexpr int64_t SumFixedBytes(const UBLiveNodeProfile* arr, size_t n) {
    return (n == 0) ? 0 : arr[0].fixedBytes + SumFixedBytes(arr + 1, n - 1);
}

static int64_t ComputeTileLength(
    int64_t totalNum,
    int64_t blockFactor,
    int64_t ubSize,
    const UBLiveNodeProfile* nodes, size_t nodeCount)
{
    constexpr int64_t bytesPerElem = SumBytesPerElem(nodes, nodeCount);
    constexpr int64_t fixedBytes   = SumFixedBytes(nodes, nodeCount);

    // 1) 小数据兜底
    if (totalNum <= EMPIRICAL_SMALL_THRESHOLD) {
        int64_t alignedNum = CeilAlign(totalNum, VL_FP32);
        return std::min<int64_t>(EMPIRICAL_SMALL_TILE_LEN, alignedNum);
    }

    // 2) UB 上限
    int64_t avail      = ubSize - fixedBytes - RESERVED_UB;
    int64_t maxTileLen = avail / bytesPerElem;
    int64_t tileLen    = (maxTileLen / VL_FP32) * VL_FP32;  // floor 到 VL

    // 3) 单核数据不够，收敛到 blockFactor 上限
    if (blockFactor < tileLen) {
        tileLen = CeilAlign(blockFactor, VL_FP32);
    }

    return std::max<int64_t>(tileLen, VL_FP32);
}
```

> 实际项目里如果 `nodes/nodeCount` 在编译期就能确定，可以把它做成 `template<const UBLiveNodeProfile (&Nodes)[N]>` 让 `SumBytesPerElem` 真正 `constexpr`；C++14 用上面的递归即可。

---

## 3. 平台 UB 大小获取

```cpp
fe::PlatFormInfos* platformInfoPtr = context->GetPlatformInfo();
OP_CHECK_NULL_WITH_CONTEXT(context, platformInfoPtr);
auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfoPtr);

uint64_t ubSize = 0;
ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
OP_CHECK_IF(ubSize == 0, OP_LOGE(context, "ubSize is 0"), return ge::GRAPH_FAILED);

int64_t coreNum = ascendcPlatform.GetCoreNumAiv();
OP_CHECK_IF(coreNum == 0, OP_LOGE(context, "coreNum is 0"), return ge::GRAPH_FAILED);
```

| 平台 | UB 大小 | aiv coreNum |
|---|---|---|
| Ascend 910B | 192 KB | 20–25 |
| Ascend 910_93 | 192 KB | 25 |
| Ascend 950 (arch35) | 248 KB | 25–40 |

实际值以 `GetCoreMemSize` 返回为准；硬编码会跨平台失效。

---

## 4. 多核切分（blockFactor）

### 4.1 算法

```cpp
constexpr int64_t VL_FP32 = 64;

int64_t blockFactor     = CeilAlign(CeilDiv(totalNum, coreNum), VL_FP32);  // 按 VL 对齐
int64_t usedCoreNum     = CeilDiv(totalNum, blockFactor);
int64_t blockTailFactor = totalNum - blockFactor * (usedCoreNum - 1);
context->SetBlockDim(usedCoreNum);
```

### 4.2 为什么按 VL 对齐而不是 32B

- 32B 对齐（fp32 = 8 elem）只满足 DMA 最小粒度
- **VF 主循环按 VL=64 步进**，blockFactor 不是 VL 倍数会导致每核末尾要单独处理 8/16/32 个 tail，浪费指令
- VL 对齐 = 32B 对齐的超集，DMA 也满足

---

## 5. 完整 Tiling 入口（**可粘贴骨架**）

```cpp
static ge::graphStatus XxxQuantTilingFunc(gert::TilingContext* context) {
    // 1) 平台
    int64_t coreNum = 0;
    uint64_t ubSize = 0;
    OP_CHECK_IF(GetPlatformInfo(context, &coreNum, &ubSize) != ge::GRAPH_SUCCESS, ..., FAIL);

    // 2) shape / dtype / attr
    int64_t totalNum  = context->GetInputShape(0)->GetStorageShape().GetShapeSize();
    ge::DataType xDt  = context->GetInputDesc(0)->GetDataType();
    ge::DataType zpDt = context->GetInputDesc(2)->GetDataType();
    // ... attrs ...

    // 3) workspace
    context->GetWorkspaceSizes(1)[0] = WS_SYS_SIZE;

    // 4) tiling data
    auto* tiling = context->GetTilingData<XxxQuantTilingData>();
    memset_s(tiling, sizeof(*tiling), 0, sizeof(*tiling));
    tiling->totalNum  = totalNum;
    tiling->quantMin  = qmin;
    tiling->quantMax  = qmax;
    tiling->axis      = axis;

    // 空张量短路
    if (totalNum == 0) {
        tiling->blockFactor = 0;
        tiling->blockTailFactor = 0;
        tiling->tileLength = 0;
        context->SetBlockDim(1);
        ASCENDC_TPL_SEL_PARAM(context, ...);
        return ge::GRAPH_SUCCESS;
    }

    // 5) 多核切分（VL 对齐）
    int64_t blockFactor     = CeilAlign(CeilDiv(totalNum, coreNum), VL_FP32);
    int64_t usedCoreNum     = CeilDiv(totalNum, blockFactor);
    int64_t blockTailFactor = totalNum - blockFactor * (usedCoreNum - 1);
    tiling->blockFactor     = blockFactor;
    tiling->blockTailFactor = blockTailFactor;
    context->SetBlockDim(usedCoreNum);

    // 6) tileLength 动态求
    const UBLiveNodeProfile* nodes = SelectNodes(xDt, zpDt);  // 按 dtype 选活节点表
    size_t nodeCount               = SelectNodeCount(xDt, zpDt);
    tiling->tileLength = ComputeTileLength(totalNum, blockFactor,
                                           static_cast<int64_t>(ubSize),
                                           nodes, nodeCount);

    // 7) 日志（便于 review）
    OP_LOGD(context,
        "tiling: ubSize=%lu bytesPerElem=%ld fixedBytes=%ld tileLength=%ld "
        "blockFactor=%ld usedCoreNum=%ld totalNum=%ld",
        ubSize, SumBytesPerElem(nodes, nodeCount), SumFixedBytes(nodes, nodeCount),
        tiling->tileLength, blockFactor, usedCoreNum, totalNum);

    // 8) TilingKey
    ASCENDC_TPL_SEL_PARAM(context,
        static_cast<uint32_t>(xDt), static_cast<uint32_t>(zpDt), perMode);
    return ge::GRAPH_SUCCESS;
}
```

---

## 6. TilingData 设计约定

```cpp
struct XxxQuantTilingData {
    int64_t totalNum        = 0;   // numel(x)，拉平后元素总数
    int64_t blockFactor     = 0;   // 每核处理元素数（VL 对齐）
    int64_t blockTailFactor = 0;   // 最后一核处理元素数 ≤ blockFactor
    int64_t tileLength      = 0;   // 单核内单次 UB 步长（VL 对齐）
    int64_t quantMin        = 0;   // Attr 透传
    int64_t quantMax        = 0;   // Attr 透传
    int64_t axis            = -1;  // per-channel 才用；per-tensor 占位
    // scale/zp 标量值不存进来 —— 让 kernel 从 GM 经 inQueueScale/inQueueZp 取
    //   理由：per-channel 扩展时 scale/zp 是向量，TilingData 不需要改结构
};
```

**关键约定**：

| 字段 | 写不写 | 理由 |
|---|---|---|
| `scaleVal` / `zpVal` 标量 | ❌ 不写 | 跨 per-tensor / per-channel 共享同一结构 |
| `tileLength` | ✅ 必写 | kernel `InitBuffer(... tileLength × sizeof(T))` 依赖 |
| `axis` 占位 | ✅ 写 | per-tensor 也保留，多 TilingKey 共享结构体 |
| `coreNum` / `usedCoreNum` | ❌ 不写 | kernel 由 `blockFactor` + `totalNum` 派生 |

---

## 7. 单元测试要点

UT（仅 op_host）必须覆盖：

| 用例 | 期望 |
|---|---|
| 大数据（totalNum ≥ 100 万） | tileLength > VL 且 ≤ maxTileLen；blockFactor VL 对齐 |
| 小数据（totalNum ≤ 4096） | tileLength = 兜底值 512（或 ≤ 兜底值且 VL 对齐） |
| 空张量（totalNum = 0） | tileLength=0, blockFactor=0, blockDim=1，不崩 |
| 单核满载（totalNum < coreNum × VL） | usedCoreNum < coreNum；blockTailFactor 正确 |
| 非对齐 numel（如 1023） | blockTailFactor = totalNum mod blockFactor，无越界 |
| dtype 切换 | 同 totalNum 下 fp32 与 fp16 路径的 tileLength 不同（fp16 因 bytesPerElem 减半 ≈ 2× tileLength） |

---

## 8. 性能影响实测（fake_quant_affine_cachemask K_PT_FP32_INT32 / ascend950）

| tileLength 来源 | 值 | UB 利用率 | 每核迭代次数（numel=1M） |
|---|---|---|---|
| 旧版 magic = 2048 | 2048 | ~14% | ~488 次 |
| 动态求 | 14016 | ~95% | ~72 次 |

迭代次数减少近 7× → CopyIn/Compute/CopyOut 流水启动开销摊薄、L2 命中率提升、IPC 提升。

---

## 9. 反模式清单

| ❌ | 为什么不行 |
|---|---|
| `tileLength = 2048;`（不查平台） | 跨平台 / 跨 dtype 失配；arch35 UB 248K 远大于 910B 192K |
| 只算 inQueueX，不算 outQueueY/Mask | 漏算最致命，UB 越界后行为不可预测 |
| 算 RegTensor 进 UB | RegTensor 在 vreg；多算会浪费 tileLength |
| 把 DB 写死 ×2，不写进 profile | TilingKey 切到单 buffer 时算错 |
| 不留 `RESERVED_UB`（1024） | event/SPR/stack 隐性开销冲掉最后几条指令 |
| blockFactor 按 32B 而非 VL 对齐 | 每核末尾几 VF 步空跑 |
| 没有小数据兜底 | numel=128 也按 14K tileLength 分配，启动 + UB 都浪费 |

---

## 10. 与 VF / Compute 的耦合

- `tileLength % VL == 0` 是 VF 主循环正确性的前提（[vf_microapi_patterns.md §4.3](vf_microapi_patterns.md)）
- 改 VF 实现时新增寄存器**不影响**本文件计算（RegTensor 不在 UB）
- 改 VF 实现时若新增 UB 中间 TBuf（如 per-channel `scaleInvBuf_`），**必须**把它加进 `UBLiveNodeProfile[]`
- mask 输出 256B 对齐（Compare 约束）已被 VL=64（fp32, 256B）对齐覆盖
