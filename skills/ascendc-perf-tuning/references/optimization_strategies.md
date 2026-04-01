# 性能优化策略

AscendC 算子性能优化策略汇总，按瓶颈类别组织。使用 `perf_analyze.py` 的报告确定瓶颈类型后，查阅对应章节。

> **来源文档**：本文内容提炼自 CANN 8.5.0 Ascend C 算子开发指南第 3.5–3.7 节（性能分析、SIMD 算子性能优化、优秀实践）以及算子开发工具用户指南第 8 章（msProf）。

---

## 1. Tiling 策略优化

### 1.1 核间负载均衡

**优先级**：中

AI 处理器的物理核数固定。当数据总量不能被核数整除时，部分核（"尾核"）需要多处理一份数据，导致其他核空闲等待，整体性能下降。

**问题示例**：20 个核处理 25 个数据块 → 前 5 个核各多算 1 块，后 15 个核先完成后空等。

**解决方案**：将尾块均匀分散到更多核上，使各核最大工作量差异最小化。

**关键公式**：
```
formerNum  = totalBlocks % blockDim        // 需多算一块的核数
tailNum    = blockDim - formerNum          // 标准工作量的核数
formerLen  = ceil(totalBlocks / blockDim)  // "前核"每核处理块数
tailLen    = floor(totalBlocks / blockDim) // "尾核"每核处理块数
```

**FlashAttention 实战**：causal 场景下，atten_mask 为下三角形，各行有效计算块数不等。按行分核导致第 1 核仅 1 块而第 8 核需算 8 块。优化方案：按基本块总数（36 块）均分到 9 核，每核 4 块，性能提升一倍。

### 1.2 最大化 Tile 尺寸

每次处理尽可能多的数据可以减少循环次数，降低流水启停开销。

- **UB 容量**：192KB（910B）、248KB（950）、256KB（310P）
- 使能 DoubleBuffer 时，实际可用 UB 需除以 2
- 多个 Tensor 同时使用 UB 时，需扣除所有 Tensor 的空间

**FlashAttention 实战**：原实现 UB 使用量 158KB < UB 总量，基本块 (64,128) 循环 32 次。扩大基本块至 (128,128) 后循环仅 16 次，性能翻倍。

**代码示例**：
```cpp
// 优化前：UB 未用满
pipe->InitBuffer(ubBuffer, 120 * 1024);
pipe->InitBuffer(tmpBuffer, 30 * 1024);
pipe->InitBuffer(vecClc3, 8 * 1024);
// 总计 158KB < UB Size

// 优化后：充分利用 UB 空间
pipe->InitBuffer(ubBuffer, 150 * 1024);
pipe->InitBuffer(tmpBuffer, 38 * 1024);
pipe->InitBuffer(vecClc3, 8 * 1024);
```

### 1.3 L2 Cache 切分

对于大 Tensor，需要设计 Tiling 策略使常用数据尽量驻留在 L2 Cache 中：

- **L2 容量**：32MB（910B）、128MB（950）、16MB（310P）
- 频繁访问的数据应在多次迭代间保持在 L2 中
- 一次性访问的数据应设置 `CACHE_MODE_DISABLE` 避免污染 L2

---

## 2. 头尾开销优化

### 2.1 头开销来源

算子执行计算前产生的时延，包括：

1. **核启动**：每个核初始化、加载配置和资源
2. **TLB Miss**：首次内存访问需从内存加载页表项
3. **同地址访问冲突**：多核同时访问同一 512B 地址范围时被串行化
4. **变量初始化**：TilingData 从 GM 拷贝到栈空间

**典型值**：Atlas A2/A3 满核头开销约 **20–21 μs**。

头开销随启动核数增加而增加，对于微秒级算子，头开销可能占总耗时的显著比例。

### 2.2 设置合适的核数和 Kernel 类型

**优先级**：高

对于整体耗时在微秒级且单核计算量较少的算子，可以通过减少启动核数来降低头开销。

**权衡公式**：`总耗时 = 头开销(核数) + 计算时间 / 核数`

**设置方法**：
- 自定义算子工程：在 TilingFunc 中调用 `SetBlockDim()` 设置核数
- Kernel 直调工程：在 `<<<>>>` 调用时指定核数

