# MC2 领域特定检视规则

## MC2 名称定义

> **MC2 = Max Computation Communication**
>
> **含义**：通信+计算融合算子框架，将 HCCL 集合通信（AllGather/AllToAll/ReduceScatter等）与矩阵乘法计算（MatMul/GroupedMatMul）融合为单一算子，减少 kernel launch 开销，实现通信与计算的流水线并行。
>
> **典型算子家族**：
> - `AlltoAllvGroupedMatMul` / `AlltoAllvQuantGroupedMatMul` - EP 专家分发 + 分组矩阵乘法（MoE推理）
> - `AllGatherMatmul` / `AllGatherMatmulV2` - TP 权重聚合 + 矩阵乘法
> - `MatmulReduceScatter` / `MatmulReduceScatterV2` - 矩阵乘法 + TP 输出分发
> - `MatmulAllReduce` - 矩阵乘法 + AllReduce
>
> **核心特点**：HCCL通信集成、TP/EP分布式推理支持、量化（MX/TT/pertensor）、CCU/AICPU双通信模式

---

> **适用场景**：MC2 领域算子代码检视（ops-transformer/mc2 目录）
>
> **说明**：本规则是通用规范的补充，仅包含 MC2 领域特有的检视规则
>
> **规则数量**：17 条

---

## 规则分类

| 分类 | 规则数 | 适用范围 |
|------|-------|---------|
| **通信同步** | 4条 | Kernel侧 |
| **MoE专家路由** | 4条 | Host/Kernel侧 |
| **量化精度** | 4条 | Host/Kernel侧 |
| **硬件约束** | 2条 | Host/Kernel侧 |
| **安全规则** | 1条 | Host侧 |
| **编译规范** | 1条 | Kernel侧 |
| **API使用规范** | 1条 | Host/Kernel侧 |

---

## 一、通信同步规则

> **适用范围**：Kernel侧（Device侧）
>
> **背景**：MC2算子融合了计算与通信，多轮流水线中必须确保正确的同步机制

### MC2-01: 核间同步必要性 `[Kernel]` `[红线]`

**规则描述**：涉及多轮计算和集合通信之间，必须增加核间同步，防止数据踩踏。

**判定标准**：
- 存在循环结构调用通信API时，检查是否缺少同步
- 每轮计算完成后，必须在通信前插入同步点
- 同步API应与流水线阶段匹配（S_MTE3/MTE3_S等）

**违规示例**：
```cpp
for (int i = 0; i < roundNum; i++) {
    ComputeRound();
    HcomAllGather();  // 缺少同步！
}
```

**正确示例**：
```cpp
for (int i = 0; i < roundNum; i++) {
    ComputeRound();
    SyncFunc<HardEvent::S_MTE3>();
    HcomAllGather();
}
```

---

### MC2-02: 流同步正确性 `[Kernel]` `[红线]`

**规则描述**：通信算子与计算算子之间，SetFlag/WaitFlag必须顺序正确、EVENT_ID匹配。

**判定标准**：
- SetFlag必须在WaitFlag之前调用
- 同一对SetFlag/WaitFlag使用相同的EVENT_ID
- 同步事件类型应与数据流方向匹配（MTE1_M、MTE3_S等）

**违规示例**：
```cpp
WaitFlag<HardEvent::MTE1_M>(EVENT_ID);  // 先Wait后Set
SetFlag<HardEvent::MTE1_M>(EVENT_ID);
```

**正确示例**：
```cpp
SetFlag<HardEvent::MTE1_M>(EVENT_ID);
WaitFlag<HardEvent::MTE1_M>(EVENT_ID);
```

---

### MC2-03: SyncAll同步生效 `[Kernel]` `[红线]`

**规则描述**：通算并行场景下，SyncAll必须确保V核同步生效，否则会导致UB数据踩踏。

**判定标准**：
- 通算并行场景必须使用SyncAll同步
- 检查SyncAll是否在正确的流水线位置
- 确认V核同步机制是否正确配置

