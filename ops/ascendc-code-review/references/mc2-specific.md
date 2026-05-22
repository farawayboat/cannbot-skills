# MC2 领域代码检视规则

> **MC2 = Matrix Computation Communication**（矩阵计算通信融合算子框架）
>
> 将 HCCL 集合通信与矩阵乘法计算融合为单一算子，减少 kernel launch 开销，实现通信与计算流水线并行。
>
> **通算融合算子类别**：
>
> | 类别 | 通信算子 | 计算算子 | 典型举例 | 核心检视关注点 |
> |------|---------|---------|---------|-------------|
> | TP权重聚合 | AllGather | Matmul | AllGatherMatmul | 流同步、核间同步、全局参数一致性 |
> | TP输出分发 | ReduceScatter | Matmul | MatmulReduceScatter | 流同步、核间同步、CCU数据量限制 |
> | 全局归约 | AllReduce | Matmul | MatmulAllReduce | SyncAll生效、流同步、全局参数一致性 |
> | EP专家分发 | AllToAll/AllToAllv | GroupedMatmul | AlltoAllvGroupedMatMul | 专家路由校验、CCU数据量限制、参数一致性 |
> | 大EP分发组合 | AllToAllv + GroupedMatmul | Matmul | MoeDistributeDispatch/Combine | 专家路由校验、量化精度、参数一致性 |
> | 超级MoE | 多种通信 | GroupedMatmul | MegaMoe | 专家路由校验、多通信域、量化精度 |
>
> **核心特点**：HCCL通信集成、TP/EP分布式推理支持、量化（MX/TT/pertensor/perblock）、CCU/AICPU双通信模式、多轮流水线并行

---

> **适用场景**：通信计算融合算子的代码检视
>
> **使用方式**：本规则作为 ascendc-code-review skill 的领域特定补充，由场景决策树决定启用时机
>
> **检视前置要求**：涉及 HCCL 通信 API（HcomAllGather/HcomAllReduce/HcomReduceScatter/HcomAllToAllv/InitV2/Finalize/HcclDataType）时，必须使用 `ascendc-docs-search` skill 查阅官方文档确认参数约束，禁止凭记忆或推测判断

---

## PR 差异→规则速查

> **使用方法**：查看 PR 差异代码中的关键词，匹配下表，仅阅读对应分类的规则。无需一次阅读全部规则。

| 差异关键词 | 对应分类 | 应读规则 | 典型搜索命令 |
|-----------|---------|---------|------------|
| `HcomAllGather` / `HcomAllReduce` / `HcomReduceScatter` / `HcomAllToAllv` | 通信同步 + HCCL API | MC2-01~04, MC2-18~19 | `grep -rn "HcomAllGather\|HcomAllReduce\|HcomReduceScatter\|HcomAllToAllv"` |
| `SyncAll` / `SetFlag` / `WaitFlag` / `PipeBarrier` | 通信同步 | MC2-01~03 | `grep -rn "SyncAll\|SetFlag\|WaitFlag\|PipeBarrier"` |
| `InitV2` / `Finalize` / `Hccl<` / `SetCcTiling` / `GetHcclContext` | HCCL 通信 API | MC2-18 | `grep -rn "InitV2\|Finalize\|Hccl<\|SetCcTiling\|GetHcclContext"` |
| `HcclDataType` / `HcclReduceOp` / `HCCL_DATA_TYPE` | HCCL 通信 API | MC2-18 | `grep -rn "HcclDataType\|HcclReduceOp\|HCCL_DATA_TYPE"` |
| `AlltoAllV` / `AlltoAllv` / `sendCounts` / `recvCounts` | HCCL 通信 API | MC2-19 | `grep -rn "AlltoAllV\|AlltoAllv\|sendCounts\|recvCounts"` |
| `expert` / `expertNum` / `expertIndices` / `dispatch` / `combine` | MoE 专家路由 | MC2-05~08 | `grep -rn "expert\|expertNum\|expertIndices\|dispatch\|combine"` |
| `GetAttrPointer` / `GetAttr` | MoE 专家路由 | MC2-08 | `grep -rn "GetAttrPointer\|GetAttr"` |
| `quant` / `QuantMode` / `scale` / `MX` / `pertensor` / `perblock` | 量化精度 | MC2-09~12 | `grep -rn "quant\|QuantMode\|scale\|MX\|pertensor\|perblock"` |
| `Cast` / `FP8` / `BF16` / `INT8` | 量化精度 | MC2-11 | `grep -rn "Cast.*FP8\|Cast.*BF16\|Cast.*INT8"` |
| `epWorldSize` / `tpWorldSize` / `rankOffset` | 量化精度 + 硬件 | MC2-12, MC2-13 | `grep -rn "epWorldSize\|tpWorldSize\|rankOffset"` |
| `CCU` / `AICPU` / `256` | 硬件约束 | MC2-13 | `grep -rn "CCU\|AICPU\|256.*1024.*1024"` |
| `groupName` / `hcom` / `SetGroupName` | 安全 | MC2-15 | `grep -rn "groupName\|hcom\|SetGroupName"` |
| `kernel_operator.h` / `ASC_DEVKIT_MAJOR` | 编译规范 | MC2-16 | `grep -rn "kernel_operator.h\|ASC_DEVKIT_MAJOR"` |
| `Mc2CcTilingConfig` / `MC2HcomTopology` | API 使用 | MC2-17, MC2-18 | `grep -rn "Mc2CcTilingConfig\|MC2HcomTopology"` |
| `OP_LOGE` / `OP_LOGD` / `%ld` / `%lu` | 量化精度 + MoE | MC2-07, MC2-09, MC2-10 | `grep -rn "OP_LOGE\|OP_LOGD"` |
| `stride` / `contiguous` | 硬件约束 | MC2-14 | `grep -rn "stride\|contiguous"` |