**Kernel 类型注意事项**：
- 纯 Vector 算子如果以 MIX 模式启动，会同时启动 Cube 核，产生不必要的头开销
- 算子工程默认按 AIV:AIC = 2:1 的比例下发任务
- 推荐手动设置 Kernel 类型以最小化头开销

### 2.3 限制 TilingData 结构体大小

**优先级**：中

TilingData 结构体会在 Kernel 启动时从 GM 拷贝到 AI 处理器的栈空间，拷贝开销为 μs 级别。在小 shape 场景下优化收益尤为明显。

**优化方向**：
1. **去除冗余字段**：如 `blockDim` 已通过 `SetBlockDim` 设置，Kernel 侧可用 `GetBlockNum()` 获取
2. **选择最小足够类型**：核数不超过 256 → `uint8_t`；长度不超过 42 亿 → `uint32_t`
3. **合理排布字段**：相同大小的类型放在一起，避免对齐填充
4. **整体 8 字节对齐**：Ascend C 框架会自动补齐

**反例**（浪费空间）：
```cpp
BEGIN_TILING_DATA_DEF(TilingData)
  TILING_DATA_FIELD_DEF(uint64_t, blockDim);      // 冗余，可用 GetBlockNum() 获取
  TILING_DATA_FIELD_DEF(uint64_t, formerNum);      // uint8_t 足够
  TILING_DATA_FIELD_DEF(uint64_t, formerLength);   // uint32_t 足够
END_TILING_DATA_DEF;
```

**正例**（优化后）：
```cpp
BEGIN_TILING_DATA_DEF(TilingData)
  TILING_DATA_FIELD_DEF(uint8_t, formerNum);
  TILING_DATA_FIELD_DEF(uint8_t, tailNum);         // 紧凑排布，仅需 2B 填充
  TILING_DATA_FIELD_DEF(uint32_t, formerLength);
  TILING_DATA_FIELD_DEF(uint32_t, tailLength);
  TILING_DATA_FIELD_DEF(uint32_t, alignNum);
END_TILING_DATA_DEF;
```

**排布反例**（填充浪费）：
```cpp
BEGIN_TILING_DATA_DEF(TilingData)
  TILING_DATA_FIELD_DEF(uint8_t, formerNum);       // +3B 填充
  TILING_DATA_FIELD_DEF(uint32_t, formerLength);
  TILING_DATA_FIELD_DEF(uint8_t, tailNum);         // +3B 填充
  TILING_DATA_FIELD_DEF(uint32_t, tailLength);
  TILING_DATA_FIELD_DEF(uint32_t, alignNum);       // +4B 尾部填充
END_TILING_DATA_DEF;
// 总计多出 10 字节填充
```

### 2.4 避免 TPipe 在类内创建和初始化

**优先级**：中

**编译器背景**：当类变量只初始化/赋值一次时，编译器可以进行 Scalar 常量折叠和常量传播优化，使变量值驻留在寄存器中，减少内存读取操作。

**问题**：TPipe 是管理全局内存和同步的框架。当 TPipe 对象在 Kernel 类内部创建时，TPipe 初始化会设置全局 TPipe 指针，导致类的内存空间有被外部"污染"的风险。编译器采取保守策略，不对类内 Scalar 变量做常量折叠/传播优化。

**反例**（TPipe 在类内创建）：
```cpp
template <typename ComputeT>
class KernelExample {
public:
    __aicore__ inline void Init(...)
    {
        pipe.InitBuffer(xxxBuf, BUFFER_NUM, xxxSize);
    }
private:
    TPipe pipe;  // 在类内创建 → 阻止编译器优化
};

extern "C" __global__ __aicore__ void example_kernel(...)
{
    KernelExample<float> op;
    op.Init(...);
}
```

**正例**（TPipe 在类外创建，传指针）：
```cpp
template <typename ComputeT>
class KernelExample {
public:
    __aicore__ inline void Init(..., TPipe* pipeIn)
    {
        pipe = pipeIn;
        pipe->InitBuffer(xxxBuf, BUFFER_NUM, xxxSize);
    }
private:
    TPipe* pipe;  // 仅保存指针
};

extern "C" __global__ __aicore__ void example_kernel(...)
{
    TPipe pipe;                          // 在 Kernel 入口创建
    KernelExample<float> op;
    op.Init(..., &pipe);                 // 传指针
}
```

