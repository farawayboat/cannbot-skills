# 流水同步规则知识库

> 本文件是 `ascendc-sync-audit` skill 的核心参考文件。排查 Agent 在分析前必须读取此文件。

---

## 一、基础概念：AIC 与 AIV 的流水差异

### 1.1 AIC（Cube 核）可用流水

| 流水 | 执行单元 | 说明 |
|------|---------|------|
| `PIPE_S` | Scalar Unit | 标量计算，含 GetValue |
| `PIPE_M` | Cube Unit | 矩阵计算（Mmad/MatMul） |
| `PIPE_MTE1` | MTE1 | L1→L0A/L0B 搬运 |
| `PIPE_MTE2` | MTE2 | GM→L1 搬入 |
| `PIPE_MTE3` | MTE3 | UB→GM 搬出 |
| `PIPE_FIX` | 固定功能搬运 | L0C→GM/L1 搬运 |

**AIC 同步规则**：Cube 侧所有流水同步由 Ascend C 框架自动完成，算子开发者**不需要**手动插入同步。排查时 AIC 分支的流水同步不产生缺失告警。

### 1.2 AIV（Vector 核）可用流水

| 流水 | 执行单元 | 说明 |
|------|---------|------|
| `PIPE_S` | Scalar Unit | 标量计算，含 GetValue |
| `PIPE_V` | Vector Unit | 向量计算，含部分架构下 L0C→UB 搬运 |
| `PIPE_MTE2` | MTE2 | GM→UB 搬入 |
| `PIPE_MTE3` | MTE3 | UB→GM 搬出 |

**AIV 同步规则**：
- PIPE_V 内部同步由编译器自动完成
- PIPE_MTE2 / PIPE_MTE3 搬运地址重叠时需开发者插入同步
- PIPE_V、PIPE_MTE2、PIPE_MTE3、PIPE_S 之间的多流水同步：部分由编译器/框架完成，部分需开发者处理
- 使用涉及标量计算的原子操作（如 `AtomicAdd`）时，Scalar 与 MTE2/MTE3 在 GM 上的数据依赖需开发者插入同步

### 1.3 Kernel 类型列表

| 类型 | 说明 | 启动的核 |
|------|------|---------|
| `KERNEL_TYPE_AIV_ONLY` | 纯 Vector | 仅 AIV |
| `KERNEL_TYPE_AIC_ONLY` | 纯 Cube | 仅 AIC |
| `KERNEL_TYPE_MIX_AIV_1_0` | MIX Vector（带硬同步） | 仅 AIV |
| `KERNEL_TYPE_MIX_AIC_1_0` | MIX Cube（带硬同步） | 仅 AIC |
| `KERNEL_TYPE_MIX_AIC_1_1` | AIC:AIV = 1:1 | AIC + AIV 等量 |
| `KERNEL_TYPE_MIX_AIC_1_2` | AIC:AIV = 1:2 | AIC + 2倍 AIV |
| `KERNEL_TYPE_AICORE` | 纯 AI Core | AI Core |
| `KERNEL_TYPE_MIX_VECTOR_CORE` | AI Core + Vector Core | 混合 |

---

## 二、API → 流水归属映射

### 2.1 数据搬运

| API | 方向 | 归属流水 |
|-----|------|---------|
| `DataCopy(dst_local, src_gm, ...)` | GM→UB | `PIPE_MTE2` |
| `DataCopyPad(dst_local, src_gm, ...)` | GM→UB | `PIPE_MTE2` |
| `DataCopyPadExtParams(dst_local, src_gm, ...)` | GM→UB | `PIPE_MTE2` |
| `DataCopy(dst_gm, src_local, ...)` | UB→GM | `PIPE_MTE3` |
| `DataCopyPad(dst_gm, src_local, ...)` | UB→GM | `PIPE_MTE3` |
| `DataCopyPadExtParams(dst_gm, src_local, ...)` | UB→GM | `PIPE_MTE3` |
| `DataCopy(dst_local, src_gm, ...)` via L1 | GM→L1 | `PIPE_MTE2` |
| `LoadData(...)` | L1→L0A/L0B | `PIPE_MTE1` |
| `Fixpipe(...)` | L0C→GM/L1 | `PIPE_FIX` |