---

## 场景识别

> **检视 MC2 算子时，先识别通信场景类别，再选取规则子集。**

| 类别 | 通信 API | 典型举例 | 应读规则 |
|------|---------|---------|---------|
| **TP 权重聚合** | `HcomAllGather` | AllGatherMatmul | MC2-01~04, MC2-13, MC2-18~19 |
| **TP 输出分发** | `HcomReduceScatter` | MatmulReduceScatter | MC2-01~04, MC2-13, MC2-18~19 |
| **全局归约** | `HcomAllReduce` | MatmulAllReduce | MC2-01~04, MC2-18~19 |
| **EP 专家分发** | `HcomAllToAllv` | AlltoAllvGroupedMatMul | MC2-01~04, MC2-05~08, MC2-13, MC2-19 |
| **大EP分发组合** | `HcomAllToAllv` + expert | MoeDistributeDispatch/Combine | MC2-05~08, MC2-09~12, MC2-19 |
| **超级MoE** | 多种通信 + expert | MegaMoe | MC2-05~08, MC2-09~12, MC2-19 |

**识别方法**：搜索代码中的通信 API 调用：
- `HcomAllGather` → TP 权重聚合
- `HcomReduceScatter` → TP 输出分发
- `HcomAllReduce` → 全局归约
- `HcomAllToAllv` → EP 专家分发或大EP分发组合（看是否有 expert 关键词）
- `expert`/`dispatch`/`combine` → 大EP分发组合

---

## 规则快查索引

| 条例编号 | 规则名称 | 严重级别 | 适用范围 | PR 触发关键词 |
|---------|---------|---------|---------|-------------|
| MC2-01 | 核间同步必要性 | `[红线]` | Kernel侧 | `for.*round`, `Hcom*` |
| MC2-02 | 流同步正确性 | `[红线]` | Kernel侧 | `SetFlag`, `WaitFlag`, `PipeBarrier` |
| MC2-03 | SyncAll 同步生效 | `[红线]` | Kernel侧 | `SyncAll`, `matmul_all_reduce` |
| MC2-04 | 全局操作一致性 | `[红线]` | Host/Kernel | `Hcom*`, `rankId` 条件分支 |
| MC2-05 | 专家索引边界检查 | `[红线]` | Kernel侧 | `expertIndices`, `expertIds` |
| MC2-06 | 专家分发组合一致性 | `[红线]` | Host/Kernel | `dispatch`, `combine`, `expertPerRank` |
| MC2-07 | 专家参数校验与日志 | `[红线]` | Host侧 | `expertNum`, `OP_LOGE` |
| MC2-08 | MoE 属性获取规范 | `[红线]` | Host侧 | `GetAttrPointer` |
| MC2-09 | 量化参数类型一致性 | `[红线]` | Host/Kernel | `quant`, `scale`, `%ld`/`%lu` |
| MC2-10 | 量化模式校验完整性 | `[红线]` | Host侧 | `QuantMode`, `quantMode` |
| MC2-11 | 量化精度保护 | `[红线]` | Kernel侧 | `Cast`, `FP8`, `BF16` |
| MC2-12 | EP/TP 配置类型匹配 | `[红线]` | Host侧 | `epWorldSize`, `tpWorldSize` |
| MC2-13 | CCU 通信数据量限制 | `[红线]` | Host侧 | `CCU`, `256MB` |
| MC2-14 | Tiling 校验与结构规范 | `[设计原则]` | Host侧 | `tiling`, `struct`, `stride` |
| MC2-15 | PTA 通信域字符串深拷贝 | `[红线]` | Host侧 | `groupName`, `hcom` |
| MC2-16 | 禁止直接引用 kernel_operator.h | `[红线]` | Kernel侧 | `kernel_operator.h` |
| MC2-17 | HCCL API 参数查阅验证 | `[红线]` | Host/Kernel | `Mc2CcTilingConfig`, `GetHcclContext` |
| MC2-18 | HCCL 通信生命周期与参数 | `[红线]` | Host/Kernel | `InitV2`, `Finalize`, `HcclDataType` |
| MC2-19 | AlltoAllV 跨 rank 参数一致性 | `[红线]` | Host/Kernel | `AlltoAllV`, `sendCounts` |