**性能对比**：
- Scalar 平均时间：281μs → 236μs，下降 **17%**
- Scalar 占比：21% → 17%

### 2.5 缩减 Tensor ShapeInfo 维度

如果 Kernel 未使用 ShapeInfo，可在包含头文件前定义 `K_MAX_SHAPE_DIM 0`：

```cpp
#define K_MAX_SHAPE_DIM 0
#include "kernel_operator.h"
```

这会减少 ShapeInfo 占用的栈空间和相关 Scalar 指令。

---

## 3. 流水编排优化

### 3.1 使能 DoubleBuffer

**优先级**：中

AI Core 上的指令队列（Vector/Cube/MTE2/MTE3）可以并行执行。DoubleBuffer 将数据一分为二，使数据搬运与计算并行：

```
无 DoubleBuffer: CopyIn → Compute → CopyOut → CopyIn → Compute → CopyOut
有 DoubleBuffer: CopyIn[0] → CopyIn[1]+Compute[0] → CopyOut[0]+Compute[1] → ...
```

**使能方法**：
```cpp
// InitBuffer 第二个参数设为 2 即可
pipe.InitBuffer(inQueueX, 2, tileSize);   // 2 = DoubleBuffer
pipe.InitBuffer(outQueueZ, 2, tileSize);
```

**注意事项**：
- DoubleBuffer 会使 UB 占用翻倍（2 份 buffer），需确保 UB 空间足够
- 循环次数必须 ≥ 2 才有意义
- 当数据搬运时间远小于计算时间时，收益不明显
- 原始数据很小、一次可算完时，强行拆分反而降低利用率

**不适用场景**：
- 数据搬运时间 << 计算时间（搬运占比低，优化空间有限）
- 数据能一次性放入 UB 完成计算（拆分降低利用率）

### 3.2 使能异步 Iterate/IterateAll 接口

**优先级**：高

在 MIX 场景（AIC + AIV 混合编程）中，调用 Matmul 的 `Iterate` 或 `IterateAll` 时：
- **同步方式** `Iterate<true>()`：每次调用触发一次 AIV→AIC 消息发送
- **异步方式** `Iterate<false>()`：仅首次调用发送消息，后续无需发送

异步方式减少了核间通信开销，推荐在 MIX 场景下使用。

**注意**：使用异步接口需要设置 Workspace：
```cpp
mm.SetWorkspace(workspace, singleCoreM * singleCoreN * sizeof(float));
```

**反例**（同步方式）：
```cpp
while (mm.template Iterate()) {    // 每次迭代发一次消息
    auto cInUB = qVecIn.AllocTensor<float>();
    mm.GetTensorC(cInUB);
    // ...
}
```

**正例**（异步方式）：
```cpp
mm.SetWorkspace(workspace, size);  // 必须设置 Workspace
while (mm.template Iterate<false>()) {  // 仅首次发消息
    auto cInUB = qVecIn.AllocTensor<float>();
    mm.GetTensorC(cInUB);
    // ...
}
```

### 3.3 Cube-Vector 流水并行（CV 并行）

**优先级**：高

当 Cube 在 L0 上计算时，Vector 可以同时处理之前 Cube 的输出结果。设计 Tiling 策略时应考虑此重叠机会。

**FlashAttention 实战**：
1. **Matmul 缓存机制**：Matmul 一次计算多个基本块缓存到 GM，Vector 分多次取结果
2. **间隔插入计算**：在 Vector 等待 Cube 的间隔中，插入下一轮循环的 Vector 计算

```cpp
// 原始伪代码
mm1_compute();
dropout();
Sub();
mm2_compute();
Softmax();

// 优化后：在 CV 间隔插入下轮 Vector 计算
mm1_compute();
dropout();
Sub();
dropout_next_round();    // 利用 CV 间隔
Sub_next_round();        // 利用 CV 间隔
mm2_compute();
Softmax();
```

### 3.4 避免 AIC/AIV 同步依赖

最小化核间同步点。每次同步强制所有核等待最慢的核完成。

**核间同步模式**（NPU 220x/300x）：
- **模式 0**：所有 AIC 核间同步 / 所有 AIV 核间同步
- **模式 1**：AI Core 内部 AIV 核间同步
- **模式 2**：AI Core 内部 AIC 与 AIV 之间同步