### 2.2 Vector 计算（PIPE_V）

> 完整列表来源：CANN 9.0.0-beta.2 官方文档"表3 Memory矢量计算API列表"

| API | 说明 | 归属流水 |
|-----|------|---------|
| `Add()`, `Sub()`, `Mul()`, `Div()` | 按元素双目运算 | `PIPE_V` |
| `Adds()`, `Subs()`, `Muls()`, `Divs()` | 元素与标量运算 | `PIPE_V` |
| `Maxs()`, `Mins()` | 元素与标量取极值 | `PIPE_V` |
| `Max()`, `Min()` | 按元素取极值 | `PIPE_V` |
| `Exp()`, `Ln()`, `Sqrt()`, `Rsqrt()` | 指数/对数/开方 | `PIPE_V` |
| `Abs()`, `Reciprocal()` | 绝对值/倒数 | `PIPE_V` |
| `Relu()`, `LeakyRelu()` | 线性整流 | `PIPE_V` |
| `Not()`, `And()`, `Or()` | 按位取反/与/或 | `PIPE_V` |
| `Ands()`, `Ors()` | 元素与标量按位与/或 | `PIPE_V` |
| `ShiftLeft()`, `ShiftRight()` | 位移 | `PIPE_V` |
| `Axpy()` | a*x+y | `PIPE_V` |
| `MulAddDst()` | src0*src1+dst | `PIPE_V` |
| `FusedMulAdd()`, `MulAddRelu()` | 融合乘加 | `PIPE_V` |
| `AddRelu()`, `SubRelu()` | 加/减后 ReLU | `PIPE_V` |
| `AddReluCast()`, `SubReluCast()`, `MulCast()` | 计算+精度转换 | `PIPE_V` |
| `AddDeqRelu()`, `CastDequant()` | 量化相关融合 | `PIPE_V` |
| `Compare()`, `Compares()` | 逐元素比较 | `PIPE_V` |
| `Select()` | 按掩码选取 | `PIPE_V` |
| `GatherMask()` | 按二进制掩码收集 | `PIPE_V` |
| `Cast()` | 数据类型转换 | `PIPE_V` |
| `ReduceMax()`, `ReduceMin()`, `ReduceSum()` | 全局归约 | `PIPE_V` |
| `WholeReduceMax()`, `WholeReduceMin()`, `WholeReduceSum()` | 每 repeat 归约 | `PIPE_V` |
| `BlockReduceMax()`, `BlockReduceMin()`, `BlockReduceSum()` | 每 repeat 块归约 | `PIPE_V` |
| `PairReduceSum()`, `RepeatReduceSum()` | 特殊归约 | `PIPE_V` |
| `Transpose()`, `TransDataTo5HD()` | 矩阵转置/格式转换 | `PIPE_V` |
| `Duplicate()` | 标量广播填充 | `PIPE_V` |
| `Brcb()` | 取8个数填充到8个 datablock | `PIPE_V` |
| `CreateVecIndex()` | 创建向量索引 | `PIPE_V` |
| `Gather()` | 按偏移收集元素 | `PIPE_V` |

### 2.3 Vector 配置（影响后续 Vector/MTE3 指令行为）

| API | 归属流水 | 说明 |
|-----|---------|------|
| `SetDeqScale()` | `PIPE_V` | 设置反量化 scale 寄存器 |
| `SetMaskCount()` | `PIPE_V` | 设置 mask 为 Counter 模式 |
| `SetMaskNorm()` | `PIPE_V` | 恢复 mask 为 Normal 模式 |
| `SetVectorMask()` | `PIPE_V` | 设置向量掩码 |
| `ResetMask()` | `PIPE_V` | 恢复 mask 为默认值 |
| `SetAtomicAdd()` | 配置 | 设置原子加模式，影响后续 PIPE_MTE3 搬出行为 |
| `SetAtomicNone()` | 配置 | 取消原子操作模式 |

### 2.4 Cube 计算

| API | 归属流水 |
|-----|---------|
| `Mmad()` | `PIPE_M` |
| `MatMul`（高阶 API） | `PIPE_M` |