---

## 一、通信同步规则

> **触发条件**：PR 差异中出现 `HcomAllGather` / `HcomAllReduce` / `HcomReduceScatter` / `HcomAllToAllv` / `SyncAll` / `SetFlag` / `WaitFlag` / `PipeBarrier`
>
> **检视原则**：MC2 算子融合了计算与通信，多轮流水线中同步是首要风险点。检视时追踪每轮计算→通信→计算的数据流，确认同步屏障存在且正确。

### MC2-01: 核间同步必要性 `[Kernel]` `[红线]`

**规则**：多轮计算和集合通信之间，必须增加核间同步，防止上一轮计算结果未写入通信缓冲区就启动通信。

**搜索方法**：先定位循环 `grep -rn "for.*round\|for.*loop" <file>`，再搜索循环体内的 `Hcom*` 通信调用，确认每轮通信前有 `SyncFunc` 或 `SetFlag+WaitFlag`。

**判断标准**：
- 循环中通信调用前缺少同步屏障 → **风险**（数据踩踏）
- 每轮通信前有 SyncFunc 或 SetFlag+WaitFlag → **安全**

**错误示例**（PR#4749/4748 AllGatherMatmul sync fix）：
```cpp
for (int i = 0; i < roundNum; i++) {
    ComputeRound();
    HcomAllGather();  // 缺少同步，上一轮结果未完成就启动通信
}
```

**正确示例**：
```cpp
for (int i = 0; i < roundNum; i++) {
    ComputeRound();
    SyncFunc<HardEvent::S_MTE3>();  // 确保计算结果写入通信缓冲区
    HcomAllGather();
}
```

---

### MC2-02: 流同步正确性 `[Kernel]` `[红线]`

**规则**：SetFlag/WaitFlag 必须顺序正确（SetFlag 先于 WaitFlag）、EVENT_ID 匹配；依赖特定 buffer 的操作必须有对应 PipeBarrier。

**搜索方法**：
1. `grep -rn "SetFlag.*HardEvent\|WaitFlag.*HardEvent" <file>` — 检查同对使用相同 EVENT_ID 且 SetFlag 先于 WaitFlag
2. `grep -rn "PipeBarrier" <file>` — 统计同一函数中连续 PipeBarrier<PIPE_V> 数量
3. 检查 Add/ReduceSum 等依赖 broadcastBuffer/reduceBuffer 的操作前是否有 PipeBarrier<PIPE_V>

**判断标准**：
- WaitFlag 先于 SetFlag → **风险**（死等）
- 同对 SetFlag/WaitFlag EVENT_ID 不匹配 → **风险**（同步失效）
- Add/ReduceSum 依赖 buffer 但缺少 PipeBarrier → **风险**（数据依赖未保护）
- 连续超过 3 个 PipeBarrier<PIPE_V> → **性能问题**（应分析是否可合并）

**错误示例**（PR#4377 zhangshuoleiokok 检视）：
```cpp
// 问题一：WaitFlag先于SetFlag → 死等
WaitFlag<HardEvent::MTE1_M>(EVENT_ID);
SetFlag<HardEvent::MTE1_M>(EVENT_ID);

// 问题二：Add依赖reduceBuffer但缺少PipeBarrier<PIPE_V>
Add(output, reduceBuffer, tempBuffer);  // reduceBuffer数据未就绪
```

**正确示例**（matmul_all_reduce/op_kernel/arch31/matmul_compute_weight_quant.h）：
```cpp
SetFlag<HardEvent::MTE2_S>(EVENT_ID7);  // SetFlag先执行
WaitFlag<HardEvent::MTE2_S>(EVENT_ID7); // 同对相同EVENT_ID
```

---

### MC2-03: SyncAll 同步生效 `[Kernel]` `[红线]`

**规则**：通算并行场景下，SyncAll 必须确保 V 核同步生效，否则 matmul 和后续计算在 UB 互相踩踏。

**搜索方法**：`grep -rn "SyncAll" <file>` — 在 MatmulAllReduce 等通算并行场景中，确认每轮流水线关键位置有 SyncAll。

**判断标准**：
- 通算并行场景中缺少 SyncAll → **风险**（V核数据踩踏，精度问题或卡死）
- SyncAll 在每轮流水线关键位置存在 → **安全**

**代码仓验证**（matmul_all_reduce/op_kernel/arch35/matmul_all_reduce_empty_tensor_k_general.h:68,77,115,120,126,132,144）：
```cpp
SyncAll();  // 通算并行场景中7处调用，确保V核同步生效
```

---