**注意事项**：
- `CrossCoreSetFlag` 和 `CrossCoreWaitFlag` 必须成对使用
- 同一 flagId 的计数器最多设置 15 次
- 不建议与 Matmul 高阶 API 同时使用（flagId 冲突风险）

---

## 4. 内存访问优化

### 4.1 单次搬运数据量 ≥ 16KB

**优先级**：高

不同搬运数据量对带宽利用率影响显著。实测结果显示，单次搬运 ≥ 16KB 时可接近峰值带宽。

**优化方法**：使用 `DataCopyParams` 的 `blockCount/blockLen/srcStride/dstStride` 参数批量搬运，避免用 for 循环多次小量搬运。

**反例**（for 循环小量搬运）：
```cpp
// 每行 16KB 中搬运前 2KB，共 16 行
for (int i = 0; i < imgHeight; i++) {
    DataCopy(tensorIn[i * copyWidth], tensorGM[i * imgWidth], copyWidth);
    // 每次仅搬 2KB，远低于 16KB 阈值
}
```

**正例**（DataCopyParams 批量搬运）：
```cpp
DataCopyParams copyParams;
copyParams.blockCount = imgHeight;                      // 16 行
copyParams.blockLen = copyWidth / 8;                    // 单位 DataBlock(32B)
copyParams.srcStride = (imgWidth - copyWidth) / 8;      // 源间隔
copyParams.dstStride = 0;                               // 连续写
DataCopy(tensorGM, tensorIn, copyParams);
// 一次搬运 32KB，充分利用带宽
```

### 4.2 GM 地址 512B 对齐

**优先级**：高

由于 AI 处理器内部设计约束，GM 地址 512B 对齐时带宽效率最优。非对齐时带宽最多下降 **30%**。

**关键事实**：
- Kernel 入参地址（包括 Workspace/Tiling）由框架保证 512B 对齐
- 开发者需注意 Kernel 内部偏移计算保持对齐
- 数据搬运会被拆成 128B/256B/512B 不同长度，非对齐向上取整
- Tiling 应尽量让搬运内轴满足 128B/256B/512B 对齐

**FlashAttention 实战**：workspace 地址未 512B 对齐导致 FixPipe 出现大量异常 128B 搬运，FixPipe 占比高达 81%。强制 512B 对齐后，FixPipe 时间减半。

```cpp
// 强制 workspace 地址 512B 对齐
constexpr uint64_t ADDR_ALIGN_SIZE = 512;
workspaceOffset = (workspaceOffset + dataSize + ADDR_ALIGN_SIZE) /
                  ADDR_ALIGN_SIZE * ADDR_ALIGN_SIZE;
```

### 4.3 高效使用搬运 API

**优先级**：高

搬运 API 应尽可能通过配置搬运控制参数实现连续/固定间隔搬运，避免 for 循环逐块搬运。使用 `DataCopyParams` 的效率远高于循环调用。

### 4.4 避免同地址访问

**优先级**：高

**适用平台**：Atlas A2/A3 系列

当多核同时访问 GM 中同一 512B 范围内的地址时，请求会被串行处理（硬件数据一致性要求），性能下降 **10–20%**。

**解决方案一：调整数据访问顺序**
```cpp
// 原始：所有核按相同顺序遍历，同一时刻访问相邻地址
for (int32_t i = 0; i < loopOneCore; i++) {
    CopyIn(i);
    Compute();
    CopyOut(i);
}

// 优化：各核错峰访问，避免同时访问同一 512B 范围
for (int32_t i = 0; i < loopOneCore; i++) {
    int32_t newProgress = (i + GetBlockIdx()) % loopOneCore;
    CopyIn(newProgress);
    Compute();
    CopyOut(newProgress);
}
```

**解决方案二：修改切分方向**
- 将列方向切分改为行方向切分
- 使各核每轮处理不同行的数据，地址分散到不同 512B 范围

### 4.5 设置合理的 L2 CacheMode

**优先级**：高

**适用平台**：Atlas A2/A3 系列

L2 Cache 带宽比 GM 带宽高数倍。命中 L2 时搬运耗时显著降低。

**CacheMode 选项**：
- `CACHE_MODE_NORMAL`：数据经过 L2 Cache（默认）
- `CACHE_MODE_DISABLE`：数据绕过 L2 Cache

**策略**：对一次性访问的数据设置 `CACHE_MODE_DISABLE`，避免其替换 L2 中的高频数据。