### 2.5 Scalar 操作

| API | 归属流水 |
|-----|---------|
| `LocalTensor::SetValue()` | `PIPE_S` |
| `LocalTensor::GetValue()` | `PIPE_S` |
| `GlobalTensor::SetValue()` | `PIPE_S` |
| `GlobalTensor::GetValue()` | `PIPE_S` |
| Tensor 标量寻址 `tensor(idx)` | `PIPE_S` |

### 2.6 流水管理（自动同步）

| API | 说明 |
|-----|------|
| `TPipe` | 流水管理框架 |
| `TQue` | 队列管理 |
| `EnQue()` | 当前 Stage 完成后入队，通知下游 |
| `DeQue()` | 等待上游完成后取出 |
| `AllocTensor()` | Local Memory 分配 |
| `FreeTensor()` | Local Memory 释放 |

---

## 三、同步机制详解

> 本章介绍所有可用的同步手段，按精度从高到低排列。后续章节会说明何时需要使用它们。

### 3.1 TPipe EnQue/DeQue（自动同步，精度最高）

```cpp
// Stage 间自动同步
pipe.EnQue<VECIN>(tensor);    // CopyIn 完成，通知 Compute
pipe.DeQue<VECIN>();          // Compute 等待 CopyIn 完成
// ... 计算 ...
pipe.EnQue<VECOUT>(tensor);   // Compute 完成，通知 CopyOut
pipe.DeQue<VECOUT>();         // CopyOut 等待 Compute 完成
```

排查规则：已被 EnQue/DeQue 覆盖的 Stage 间依赖不产生缺失告警。

### 3.2 TQueSync（推荐手动同步，跨硬件兼容）

```cpp
TQueSync<PIPE_MTE2, PIPE_V> syncObj;
syncObj.SetFlag(eventId);   // MTE2 操作完成后设置
syncObj.WaitFlag(eventId);  // Vector 等待 MTE2 完成
```

- 支持的流水：PIPE_S, PIPE_V, PIPE_M, PIPE_MTE1, PIPE_MTE2, PIPE_MTE3, PIPE_FIX
- eventId 类型：`TEventID = int8_t`，范围 0-7
- 必须成对出现

### 3.3 SetFlag/WaitFlag（ISASI，细粒度）

```cpp
SetFlag<HardEvent::MTE2_V>(eventId);   // MTE2 完成后设置标志
WaitFlag<HardEvent::MTE2_V>(eventId);  // Vector 等待标志
```

**工作原理**：
- SetFlag：前序指令的所有读写完成后，将对应标志位置 1
- WaitFlag：标志位为 0 则阻塞，为 1 则清零并放行

**约束**：
- SetFlag/WaitFlag 必须成对出现
- 基于 TPipe/TQue 场景中，eventId 需通过 `AllocEventID` 或 `FetchEventID` 获取，禁止自行指定
- 静态 Tensor 场景中，eventID 不能使用 6 和 7
- 不保证跨硬件版本兼容

### 3.4 HardEvent 完整列表（31 种）

命名规则：`源流水_目标流水`（目标流水等待源流水完成）。

```
MTE2_MTE1    MTE1_MTE2    MTE1_M       M_MTE1
MTE2_V       V_MTE2       MTE3_V       V_MTE3
M_V          V_M          V_V
MTE3_MTE1    MTE1_MTE3    MTE1_V
MTE2_M       M_MTE2       V_MTE1
M_FIX        FIX_M
MTE3_MTE2    MTE2_MTE3
S_V          V_S
S_MTE2       MTE2_S
S_MTE3       MTE3_S
MTE2_FIX     FIX_MTE2
FIX_S        M_S          FIX_MTE3
```

### 3.5 PipeBarrier（单流水屏障）

```cpp
PipeBarrier<PIPE_V>();     // 阻塞 Vector 流水，等待前序 Vector 指令完成
PipeBarrier<PIPE_MTE2>();  // 阻塞 MTE2 流水
PipeBarrier<PIPE_ALL>();   // 阻塞所有流水（性能杀手）
```