### MC2-04: 全局操作一致性 `[Host/Kernel]` `[红线]`

**规则**：AllGather / AllReduce / AllToAll 等全局通信操作，所有 rank 的参数必须一致。不同 rank 传不同数据量会导致集合通信卡死或结果错误。

**搜索方法**：`grep -rn "HcomAllGather\|HcomAllReduce\|HcomReduceScatter\|HcomAllToAllv" <file>` — 追踪参数来源是否有 `rankId` 条件分支导致参数差异。

**判断标准**：
- 通信参数在 rank 条件分支中不同 → **风险**（集合通信卡死）
- 新增条件分支导致某些平台（A3/A5）下参数获取失败 → **风险**
- 所有 rank 参数一致且所有平台路径可达 → **安全**

**错误示例**：
```cpp
if (rankId == 0) {
    HcomAllGather(dataSize);      // rank0
} else {
    HcomAllGather(dataSize / 2);  // 不一致 → 集合通信卡死
}
```

**检视要点补充**（PR#5351 liuboxi）：新增条件分支时需确认所有平台（A3/A5）路径可达，否则可能导致功能失效。

---

## 二、MoE 专家路由规则

> **触发条件**：PR 差异中出现 `expert` / `expertNum` / `expertIndices` / `dispatch` / `combine` / `GetAttrPointer`
>
> **检视原则**：MoE 架构涉及专家路由与分发组合，追踪专家索引数据流：路由→分发→计算→组合，确保边界、一致性和参数校验。

### MC2-05: 专家索引边界检查 `[Kernel]` `[红线]`

**规则**：专家索引数组访问前必须进行边界检查，防止越界访问导致 UB 访问越界或计算错误。

**搜索方法**：`grep -rn "expertIndices\|expertIds\|expertIdx" <file>` — 定位数组访问，确认访问前有范围校验。

**判断标准**：
- 数组访问无范围检查 → **风险**（越界访问）
- 有 `if (expertNum > MAX_EXPERT_NUM)` 校验 → **安全**

**错误示例**（PR#4972 megaMoe rowIndex bugfix）：
```cpp
int expertIdx = expertIndices[tokenIdx];  // 无边界保护
```

**正确示例**：
```cpp
if (expertNum > MAX_EXPERT_NUM) {
    OP_LOGE("expertNum %ld exceeds limit %ld", expertNum, MAX_EXPERT_NUM);
    return ge::GRAPH_FAILED;
}
int expertIdx = expertIndices[tokenIdx];
```

---

### MC2-06: 专家分发组合一致性 `[Host/Kernel]` `[红线]`

**规则**：Dispatch 和 Combine 操作的专家对应关系必须一致，参数配置必须匹配。

**搜索方法**：比对 `moe_distribute_dispatch` 和 `moe_distribute_combine` 目录下的 tiling 参数（`expertPerRank`、`sharedExpert` 等），确认值和命名一致。

**判断标准**：
- 两侧参数值不一致 → **风险**（跨 server 通信失败）
- 参数命名不统一（如 BS/Bs）→ **风险**（理解歧义）
- 参数一致且命名统一 → **安全**

**真实检视案例**（PR#4542 D&C cross-server fix）：Dispatch 和 Combine 参数不一致导致跨 server 通信失败。

---

### MC2-07: 专家参数校验与日志 `[Host]` `[红线]`

**规则**：expertNum、capacityFactor 等 MoE 参数必须进行合法性校验；日志信息必须精确——包含参数名和实际值，拼写和格式化字符串必须正确。

**搜索方法**：`grep -rn "OP_LOGE.*expert\|OP_LOGD.*expert\|OP_LOGE.*lager\|OP_LOGE.*Num" <file>` — 检查日志拼写、格式化字符串与变量类型是否匹配。

**判断标准**：
- 拼写错误（lager → larger）→ **修正**
- 格式化字符串与变量类型不匹配（int64_t 用 %lu → 应用 %ld）→ **修正**
- 错误日志缺少参数名和实际值（如 "does not support mode" 无具体值）→ **补充**
- 错误日志写明具体原因（空指针→说明是空指针；长度不符→说明合法范围）→ **安全**

**错误示例**：
```cpp
OP_LOGE("The expert Num is lager than MAX, value %lu", expertNum);
// lager → larger（拼写错误）；int64_t 应使用 %ld 而非 %lu
```

**检视要点补充**（PR#5351 ryan_li）：`strnlen(groupName, MAX_GROUP_NAME_LENGTH)` 被调用两次时应缓存结果避免重复计算。

---

### MC2-08: MoE 属性获取规范 `[Host]` `[红线]`

**规则**：MoE 相关属性必须从 context 获取（GetAttrPointer），获取类型必须与 IR 原型定义一致。

**搜索方法**：`grep -rn "GetAttrPointer" <file>` — 对比模板参数类型与 IR 原型定义。