```cpp
// 重复读取的数据：保留在 L2
xGm.SetL2CacheHint(CacheMode::CACHE_MODE_NORMAL);

// 一次性访问的数据：绕过 L2
yGm.SetL2CacheHint(CacheMode::CACHE_MODE_DISABLE);
```

**原理**：当数据总量超出 L2 容量时，AI Core 会替换旧数据。替换过程需要先将旧数据写回 GM（占用 GM 带宽），然后新数据才能进入 L2。一次性数据污染 L2 会导致高频数据被换出。

### 4.6 算子与高阶 API 共享临时 Buffer

如果多个高阶 API（如 SoftMax、Add）各自需要临时 Buffer，可以在非重叠操作间共享同一块 Buffer，增大有效 tile 尺寸。

**示例**：SoftMax 和 Add 共享 64KB 临时 Buffer → 循环次数从 16 减少到 8。

### 4.7 纯搬运算子使用 TQueBind

对于仅做数据搬运、不做计算的算子，使用 `TQueBind<VECIN, VECOUT>` 可以避免不必要的 LocalTensor→LocalTensor 拷贝。

### 4.8 避免 Unified Buffer Bank 冲突

**UB Bank 结构**（910B/950）：
```
总 bank 数:     48
bank group:     16 组（每组 3 个 bank）
单 bank 大小:   128 行 × 32B = 4KB
每周期访问:     每个 bank group 1 行（32B）
```

**冲突类型**：
- **读写冲突**：同一 bank 同时读和写
- **写写冲突**：同一 bank group 同时多次写
- **读读冲突**：同一 bank group 同时多次读

**解决方案**：
1. **调整访问模式**：将"跳读+连写"改为"连读+跳写"
2. **添加 padding**：在 buffer 分配时加入偏移量，使地址错开到不同 bank group
```cpp
// 添加 256B padding 避开 bank 冲突
pipe.InitBuffer(inQueueX, 1, 4096 * sizeof(float) + 256);
```

### 4.9 缩减 K_MAX_SHAPE_DIM

如果 Kernel 不使用 ShapeInfo，设置 `K_MAX_SHAPE_DIM 0` 可减少栈空间和 Scalar 指令数量：

```cpp
#define K_MAX_SHAPE_DIM 0
#include "kernel_operator.h"
```

---

## 5. 向量计算优化

### 5.1 UB 融合（Unified Buffer Fusion）

**优先级**：高

多个连续的 Vector 操作直接在 UB 中完成，不将中间结果写回 GM，消除不必要的 MTE2/MTE3 往返。

**模式对比**：
```
未融合: GM→UB→Compute1→GM→UB→Compute2→GM    // 6 次 GM 访问
已融合: GM→UB→Compute1→Compute2→UB→GM         // 2 次 GM 访问
```

### 5.2 灵活使用 Counter 模式

Vector 指令的 Counter 模式允许精确处理指定数量的元素，无需填充到完整 repeat 边界，减少无效计算。

### 5.3 低延迟指令优化归约操作

对于 reduction 操作（sum、max 等），优先使用专用低延迟归约指令，避免通用 Vector 指令加手动归约循环。

---

## 6. 矩阵计算优化

### 6.1 BT Buffer 实现高效 Bias

BiasTable（BT）Buffer 容量 1KB，64B 对齐。在矩阵乘法过程中，可直接通过 BT Buffer 加载 Bias，避免占用 UB 空间或额外的 Vector 操作。

### 6.2 FP Buffer 存放量化参数

Fixpipe（FP）Buffer 用于存储量化参数，实现 Cube 输出的高效随路量化。

**支持的量化类型**（Atlas A2/A3）：
- S32→FP16、S32→S32、S32→S4/S8/S16
- FP32→FP16、FP32→BF16、FP32→S8/S4、FP32→FP32

**注意**：不支持 int32_t → bfloat16_t 的直接随路量化。需在 AIV 上做 int32→float→bfloat16 两步转换，或在 AIC 上做 float→bfloat16 随路量化。

### 6.3 L0C Buffer 累加

在需要多次矩阵乘法并累加结果的场景中，直接在 L0C Buffer 中累加，避免反复的 L0C→UB→L0C 搬运。

**L0C 容量**：128KB（910B）、256KB（950/310P）