- 支持的 pipe：PIPE_V, PIPE_M, PIPE_MTE1, PIPE_MTE2, PIPE_MTE3, PIPE_FIX, PIPE_ALL
- **禁止** `PipeBarrier<PIPE_S>()`，会引发硬件错误
- PIPE_ALL 是全流水线停顿，仅建议调试用

**PipeBarrier 的覆盖语义（关键）**：

**指定流水 `PipeBarrier<PIPE_X>()`**：等待该行之前所有 PIPE_X 流水的操作执行完毕，然后才继续执行后续代码。仅约束 PIPE_X 流水，其他流水的操作不受影响，可能仍在异步执行中。因此，如果该行之前的操作 A 不属于 PIPE_X，则 barrier 不保证 A 在后续操作 B 之前完成。

**全流水 `PipeBarrier<PIPE_ALL>()`**：等待该行之前所有流水（PIPE_V、PIPE_MTE2、PIPE_MTE3、PIPE_M 等）的操作全部执行完毕，然后才继续执行后续代码。等价于对每个流水分别做一次排空，是全局同步点。

### 3.6 DataSyncBarrier

```cpp
DataSyncBarrier<ALL>();   // 所有内存访问完成
DataSyncBarrier<DDR>();   // GM 访问完成
DataSyncBarrier<UB>();    // UB 访问完成
```

- 仅 Atlas A2 和 Ascend 950 支持

### 3.7 SyncAll（全核屏障）

SyncAll 是全核全局同步：所有核都执行到 SyncAll 后才继续。详见第五章"多核同步规则"。

---

## 四、跨流水同步规则

> 本章说明何时需要同步、何时不需要。判断依据是三个条件：数据依赖 + 跨流水 + 无已有同步覆盖。

### 4.1 何时需要同步

当两条指令满足以下**全部条件**时需要同步：

1. 存在数据依赖（WAR/RAW/WAW）— 操作同一 tensor 或同一内存区域
2. 归属不同流水（跨 Pipe）
3. 之间没有有效的同步机制覆盖

### 4.2 何时不需要同步

| 场景 | 原因 |
|------|------|
| 同一 PIPE_V 内的连续 Vector 操作，操作不同地址且无数据依赖 | 同流水内硬件保序，不同地址无依赖。**注意**：若两条 V 指令操作同一 tensor 的重叠区域（存在 RAW/WAR/WAW 依赖），则必须在中间插入 `PipeBarrier<PIPE_V>()`，PIPE_V 内部不保证自动保序 |
| AIC（Cube 核）内所有流水交互 | 框架自动同步 |
| 已被 EnQue/DeQue 覆盖的 Stage 间依赖 | TPipe 自动同步 |
| Double Buffer 中不同 buffer 的并行操作 | 操作不同内存区域，无真实依赖 |
| 同一流水内的顺序执行（如连续 DataCopy 到不同地址） | 同流水内硬件保序 |
| 同一 tensor 不同偏移区域的操作，且偏移可静态证明不重叠 | 不同内存区域，无真实依赖。例如 Cast 写 tensor[0:N]，SetValue 写 tensor[N:M]，偏移明确不重叠则无依赖 |

### 4.3 典型需要同步的流水对

| 源流水 | 目标流水 | 场景 |
|--------|---------|------|
| `PIPE_MTE2` | `PIPE_V` | 搬入完成后才能计算 |
| `PIPE_V` | `PIPE_MTE3` | 计算完成后才能搬出 |
| `PIPE_MTE3` | `PIPE_MTE2` | 搬出完成后才能搬入同一 buffer（Double Buffer 常用） |
| `PIPE_V` | `PIPE_S` | Vector 计算完成后 Scalar 读结果 |
| `PIPE_S` | `PIPE_V` | Scalar 设置参数后 Vector 使用 |
| `PIPE_MTE1` | `PIPE_M` | L0 数据就绪后 Cube 计算 |
| `PIPE_M` | `PIPE_FIX` | Cube 计算完成后搬出 L0C |
| 任意流水对 | 同一 tensor | **循环回边**：循环体末尾操作与开头操作之间的跨迭代依赖。例如 iteration N 末尾 Scalar 读 tensor → iteration N+1 开头 MTE2 写同一 tensor，构成 WAR，需在循环体末尾插入 S_MTE2 同步 |