**判断标准**：
- `GetAttrPointer<int>` 与 IR 定义 `int64_t` 不一致 → **风险**（类型截断）
- 模板参数与 IR 定义一致 → **安全**

**真实检视案例**（PR#2736/2593）：多个 MC2 算子的 GetAttrPointer 类型与 IR 原型定义不一致。

---

## 三、量化精度规则

> **触发条件**：PR 差异中出现 `quant` / `QuantMode` / `scale` / `MX` / `pertensor` / `perblock` / `Cast` / `FP8` / `BF16` / `%ld` / `%lu`

### MC2-09: 量化参数类型一致性 `[Host/Kernel]` `[红线]`

**规则**：quantMode、scale 等量化参数的类型声明必须与使用一致，格式化字符串必须匹配变量类型。

**搜索方法**：对每个量化参数变量，从声明追踪到所有使用点（打印、校验、赋值），`grep -rn "quantMode\|quant.*scale" <file>` 定位声明，再追踪使用点。

**判断标准**：
- 类型链路不一致（声明 int64_t 但打印用 %d）→ **风险**（截断）
- bool 变量做 uint32 类型转换 → **风险**（多余转换）
- 类型一致且格式化字符串匹配 → **安全**

**类型映射参考**：

| 变量类型 | 正确格式化 | 错误格式化 |
|---------|----------|----------|
| `int64_t` | `%ld` | `%d`(截断) / `%lu`(类型不匹配) |
| `uint64_t` | `%lu` | `%d`(截断) / `%ld`(类型不匹配) |
| `int32_t` | `%d` | `%ld`(无意义扩展) |
| `bool` | 直接判断 | `%d`(多余类型转换) |

**真实检视案例**（PR#5481 macech）：`bool isTokenMask = (xActiveMaskStorageShape != nullptr)` 到后面变成 uint32 做了类型转换，建议改成 bool 省一次转换。

---

### MC2-10: 量化模式校验完整性 `[Host]` `[红线]`

**规则**：量化模式校验必须覆盖所有支持的模式（NO_QUANT / MX_QUANT / GROUP_QUANT / TT_QUANT），错误信息必须包含参数名和实际值。

**搜索方法**：`grep -rn "quantMode\|QuantMode" <file>` — 定位校验分支，确认覆盖所有量化模式。

**判断标准**：
- 校验分支遗漏某个量化模式 → **风险**（运行时未覆盖错误）
- 错误日志缺少参数名和实际值 → **风险**（无法诊断）
- 格式化字符串占位符数量与参数数量不匹配 → **风险**（信息丢失）
- quantMode 新增时 tilingKey 编号可能冲突 → **风险**（建议使用不同设计模式）

**错误示例**：
```cpp
// 错误一：缺少实际值，无法诊断
OP_LOGE("Quant template does not support NO_QUANT mode.");

// 错误二：占位符与参数数量不匹配
OP_LOGE("value=%d", QUANT_MX, actualMode);  // 1个%d，2个参数 → actualMode丢失
```

**正确示例**：
```cpp
OP_LOGE("Quant mode %ld is not supported, valid modes: NO_QUANT(%ld), MX_QUANT(%ld)",
        actualMode, NO_QUANT, MX_QUANT);
```

**检视要点补充**（PR#4767 tujun6）：quantMode 新增时 tilingKey 设计存在冲突风险，建议使用不同设计模式避免编号冲突。

---

### MC2-11: 量化精度保护 `[Kernel]` `[红线]`

**规则**：量化/反量化操作必须考虑中间精度保护；高精度向低精度 cast 应使用饱和模式。

**搜索方法**：`grep -rn "Cast.*FP8\|Cast.*BF16\|Cast.*INT8" <file>` — 确认低精度 cast 使用饱和模式或中间精度保护。

**判断标准**：
- 非饱和 cast 导致 FP8/BF16 精度异常 → **风险**
- 量化与非量化路径精度保护不一致 → **风险**
- 使用饱和模式或中间精度保护 → **安全**

**真实检视案例**（PR#5119 moe_init_routing_v3）：高精度向低精度 cast 使用饱和模式修复 FP8 精度异常。

**真实检视案例**（PR#5387 AllGatherMatmul）：量化与非量化路径精度保护不一致导致精度问题。

---

### MC2-12: EP/TP 配置类型匹配 `[Host]` `[红线]`

**规则**：epWorldSize、tpWorldSize 等配置参数的类型必须匹配，避免溢出。

**搜索方法**：`grep -rn "epWorldSize\|tpWorldSize\|rankOffset\|epSize\|tpSize" <file>` — 追踪变量类型链路，确认循环变量与配置参数类型兼容。

**判断标准**：
- 循环变量 int 与 uint64_t 参数比较 → **风险**（大值溢出）
- uint32_t 偏移量在大规模推理场景 → **风险**（溢出）
- 类型匹配且足够大 → **安全**