### 6.4 较小矩阵长驻 L1

对于 A×B，如果 A 远小于 B：
- 将 A 加载到 L1 Buffer 并驻留
- 分批加载 B 的各块到 L0B
- 复用 L1 中的 A 数据，减少 GM→L1 搬运次数

### 6.5 Matmul 使能 AtomicAdd

当多个核的计算结果需要累加到同一输出区域时，使能 AtomicAdd 可避免显式的核间同步和归约步骤。

**性能实测**：M=64, N=256, K=256 场景下，使能 AtomicAdd 后平均 cycle 从 154181 降至 135054，性能优化 **12.4%**。

### 6.6 MTE1 与 Load3D 指令

MTE1 和 MMAD 指令队列深度仅 32。从 L1 搬运到 L0 时：
- Load2D 需要发射 32 条指令
- Load3D 只需 1 条指令

**建议**：使用 Load3D 减少指令数量，避免队列满导致流水断流。

---

## 7. FlashAttention 性能调优实战总结

以 FlashAttentionScoreGrad 算子为例，在 Atlas A2 平台上的优化过程：

### 7.1 优化点汇总

| 优化点 | 瓶颈类型 | 优化手段 | 效果 |
|-------|---------|---------|------|
| 调整基本块 | 循环过多 | (64,128) → (128,128)，充分利用 UB | 循环减半，性能翻倍 |
| CV 流水并行 | 流水气泡 | Matmul 缓存 + CV 间隔插入下轮计算 | CV 并行度显著提升 |
| 核间均衡 | 负载不均 | causal 场景按基本块总数均分 | 性能翻倍 |
| FixPipe 优化 | FixPipe 81% | workspace 地址 512B 对齐 | FixPipe 时间减半 |
| MTE2 优化 | MTE2 bound | 输入格式 BSH → BNSD，搬运连续化 | 异常搬运时长减半 |

### 7.2 关键经验

1. **先看 Profiling 数据**，确定瓶颈类型（哪条流水利用率最高）
2. **再看流水图**，分析是否存在断流、气泡、异常搬运
3. **优化一个瓶颈后**，重新采集数据，瓶颈可能转移到其他流水
4. **地址对齐是隐性杀手**，workspace/GM 地址未对齐可能导致数倍性能差异
5. **数据排布格式影响搬运效率**，不连续的跳地址读取远慢于连续搬运

---

## 8. 性能数据获取方法

### 8.1 上板 Profiling（msprof op）

```bash
# 基本用法
msprof op --output=$HOME/output $HOME/MyApp/out/main

# 指定采集项
msprof op --aic-metrics=Default,Roofline --output=./prof ./my_op
```

输出 CSV 文件：
- `ArithmeticUtilization.csv`：Cube/Vector 指令 cycle 占比
- `PipeUtilization.csv`：各计算单元和搬运单元耗时占比
- `L2Cache.csv`：L2 Cache 命中率
- `Memory.csv`：内存吞吐数据

### 8.2 仿真 Profiling（msprof op simulator）

```bash
# 基本用法
msprof op simulator --soc-version=Ascend950 --output=./prof ./my_op

# 生成指令流水图
msprof op simulator --soc-version=Ascend950 --aic-metrics=TimelineDetail ./my_op
```

输出：
- `visualize_data.bin`：导入 MindStudio Insight 查看热力图、Roofline 图等
- `trace.json`：导入 Chrome `chrome://tracing` 查看指令流水图

### 8.3 cannsim 仿真

```bash
# 使用 cannsim skill
bash cannsim_run.sh --op <op_name> --repo <repo_path>
```

输出 `trace_core*.json`，可用本 skill 的 `perf_analyze.py` 解析。

### 8.4 Roofline 瓶颈分析

Roofline 模型构建处理器性能上限，快速判断算子是**计算受限**还是**访存受限**：

- **横轴**：算术强度（Arithmetic Intensity）= 总浮点运算次数 / 总访存数据量（Ops/Byte）
- **纵轴**：计算性能（Performance）= 每秒浮点操作数（TOps/s）
- **屋顶线**：理论最大计算性能
- **带宽斜线**：内存带宽限制

```
若算术强度 < 平衡点 → 访存受限（Memory Bound）→ 优化搬运
若算术强度 > 平衡点 → 计算受限（Compute Bound）→ 优化计算
```