### 4.4 跨函数同步

函数内发起的异步操作（如 MTE3 DataCopy）在函数返回后可能仍未完成。调用者在调用后续可能触发同流水或同内存区域操作的函数前，必须确保有同步覆盖。

**排查规则**：
- 追踪每个函数出口处各流水的"最后一条未被同步覆盖的操作"
- 若函数末尾的 MTE3/MTE2 等异步操作后没有对应的 barrier/sync，而调用者或后续函数中有不同流水操作同一内存区域，则判定为缺失同步
- FreeTensor 仅释放 UB 缓冲区管理权，**不等待异步操作完成**

**典型场景**：

| 模式 | 示例 |
|------|------|
| 函数尾部 MTE3 写 GM → 调用者 Scalar 读同一 GM | `CleanStatus()` 末尾 DataCopy(GM, UB) 后返回，调用者进入 SyncAll 或下次调用的 GetValue(PIPE_S)，需 MTE3_S 同步 |
| 函数 A 的 MTE3 写 GM 数据区 → 函数 B 写 GM 状态区 | 多核通信中先写数据再写状态信号，数据搬运和状态信号之间需 PipeBarrier<PIPE_ALL>() 确保数据可见后再发信号 |

### 4.5 多核通信语义顺序同步

在多核 Window/状态通信模式中，数据写入（MTE3 DataCopy 到 GM 数据区）和状态信号写入（Scalar/MTE3 写 GM 状态区）之间必须有 `PipeBarrier<PIPE_ALL>()`，即使两者操作不同 GM 地址。这是通信协议语义要求：对端核看到状态信号时，数据必须已经可见。

**排查规则**：
- 当检测到"写入 GM 数据区"后紧接"写入 GM 状态/标志位"的模式时，两者之间必须有全流水屏障
- 注意提前 return 路径：如果 barrier 在条件分支内部，提前 return 的路径可能跳过这个 barrier

---

## 五、多核同步规则

### 5.1 CrossCoreSetFlag / CrossCoreWaitFlag

```cpp
CrossCoreSetFlag<modeId, pipe>(flagId);   // 设置跨核同步标志
CrossCoreWaitFlag<modeId, pipe>(flagId);  // 等待跨核同步标志
```

### 5.2 同步模式

| modeId | 含义 | 同步范围 |
|--------|------|---------|
| 0 | 核间全局同步 | AIC 场景同步所有 AIC 核；AIV 场景同步所有 AIV 核 |
| 1 | AIV 核间同步 | 同一 AI Core 内两个 AIV 核互相同步 |
| 2 | AIC-AIV 同步 | AIC 与两个 AIV 之间协作同步 |
| 4 | AIC-AIV 单独触发 | AIV0/AIV1 可单独触发 AIC 等待（仅 Ascend 950） |

### 5.3 CrossCore 排查规则

| 检查项 | 说明 |
|--------|------|
| **配对检查** | 每个 SetFlag 必须有对应的 WaitFlag，且 modeId 和 flagId 匹配 |
| **flagId 范围** | Atlas A2/A3：0-10；确保不越界 |
| **flagId 冲突** | 不同核/不同同步目的使用的 flagId 不能冲突 |
| **计数器上限** | 同一 flagId 的 SetFlag 最多 15 次（计数器饱和后行为未定义） |
| **所有路径必达** | 所有能到达 WaitFlag 的代码路径都必须触发对应 SetFlag；提前 return、条件跳过 SetFlag 会导致永久死锁 |
| **禁止与 MatMul 高阶 API 混用** | MatMul 内部使用 CrossCoreSetFlag，混用会 flagId 冲突 |
| **模式 0 需开启 batchmode** | 使用模式 0 时必须通过 SetScheduleMode 使能 batchmode，否则多流并发可能死锁 |
| **Kernel 类型匹配** | 使用核间同步时需设置正确的 Kernel 类型（MIX_AIV_1_0、MIX_AIC_1_0 等） |
| **PIPE_S 限制** | `CrossCoreWaitFlag` 的 `PIPE_S` 参数仅 Ascend 950 支持 |