**错误示例**（PR#4703/4369）：
```cpp
for (int i = 0; i < epSize * tpSize; i++) {  // int × uint64_t 可能溢出
uint32_t offset = baseSize * rankId;           // 大规模推理 uint32_t 可能溢出
```

---

## 四、硬件约束规则

> **触发条件**：PR 差异中出现 `CCU` / `AICPU` / `256` / `stride` / `contiguous` / `tiling.*struct`

### MC2-13: CCU 通信数据量限制 `[Host]` `[红线]`

**规则**：CCU 模式的 AllToAll / AllToAllv 单次传输数据量不得超过 256MB（256 × 1024 × 1024 字节），超过限制会导致算子卡死。

**搜索方法**：计算 `数据量 = 元素数 × dtype字节数 × rank数`，判断是否超过 256 × 1024 × 1024 字节。搜索 Tiling 中是否有拆分策略。

**判断标准**：
- 单次通信数据量超过 256MB 且无拆分策略 → **风险**（卡死）
- 有拆分策略或使用 AICPU 模式规避 → **安全**

**代码仓验证**（allto_allv_grouped_mat_mul/tests/ut/）：
```cpp
size_t sysWorkspaceSize = 256 * 1024 * 1024;  // CCU workspace 256MB 约束
```

---

### MC2-14: Tiling 校验与结构规范 `[Host]` `[设计原则]`

**规则**：校验逻辑应优先放在 Tiling 公共流程中（接口层尽量薄）；tiling struct 需对齐；MC2 算子需校验非连续输入；tiling 并发需安全。

**搜索方法**：
1. `grep -rn "worldSize.*>\|worldSize.*<=" <op_host_dir>` — 过度校验应移至 Tiling
2. `grep -rn "struct.*TilingData" <file>` — 检查内存对齐
3. `grep -rn "stride\|contiguous" <file>` — 非连续输入校验
4. `grep -rn "class.*Tiling.*{" <file>` — tiling 类成员变量读写需并发安全

**判断标准**：
- worldSize 范围校验（如 > 0 && <= 8）→ **过度校验**，应只做 != 0
- tiling struct 未对齐 → **风险**（内存布局问题）
- MC2 算子未检查非连续输入 → **风险**（通信数据错误）
- tiling 类成员变量在多线程读写 → **风险**（需 std::mutex 保护）
- 特殊硬约束（如 k 轴对齐）可放接口层，但 Tiling 必须兜底 → **安全**

**检视要点补充**（PR#4592）：除0场景必须在 Tiling 中拦截，不应依赖接口层。

**检视要点补充**（PR#4456 lcttie）：tiling struct 需对齐；tilingData 类型需 check；需调整至 version 对比隔离。

---

## 五、HCCL 通信 API 规则

> **触发条件**：PR 差异中出现 `InitV2` / `Finalize` / `Hccl<` / `GetHcclContext` / `SetCcTiling` / `HcclDataType` / `HcclReduceOp` / `AlltoAllV` / `sendCounts` / `recvCounts` / `Commit` / `Wait`
>
> **检视原则**：HCCL 是 Ascend C 集合通信的基础库，MC2 算子在 Kernel 侧通过 `Hccl<serverType>` 模板类使用。检视时必须查阅官方文档确认参数约束，禁止凭记忆判断。

### MC2-18: HCCL 通信生命周期与参数 `[Host/Kernel]` `[红线]`

**规则**：HCCL 通信操作必须遵守生命周期（InitV2 → SetCcTiling → Commit → Wait → Finalize）；HcclDataType 必须与实际数据类型匹配；HcclReduceOp 必须与算子语义一致。

**搜索方法**：
1. `grep -rn "InitV2\|Finalize\|SetCcTiling\|Commit\|Wait" <file>` — 确认生命周期完整且配对
2. `grep -rn "HcclDataType\|HCCL_DATA_TYPE\|HcclReduceOp\|HCCL_REDUCE" <file>` — 确认类型匹配

**判断标准**：
- InitV2 缺少 Finalize 配对 → **风险**（资源泄漏）
- Commit 后未 Wait → **风险**（数据未就绪就使用）
- HcclDataType 与实际 buffer 数据类型不匹配 → **风险**（通信数据错误）
- HcclReduceOp 与算子语义不一致（如 ReduceScatter 应为 SUM 但传了 MAX）→ **风险**
- 生命周期完整且参数匹配 → **安全**

**代码仓验证**（mc2/common/op_kernel/mc2_templates/communication/communicator/hccl_communicator.h）：
```cpp
// 正确：InitV2 → SetCcTilingV2 → 操作 → Finalize
hccl_.InitV2(AscendC::GetHcclContext<0>(), &(tiling_->mc2InitTiling));
hccl_.SetCcTilingV2(offsetof(TilingDataType, mc2CcTiling));
// ... 通信操作 ...
hccl_.Finalize();
```