**问题场景**：
MatmulAllReduce FP8场景，V核同步失效导致matmul和后续计算在UB互相踩踏，引起精度问题或卡死。

---

### MC2-04: 全局操作一致性 `[Host/Kernel]` `[红线]`

**规则描述**：AllGather/AllReduce/AllToAll等全局通信操作，所有rank的参数必须一致。

**判定标准**：
- 通信数据大小在所有rank上必须相同
- 通信拓扑配置必须与硬件拓扑一致
- rank相关的条件分支不应导致参数差异

**违规示例**：
```cpp
if (rankId == 0) {
    HcomAllGather(dataSize);      // rank0
} else {
    HcomAllGather(dataSize / 2);  // 其他rank不一致
}
```

---

## 二、MoE 专家路由规则

> **适用范围**：MoE系列算子（moe_distribute_dispatch/combine、grouped_matmul等）
>
> **背景**：MoE架构涉及专家路由、分发组合等特有逻辑，需要严格的边界检查和一致性保证

### MC2-05: 专家索引边界检查 `[Kernel]` `[红线]`

**规则描述**：专家索引数组访问前必须进行边界检查，防止越界访问。

**判定标准**：
- expertNum必须校验是否超过MAX_EXPERT_NUM
- expertIds数组访问必须有范围检查
- 专家索引值必须在合法范围内