### 5.4 SyncAll

全核全局同步屏障：所有参与的核都必须执行到同一个 SyncAll 点后，才能共同继续。`SyncAll<true>` 仅同步 AIV 核（纯 Vector 场景），`SyncAll<false>` 同步所有核含 AIC（融合算子场景）。开销最大，仅在多核间操作同一 GM 且有数据依赖时使用。

**排查规则**：

| 检查项 | 说明 |
|--------|------|
| **各核路径执行次数一致** | 所有参与的核从入口到出口经过的 SyncAll 总次数必须相等，否则挂死。不同核可以在不同位置执行 SyncAll（如某些核提前 SyncAll 并 return），只要总数一致即可 |
| **单核场景无意义** | 使用 SyncAll 但只有单核运行时应删除 |
| **可替代性** | 仅两核间有依赖时应替换为 CrossCoreSetFlag/WaitFlag |

**路径计数操作方法**（避免漏看）：

1. 列出所有从入口函数到 return 的独立执行路径——按核类型（AIC/AIV）、coreIdx/blockIdx 条件、if/else 分支展开
2. 对每条路径，**递归进入所有被调用的函数**，收集路径上遇到的每一个 SyncAll 调用点
3. 将每条路径的 SyncAll 计数填入表格，逐路径比较
4. 循环中含 SyncAll 时，确认所有核的循环次数表达式相同

---

## 六、同步精度与过度同步判定

### 6.1 精度优先级（从优到劣）

| 等级 | 方式 | 精度 | 性能影响 |
|------|------|------|---------|
| 1 | TPipe EnQue/DeQue | Stage 级自动 | 最小 |
| 2 | TQueSync<src, dst> | 精确到流水对 | 小 |
| 3 | SetFlag/WaitFlag<HardEvent> | 精确到流水对 | 小 |
| 4 | PipeBarrier<specificPipe> | 单流水全阻塞 | 中 |
| 5 | PipeBarrier<PIPE_ALL> | 全流水线停顿 | 大 |
| 6 | SyncAll | 全核同步 | 最大 |

### 6.2 过度同步判定规则

| 现象 | 判定 | 优化建议 |
|------|------|---------|
| 使用 `PipeBarrier<PIPE_ALL>` 但只涉及 2 个流水 | 过度 | 替换为 `TQueSync<srcPipe, dstPipe>` 或对应 `SetFlag/WaitFlag<HardEvent>` |
| 连续两个 PipeBarrier 之间无需保护的指令 | 冗余 | 删除前一个 |
| EnQue/DeQue 已覆盖的 Stage 间又加了 SetFlag/WaitFlag | 冗余 | 删除手动同步 |
| 使用 SyncAll 但只有单核运行 | 无意义 | 删除 |
| 同一流水内操作不同地址但加了 PipeBarrier | 冗余 | 删除（同流水内硬件保序，不同地址无依赖） |
| 循环每次迭代都加 PIPE_ALL 但实际只需 Double Buffer 交替同步 | 过度 | 改用 `MTE3_MTE2` 的 SetFlag/WaitFlag 交替同步 |
| 使用 SyncAll 但仅两个核间有依赖 | 过度 | 替换为 CrossCoreSetFlag/WaitFlag |

### 6.3 性能影响说明

- `PipeBarrier<PIPE_ALL>`：所有流水线排空，前序全部指令完成后后续才执行。等价于插入一个全局停顿点，破坏所有流水并行
- `PipeBarrier<specificPipe>`：只阻塞目标流水，其他流水可继续执行
- `TQueSync` / `SetFlag-WaitFlag`：只在目标流水等待源流水，不影响无关流水
- `SyncAll`：所有核停顿等待，是全系统级的同步点
- 精确同步**保留流水并行度**，过粗同步**破坏流水并行度**

---

## 七、典型同步模式

### 7.1 标准三段式流水（TPipe 自动同步）

```
Tile 0:  CopyIn → EnQue → DeQue → Compute → EnQue → DeQue → CopyOut
Tile 1:           CopyIn → EnQue → DeQue → Compute → EnQue → ...
```