**HcclDataType 映射参考**：

| 实际数据类型 | 对应 HcclDataType |
|------------|-----------------|
| `float16` (half) | `HCCL_DATA_TYPE_FP16` |
| `bfloat16` | `HCCL_DATA_TYPE_BFP16` |
| `float32` | `HCCL_DATA_TYPE_FP32` |
| `int8_t` | `HCCL_DATA_TYPE_INT8` |
| `int32_t` | `HCCL_DATA_TYPE_INT32` |
| `int64_t` | `HCCL_DATA_TYPE_INT64` |
| `fp8e4m3` | `HCCL_DATA_TYPE_FP8E4M3` |
| `fp8e5m2` | `HCCL_DATA_TYPE_FP8E5M2` |

**HcclReduceOp 映射参考**：

| 算子语义 | 对应 HcclReduceOp |
|---------|-----------------|
| MatmulAllReduce 求和归约 | `HCCL_REDUCE_SUM` |
| ReduceScatter 求和分发 | `HCCL_REDUCE_SUM` |
| 最大值归约 | `HCCL_REDUCE_MAX` |

**CCU/AICPU 通信引擎选择**：

| 模板参数 | 通信引擎 | 适用场景 |
|---------|---------|---------|
| `HcclServerType::HCCL_SERVER_TYPE_CCU` | CCU（AI Core 通信单元） | 小数据量高性能，单次≤256MB |
| `HcclServerType::HCCL_SERVER_TYPE_AICPU` | AICPU | 大数据量，无 256MB 限制 |

代码仓中通过 `HcclTypeSelector` 模板选择通信引擎：
```cpp
template<int commMode = TILINGKEY_TPL_CCU>
struct HcclTypeSelector {
    using type = Hccl<HcclServerType::HCCL_SERVER_TYPE_CCU>;
};
template<>
struct HcclTypeSelector<TILINGKEY_TPL_AICPU> {
    using type = Hccl<HcclServerType::HCCL_SERVER_TYPE_AICPU>;
};
```

---

### MC2-19: AlltoAllV 跨 rank 参数一致性 `[Host/Kernel]` `[红线]`

**规则**：AlltoAllV 的 sendCounts / recvCounts / sdispls / rdispls 在所有 rank 间必须符合预期的一致性规则。

**搜索方法**：`grep -rn "AlltoAllV\|AlltoAllv\|sendCounts\|recvCounts\|sdispls\|rdispls\|alltoAllvSendCnt\|alltoAllvRecvCnt" <file>` — 追踪参数来源，确认不同 rank 间参数是否符合预期。

**判断标准**：
- sendCounts/recvCounts 在不同 rank 间不一致且无合理理由 → **风险**（通信结果错误）
- sendType 与 recvType 不匹配 → **需确认**是否为预期设计
- 参数来源依赖 rankId 条件分支 → **需确认**所有 rank 参数总和一致

**代码仓验证**（mc2/allto_allv_quant_grouped_mat_mul/op_kernel/mc2_templates/communication/hccl_a2av_op.h）：
```cpp
// AlltoAllV 使用模式：Commit 后必须 Wait
alltoAllvHandleId_[startExpertIdx] = hccl_.template AlltoAllV<true>(
    (__gm__ uint8_t *)sendGlobalBuffer_.GetPhyAddr(), alltoAllvSendCnt, alltoAllvSendOffset, hcclDataType_,
    (__gm__ uint8_t *)recvGlobalBuffer_.GetPhyAddr(), alltoAllvRecvCnt, alltoAllvRecvOffset, hcclDataType_);
hccl_.Wait(alltoAllvHandleId_[startExpertIdx]);  // 必须Wait确保数据就绪
```

---

## 六、安全规则

> **触发条件**：PR 差异中出现 `groupName` / `hcom` / `SetGroupName` / `GetGroupName`

### MC2-15: PTA 通信域字符串深拷贝 `[Host]` `[红线]`

**规则**：PTA 层传递通信域字符串必须深拷贝（std::string），禁止 const char* 浅拷贝；通信域接口命名不应区分 SOC 类型。

**搜索方法**：
1. `grep -rn "groupName\|hcom\|const char\*" <op_api_dir>` — 确认使用 std::string 深拷贝而非 const char*
2. `grep -rn "SetGroupName.*For910\|GetGroupName.*For910" <file>` — 接口命名不应区分 SOC 类型

**判断标准**：
- const char* 浅拷贝 → **风险**（异步执行时字符串被释放导致乱码）
- 接口命名含 SOC 代际标识（For910B）→ **建议修改**为通用命名（SetGroupName/GetGroupName）
- std::string 深拷贝 → **安全**

**代码仓验证**（mc2/common/utils/mc2_exception_dump.h:65）：
```cpp
groupName_ = std::string(groupName);  // 正确：std::string 深拷贝
```