**违规示例**：
```cpp
int expertIdx = expertIndices[tokenIdx];  // 直接访问，无边界检查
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

**规则描述**：Dispatch和Combine操作的专家对应关系必须一致，参数配置必须匹配。

**判定标准**：
- expertPerRank在Dispatch和Combine中必须一致
- sharedExpert相关参数在两侧必须一致
- 文档中专家参数命名必须统一（BS/Bs应统一为BS）

**常见问题**：
文档中Dispatch用"Bs为batch size"，Combine用"BS为batch size"，大小写不一致容易误导。

---

### MC2-07: 专家参数合法性校验 `[Host]` `[红线]`

**规则描述**：expertNum、capacityFactor等MoE参数必须进行合法性校验。

**判定标准**：
- expertNum校验范围（> 0 且不超过上限）
- capacityFactor校验合理范围
- 错误日志中拼写和格式化字符串必须正确

**违规示例**：
```cpp
OP_LOGE("The expert Num is lager than MAX, value %lu", expertNum);
// 错误：lager→larger，int64_t应用%ld而非%lu
```

---

### MC2-08: MoE属性获取规范 `[Host]` `[红线]`

**规则描述**：MoE相关属性必须从context获取，禁止通过CompileInfo传递。

**判定标准**：
- expertNum、capacityFactor等属性应通过context->GetAttrPointer获取
- 不应在CompileInfo中存储算子属性值
- 属性获取类型必须与IR原型定义一致

---

## 三、量化精度规则

> **适用范围**：量化相关算子
>
> **背景**：MC2支持多种量化模式（MX、GROUP等），量化参数的类型一致性直接影响精度

### MC2-09: 量化参数类型一致性 `[Host/Kernel]` `[红线]`

**规则描述**：quantMode、scale等量化参数的类型声明必须与使用一致，格式化字符串必须匹配。

**判定标准**：
- quantMode声明为int64_t时，打印应使用%ld而非%d或%lu
- 类型不匹配可能导致截断或未定义行为
- 检查所有量化参数的类型一致性

**违规示例**：
```cpp
int64_t quantMode = ...;
OP_LOGE("quantMode is %lu", quantMode);  // int64_t应用%ld
OP_LOGE("quantMode is %d", quantMode);   // 会截断
```

---

### MC2-10: 量化模式校验完整性 `[Host]` `[红线]`

**规则描述**：量化模式校验必须覆盖所有支持的模式，错误信息必须完整。

**判定标准**：
- 校验NO_QUANT、MX_QUANT、GROUP_QUANT等所有模式
- 错误信息应包含参数名称和实际值
- 格式化字符串占位符数量必须与参数数量匹配

**违规示例**：
```cpp
OP_LOGE("Quant template does not support NO_QUANT mode.");  // 缺少参数名和实际值
OP_LOGE("value=%d", QUANT_MX, actualMode);  // 只有一个%d，传了两个参数
```

---

### MC2-11: 量化精度保护 `[Kernel]` `[红线]`

**规则描述**：量化/反量化操作必须考虑中间精度保护，避免精度损失。

**判定标准**：
- 量化计算应使用合适的中间精度类型（如float）
- FP8/BF16等低精度类型需要精度保护措施
- 输出类型支持列表必须与文档说明一致

---

### MC2-12: EP/TP配置类型匹配 `[Host]` `[红线]`

**规则描述**：epWorldSize、tpWorldSize等配置参数的类型必须匹配，避免溢出。

**判定标准**：
- 循环变量类型应与EP/TP变量类型一致（避免int与uint64_t比较）
- EP/TP相关的乘法运算应使用足够大的类型（uint64_t）
- rankOffset等偏移量计算应避免溢出

**违规示例**：
```cpp
for (int i = 0; i < epSize * tpSize; i++) {  // int与uint64_t比较可能溢出
uint32_t offset = baseSize * rankId;          // 可能溢出uint32_t
```

---

## 四、硬件约束规则

> **适用范围**：Host/Kernel侧
>
> **背景**：MC2算子涉及CCU等特定硬件，需遵守硬件限制

### MC2-13: CCU通信数据量限制 `[Host]` `[红线]`

**规则描述**：CCU模式的AllToAll/AllToAllv单次传输数据量不得超过256MB。

**判定标准**：
- 计算单次通信的数据量大小
- 检查是否超过256MB限制（256 * 1024 * 1024字节）
- Tiling中应有规避方案或拆分策略

**违规示例**：
单块数据量过大（如超过256MB）会导致卡死。

---

### MC2-14: Tiling校验优先原则 `[Host]` `[设计原则]`

**规则描述**：校验逻辑应优先放在Tiling公共流程中，接口层尽量薄。

**判定标准**：
- Shape推导合法性应在Tiling中拦截
- world_size等参数校验不应在校验具体范围，!= 0即可
- 特殊硬约束（如k轴对齐）可放接口层，但Tiling必须兜底

---

## 五、安全规则

> **适用范围**：Host侧（PTA层）
>
> **背景**：PTA框架异步执行场景下的特殊安全要求

### MC2-15: PTA通信域字符串深拷贝 `[Host]` `[红线]`

**规则描述**：PTA层传递通信域字符串必须深拷贝，防止异步执行时字符串被释放导致乱码。

**判定标准**：
- 通信域字符串必须用std::string深拷贝
- 禁止用const char*或string_view传递（浅拷贝）
- TASK_QUEUE_ENABLE=2场景下必须遵守

**违规示例**：
```cpp
const char* hcomPtr = hcom;  // 浅拷贝，异步执行时可能已释放
```

**正确示例**：
```cpp
std::string hcomStr(hcom);  // 深拷贝，与外部无关
```

---

## 六、编译规范

> **适用范围**：Kernel侧
>
> **生效时间**：2025年2月27日
>
> **背景**：AscendC API头文件拆分，提高编译效率

### MC2-16: 禁止直接引用 kernel_operator.h `[Kernel]` `[红线]`

**规则描述**：自2025年2月27日起，禁止在代码中直接引用 kernel_operator.h，应改为按需引用拆分后的API头文件，并使用宏进行版本隔离以保证兼容性。

**判定标准**：
- 新提交代码禁止出现未被宏包裹的 kernel_operator.h 引用
- 必须使用宏 ASC_DEVKIT_MAJOR 进行版本判断
- 新版本（>= 9）使用拆分头文件，旧版本使用 kernel_operator.h

**违规示例**：
```cpp
#include "kernel_operator.h"  // 直接引用，未做版本隔离
```

**正确示例**：
```cpp
// 方案一：完整引用（包含cube+vec）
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

// 方案三：按需引用 - 仅需数据拷贝
#if ASC_DEVKIT_MAJOR >= 9
#include "basic_api/kernel_operator_data_copy_intf.h"
#else
#include "kernel_operator.h"
#endif
```

**拆分头文件参考**（CANN 9.0.0）：
- **完整引用**：`basic_api/kernel_basic_intf.h`（包含 cube + vec 全部功能）
- **按需引用**：
  - `basic_api/kernel_operator_block_sync_intf.h` - SetFlag/WaitFlag/SyncAll 同步接口
  - `basic_api/kernel_operator_data_copy_intf.h` - DataCopy 数据拷贝接口
  - `basic_api/kernel_operator_vec_unary_intf.h` - 向量单目运算（Abs/Cast等）
  - `basic_api/kernel_operator_mm_intf.h` - MatMul 矩阵乘法接口
  - `basic_api/kernel_cube_intf.h` - Cube 单独引用（通常已被basic_intf包含）
  - `basic_api/kernel_vec_intf.h` - Vector 单独引用（通常已被basic_intf包含）
- 具体API对应头文件请参考：算子适配AscendC新增分头文件方法指导（wiki）

**重要说明**：
- `kernel_basic_intf.h` 已 `#include` 了 `kernel_cube_intf.h` 和 `kernel_vec_intf.h`
- 按最小依赖原则，仅需特定功能时应直接引用对应的细分头文件
- 文件路径前缀 `basic_api/` 是必需的

**影响**：
直接引用 kernel_operator.h 会导致编译耗时增加，门禁检查发现后将提单跟踪，责任人需自行回退清理。

---

## 七、API使用规范

> **适用范围**：Host/Kernel侧
>
> **背景**：MC2算子大量使用HCCL通信API，参数约束复杂，必须查阅官方文档确认

### MC2-17: HCCL API参数约束验证 `[Host/Kernel]` `[红线]`

**规则描述**：改动涉及HCCL通信API时，必须使用 `/ascendc-docs-search` skill 查阅官方文档，确认参数传递符合约束。

**判定标准**：
- 识别改动中涉及的HCCL相关API调用
- 使用 `ascendc-docs-search` skill 查询对应API文档
- 验证参数类型、取值范围、内存对齐要求
- 验证数据类型支持列表
- 验证同步机制和调用时机

**MC2常见HCCL相关API**：
- **Kernel侧**：`GetHcclContext`、`Hccl`模板类、`InitV2`/`Finalize`/`Query`、`HcclReduceOp`、`HcclDataType`
- **Host侧**：`Mc2CcTilingConfig::SetReduceType`、`Mc2CcTilingConfigBuilder::withReduceType`、`MC2HcomTopology`拓扑查询方法

---

## 检视方法

### 搜索关键词

| 规则类别 | 关键词 |
|---------|-------|
| 通信同步 | `SyncAll`, `SetFlag`, `WaitFlag`, `HcomAllGather`, `HcomAllReduce` |
| MoE专家 | `expert`, `expertNum`, `dispatch`, `combine`, `sharedExpert` |
| 量化精度 | `quant`, `QuantMode`, `scale`, `MX`, `epWorldSize`, `tpWorldSize` |
| 硬件约束 | `CCU`, `256`, `CheckHCCLSize`, `ALL_GATHER_HCCL_MEM_LIMIT` |
| 安全 | `hcom`, `TASK_QUEUE_ENABLE`, `string`, `const char*` |
| 编译规范 | `kernel_operator.h`, `ASC_DEVKIT_MAJOR` |
| API使用 | `GetHcclContext`, `Hccl`, `InitV2`, `Finalize`, `Query`, `HcclReduceOp`, `Mc2CcTilingConfig` |

---

## 规则版本

- **v3.2**：补充API使用规范（HCCL参数约束验证），共17条规则（2026-04-17）
- **v3.1**：补充编译规范（kernel_operator.h拆分），共16条规则（2026-04-17）
- **v3.0**：精简为15条MC2特定规则（2026-04-17）
- 去掉通用规范重复、过渡期规则、流程规则
- 保留通信同步、MoE、量化、硬件约束、PTA安全等MC2特有规则