无需手动同步。排查时 EnQue/DeQue 覆盖的依赖不告警。

### 7.2 Double Buffer 手动同步

```cpp
SetFlag<HardEvent::MTE3_MTE2>(EVENT_ID0);
SetFlag<HardEvent::MTE3_MTE2>(EVENT_ID1);

for (uint32_t i = 0; i < loopCount; i++) {
    int32_t eventID = (i % 2 == 0 ? EVENT_ID0 : EVENT_ID1);
    WaitFlag<HardEvent::MTE3_MTE2>(eventID);
    // CopyIn(PIPE_MTE2) + Compute(PIPE_V) + CopyOut(PIPE_MTE3)
    SetFlag<HardEvent::MTE3_MTE2>(eventID);
}
```

排查时需确认：
- SetFlag/WaitFlag 配对正确
- eventID 交替使用
- 初始的两个 SetFlag 为 WaitFlag 提供初始信号

### 7.3 AIC-AIV 协作模式

```cpp
if (g_coreType == AIC) {
    // Cube 计算
    CrossCoreSetFlag<0x2, PIPE_FIX>(0x8);
}
if (g_coreType == AIV) {
    CrossCoreWaitFlag(0x8);
    // Vector 后处理
}
```

排查时需确认：
- AIC 的 SetFlag 和 AIV 的 WaitFlag flagId 匹配
- 模式 ID 正确
- 所有代码路径下 SetFlag 都能执行到

### 7.4 Reduce 后读标量

```cpp
ReduceSum(dst, src, ...);     // PIPE_V
PipeBarrier<PIPE_V>();         // 等待 Vector 完成
scalar = dst.GetValue(0);     // PIPE_S
```

排查时需确认 V→S 的同步存在。如果使用 `PipeBarrier<PIPE_ALL>` 则判定为过度同步。

---

## 八、排查流程

### 前置规则（分析前必须遵守）

- **跨函数追踪**：依赖分析范围不限于单个函数。函数末尾的异步操作（如 MTE3 DataCopy）在函数返回后可能仍未完成，必须追踪到调用者和后续函数中的操作（详见 4.4）
- **分支全覆盖**：if/else、switch、模板特化的每个分支都必须独立分析，不能只看一个分支
- **assert 不是终止点**：assert 在 release 模式下编译为空操作，后续代码仍可达，assert 前后都可能需要同步
- **FreeTensor 不等待**：FreeTensor 仅释放缓冲区管理权，不等待异步操作完成
- **SyncAll 路径计数**：代码中存在 SyncAll 时，必须验证所有参与核从入口到出口经过的 SyncAll 总次数相等（按 5.4 路径计数操作方法），不一致则判定为挂死风险

### 决策树（对每对指令 A→B）

```
1. A 和 B 操作同一 tensor/内存区域？
   ├─ 否 → 检查是否为多核通信语义依赖（4.5：数据区写入 + 状态区写入）
   │        ├─ 是 → 两者之间需要 PipeBarrier<PIPE_ALL>
   │        └─ 否 → 无依赖，跳过
   ├─ 同一 tensor 不同偏移（可静态证明不重叠） → 无依赖，跳过
   └─ 是（或无法证明不重叠） →
       2. A 和 B 属于同一流水？
          ├─ 是 → 同流水内硬件保序，跳过
          │        例外：PIPE_V 内同 tensor 重叠区域的 RAW/WAR/WAW 需要 PipeBarrier<PIPE_V>
          └─ 否 →
              3. 是否在 AIC 分支？
                 ├─ 是 → 框架自动同步，跳过
                 └─ 否 →
                     4. A→B 之间是否有有效同步？
                        （同步点必须位于 A 之后、B 之前，方向匹配。
                         注意：提前 return 的路径可能跳过条件分支内的同步点。）
                        ├─ 有 → 5. 同步精度是否最优？（参考六.2）
                        │        ├─ 是 → 已正确覆盖
                        │        └─ 否 → 过度同步
                        └─ 无 → 6. 是否有间接同步？（EnQue/DeQue、编译器自动）
                                   ├─ 是 → 已正确覆盖
                                   └─ 否 → **缺失同步**
```