**检视要点补充**（PR#5351 liuboxi）：多通信域场景下，建议使用 `std::unordered_set<std::string>` 保存 groupName，提升扩展性。

---

## 七、编译规范

> **触发条件**：PR 差异中出现 `kernel_operator.h` / `ASC_DEVKIT_MAJOR` / `basic_api`

### MC2-16: 禁止直接引用 kernel_operator.h `[Kernel]` `[红线]`

**规则**：禁止直接引用 kernel_operator.h，应改为按需引用拆分后的 API 头文件，并使用 ASC_DEVKIT_MAJOR 宏进行版本隔离。

**搜索方法**：`grep -rn "#include.*kernel_operator.h" <file>` — 确认是否使用 ASC_DEVKIT_MAJOR 宏包裹。

**判断标准**：
- 未被宏包裹的 kernel_operator.h 引用 → **风险**（编译耗时且无版本隔离）
- 使用 ASC_DEVKIT_MAJOR 宏包裹 → **安全**

**修复方案**：
```cpp
// 方案一：完整引用（包含 cube + vec）
#if ASC_DEVKIT_MAJOR >= 9
#include "basic_api/kernel_basic_intf.h"
#else
#include "kernel_operator.h"
#endif

// 方案二：按需引用 - 仅需同步功能
#if ASC_DEVKIT_MAJOR >= 9
#include "basic_api/kernel_operator_block_sync_intf.h"
#else
#include "kernel_operator.h"
#endif
```

**拆分头文件参考**（CANN 9.0.0）：`kernel_basic_intf.h`（完整）、`kernel_operator_block_sync_intf.h`（同步）、`kernel_operator_data_copy_intf.h`（数据搬运）、`kernel_operator_vec_unary_intf.h`（向量计算）、`kernel_operator_mm_intf.h`（矩阵乘法）

---

## 八、API 使用规范

> **触发条件**：PR 差异中出现 `Mc2CcTilingConfig` / `MC2HcomTopology` / `GetHcclContext` / 数据类型文档

### MC2-17: HCCL API 参数查阅验证 `[Host/Kernel]` `[红线]`

**规则**：改动涉及 HCCL 通信 API 或数据类型支持列表时，必须使用 `/ascendc-docs-search` skill 查阅官方文档确认参数约束；文档中的数据类型列表必须与代码校验逻辑一致。

**搜索方法**：
1. `grep -rn "Mc2CcTilingConfig\|GetHcclContext\|Hccl<" <file>` — 使用 ascendc-docs-search 查阅 API 文档
2. 比对 README.md 和 aclnn 文档中的数据类型列表与代码中的 dtype 校验逻辑

**判断标准**：
- API 参数变更但注释/文档未同步更新 → **风险**（信息不一致）
- 文档数据类型列表与代码 dtype 校验不一致 → **风险**（下游用户误用）
- 文档与代码一致且查阅了官方文档 → **安全**

**真实检视案例**（PR#4459 Allan_Yu）：README 参数表只写了 FLOAT16/BFLOAT16，但代码已支持 FLOAT8_* 系列 — 文档与代码不一致，下游用户可能误用。

---

## 搜索关键词总表

| 规则分类 | 搜索关键词 |
|---------|-----------|
| 通信同步 | `SyncAll`, `SetFlag`, `WaitFlag`, `PipeBarrier`, `HcomAllGather`, `HcomAllReduce`, `HcomReduceScatter`, `HcomAllToAllv` |
| MoE 专家 | `expert`, `expertNum`, `expertIndices`, `dispatch`, `combine`, `sharedExpert`, `GetAttrPointer` |
| 量化精度 | `quant`, `QuantMode`, `scale`, `MX`, `pertensor`, `perblock`, `Cast`, `FP8`, `BF16`, `%ld`, `%lu` |
| 硬件约束 | `CCU`, `AICPU`, `256.*1024.*1024`, `stride`, `contiguous`, `struct.*TilingData` |
| HCCL 通信 API | `InitV2`, `Finalize`, `Hccl<`, `GetHcclContext`, `SetCcTiling`, `HcclDataType`, `HcclReduceOp`, `AlltoAllV`, `sendCounts` |
| 安全 | `groupName`, `hcom`, `std::string`, `const char*`, `SetGroupName`, `GetGroupName` |
| 编译 | `kernel_operator.h`, `ASC_DEVKIT_MAJOR`, `basic_api` |
| API 使用 | `Mc2CcTilingConfig`, `MC2HcomTopology`, `GetHcclContext` |

---

## 规则版本

- **v1.0**：基于 ops-transformer 400+条真实检视意见归纳的 MC2 领域检视规则。19 条规则覆盖通信同步、MoE 专家路由、量化精度、硬件约束、HCCL 通信 API、安全、编译、API 使用 8 个分类。每条规则标准化为规则+搜索方法+判断标准+示例，支持 PR 差异关键词→规则速查的选择性阅读机制（2026-05-22）