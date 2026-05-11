---
name: scalar-optimization
description: 昇腾NPU AI Core算子的Scalar性能优化指导。当用户编写、审查或优化AscendC算子（特别是Cube/Mix类算子如Matmul、Conv、FlashAttention、QuantBatchMatmul等）时使用本skill诊断和消除ScalarBound。触发场景包括：算子profiling显示Scalar耗时占比过高、流水线出现明显bubble、Load/Store指令占比超过30%、icache miss、寄存器spill严重、需要review AscendC算子代码寻找Scalar优化空间，或用户主动询问"如何优化Scalar"、"为什么ScalarBound"、"算子Scalar性能差"。本skill提供7条编码原则、4类优化模式、诊断流程及典型代码改写示例。
---

# Scalar优化 Skill - 昇腾NPU算子性能优化

## 核心结论先行

**消除ScalarBound的关键不在于减少Scalar计算指令的数量，而在于减少Load/Store指令的数量。** Load/Store的根源是编译器寄存器Spill，而Spill是由不当的编码方式诱发的。

---

## 1. 何时启用本skill

满足以下任一条件即应应用：

- 算子是 Cube 类（Matmul/Conv）或 Mix 类（FlashAttention）—— 这两类是 ScalarBound 重灾区（占比 >97%）
- Profiling 显示 Scalar 耗时显著高于其它流水线（如 BatchMatmul 中 Scalar 18155 cycle 远超其它）
- Cube/MTE/Vector 流水线之间出现 bubble（>1000 cycle 的间隔）
- `instr_popped` dump 显示 Load/Store 指令占比 > 30%
- 算子启动头开销异常大（如 tilingdata 拷贝引入数千 cycle 开销）
- 用户主动让你 review AscendC kernel 代码或诊断 Scalar 问题

---

## 2. ScalarBound 成因总图

```mermaid
flowchart TD
    A[算子代码编码方式] --> B{编译器寄存器分配}
    B -->|寄存器够用| C[变量驻留寄存器]
    B -->|寄存器不够| D[寄存器Spill]
    D --> E[生成大量Load/Store指令]
    E --> F[Scalar流水线被Load依赖阻塞]
    F --> G[ScalarBound]
    G --> H1[流水中断<br/>Cube/MTE bubble]
    G --> H2[Scalar耗时直接<br/>拖慢端到端]

    A2[I-Cache容量不足] --> I[icache miss]
    I --> F

    A3[复杂分支 / 状态机] --> J[分支预测失败]
    J --> F

    style D fill:#ffcccc
    style G fill:#ff9999
    style E fill:#ffcccc
```

**诱发寄存器Spill的常见编码模式：**
- 类成员变量过多（每个成员需 `this`+offset 访问）
- 结构体变量整体拷贝（触发字段逐个 Load/Store）
- 变量生命周期过长（长期占用寄存器）
- 多级指针解引用（每级一条 Load + 数据依赖链）
- 结构体内含动态索引数组（破坏别名分析与常量传播）

---

## 3. 七条 Scalar 高性能编码原则（清单 + 速查）

| # | 原则 | 核心做法 | 量化收益参考 |
|---|------|---------|-------------|
| P1 | **结构体内慎用数组** | 拆分为独立标量成员；避免动态下标访问 | QuantBatchMatmul 配合其它优化 Scalar -50% |
| P2 | **循环主尾块分离** | Prologue + Hot Loop（零分支）+ Epilogue | 消除热路径分支预测失败 |
| P3 | **显式编写循环代码** | 用嵌套 `for` 替代 `while(iterate())` 状态机 | for 回跳不走分支预测器 |
| P4 | **尽量使用局部变量** | 频繁访问参数从成员变量改为局部变量 | FusedInferAttentionScore 中 Cube核 Scalar -15% |
| P5 | **变量定义贴近使用位置** | 推迟定义至首次使用前；缩短活跃范围 | 缓解寄存器压力 |
| P6 | **避免多级指针解引用** | 用值类型聚合结构替代 `Struct*->member` | 2 次 Load → 1 次 Load |
| P7 | **避免使用超大结构体** | 单结构体 ≤64B（1个cacheline），最大 ≤128B；优先值传递而非指针传递 | 改善 D-Cache 局部性；规避 Spill 与指针别名 |

---

## 4. 四类通用优化模式

```mermaid
flowchart LR
    Root[Scalar优化] --> M1[模式1<br/>减少内存访问]
    Root --> M2[模式2<br/>消除编译器优化障碍]
    Root --> M3[模式3<br/>改善指令缓存]
    Root --> M4[模式4<br/>改善数据缓存]

    M1 --> M1a[局部变量替代成员变量 P4]
    M1 --> M1b[静态创建LocalTensor]
    M1 --> M1c[消除多级指针 P6]
    M1 --> M1d[直接读tilingdata入参指针<br/>避免拷贝]

    M2 --> M2a[去除结构体内动态索引数组 P1]
    M2 --> M2b[值类型替代指针类型 P6]

    M3 --> M3a[icache预取]
    M3 --> M3b[精简代码体量 / 循环拆分]

    M4 --> M4a[变量定义贴近使用 P5]
    M4 --> M4b[避免大结构体 P7]
    M4 --> M4c[减少数据拷贝]

    style M1 fill:#cce5ff
    style M2 fill:#fff3cd
```

**优先级建议（投入产出比降序）：**
1. **优先**：模式1「减少内存访问」—— Load/Store 占比 >30%，改代码结构即可
2. **其次**：模式2「消除编译器优化障碍」—— 隐蔽但修复成本低（改类型/布局）
3. **最后**：模式3、4「缓存优化」—— 需要 profiling 工具反复调参

---

## 5. ScalarBound 诊断流程

```mermaid
flowchart TD
    Start([疑似ScalarBound]) --> S1[Step 1: 采集profiling<br/>msprof / cannsim]
    S1 --> S2{Step 2: Scalar耗时<br/>是否高于其它流水线?}
    S2 -->|否| End1([非ScalarBound,<br/>排查其它瓶颈])
    S2 -->|是| S3[Step 3: 分析瓶颈类型]

    S3 --> T1{Load/Store占比 > 30%?}
    S3 --> T2{PC-Cycle图<br/>有长水平线?}
    S3 --> T3{分支预测<br/>失败率高?}

    T1 -->|是| F1[寄存器Spill]
    T2 -->|是| F2[I-Cache Miss]
    T3 -->|是| F3[分支预测问题]

    F1 --> O1[对照 P1/P4/P5/P6<br/>修改代码结构]
    F2 --> O2[icache预取 + 精简代码]
    F3 --> O3[P2循环主尾块分离<br/>P3显式for循环]

    O1 --> V[Step 5: 重新profiling<br/>对比Scalar cycle/<br/>Load-Store数/E2E耗时]
    O2 --> V
    O3 --> V
    V --> Done([完成])

    style F1 fill:#ffcccc
    style F2 fill:#ffe5cc
    style F3 fill:#ffffcc
```

**前置检查**：开始 Scalar 优化前先确认 tiling 策略与 MTE 搬运策略是否合理；若 kernel 启动开销占比过高或带宽利用率低，应优先解决这些问题。

---

## 6. 典型代码改写模板

### 6.1 成员变量 → 局部变量（原则 P4）

```c++
// BEFORE：成员变量，编译器无法跨函数缓存
class Op {
protected:
    ConstParam constParam;   // 类成员，每次访问需 this+offset
};

// AFTER：函数内局部变量，可常驻寄存器
__aicore__ inline void Op::Init() {
    ConstParam constParam;   // 局部变量
    // ... 使用 constParam ...
}
```

### 6.2 多级指针 → 值类型聚合（原则 P6）

```c++
// BEFORE：每次 matmulTiling_->Kb 需 2 次 Load
class MatMulPerBlock {
    const TCubeTiling *matmulTiling_;
};
isTailBL1 = (kInner + minStepK_) >= matmulTiling_->Kb;

// AFTER：值类型，1 次 Load
using TupleShape = AscendC::Shape<int64_t, int64_t, int64_t>;
TupleShape problemShape_;       // 值类型存储 m,n,k
Get<MNK_K>(problemShape_);
```

### 6.3 结构体内动态索引数组 → 独立标量（原则 P1）

```c++
// BEFORE：动态下标访问数组成员，破坏所有成员的常量传播
class MatMulPerBlock {
protected:
    event_t eventIdV2Mte2[2] = {EVENT_ID0, EVENT_ID1};
    uint16_t x1ScalePingPongID_ = 0;
};
SetFlag<HardEvent::V_MTE2>(eventIdV2Mte2[x1ScalePingPongID_]);

// AFTER：去除数组，直接用 ID 作为 event_t
class MatMulPerBlock {
protected:
    uint16_t x1ScalePingPongID_ = 0;
};
SetFlag<HardEvent::V_MTE2>(x1ScalePingPongID_);
x1ScalePingPongID_ ^= 1;
```

### 6.4 循环主尾块分离（原则 P2）

```c++
// BEFORE：每次迭代 3 次分支判断
for (uint64_t k = 0; k < maxK; k++) {
    if (k == 0)            { SetInitialParams(); }
    if (k % multiKAL1 == 0){ MTE2_LoadAL1(); }
    UpdataParams(k);
    if (k == maxK - 1)     { SetFinalParams(); }
    compute();
}

// AFTER：Prologue + Hot Loop（零分支）+ Epilogue
// Prologue
SetInitialParams(); UpdataParams(0); compute(); k = 1;
// Hot Loop：纯计算，无任何主路径分支
while (k < maxK - 1) {
    if unlikely(k == segmentEnd) { MTE2_LoadAL1(); segmentEnd += loadAkIter; }
    while (k < segmentEnd) { UpdataParams(k); compute(); k++; }
}
// Epilogue
UpdataParams(k); SetFinalParams(); compute();
```

### 6.5 隐式状态机 → 显式 for 嵌套（原则 P3）

```c++
// BEFORE：while(iterate()) 内部多层 if 进位，分支预测器不友好
while (IterateMFirstMMode(self)) { LoadAL1(); IterateK(self); }

// AFTER：显式嵌套 for，回跳走专用循环硬件，不走分支预测
for (uint64_t nBL1 = 0; nBL1 < ddr2l1LoopN; ++nBL1)
  for (uint64_t batch = 0; batch < ddr2l1LoopBatch; ++batch)
    for (uint64_t mAL1 = 0; mAL1 < ddr2l1LoopM; ++mAL1)
      for (uint64_t nL0 = 0; nL0 < l12l0LoopN; ++nL0)
        for (uint64_t mL0 = 0; mL0 < l12l0LoopM; ++mL0) {
            // L0 实际计算
        }
```

### 6.6 静态创建 LocalTensor（FlashAttention 类场景）

```c++
// BEFORE：通用 InitBuffer，含队列调度/状态追踪开销
pipe->InitBuffer(tmpBufL1KV[i], KV_L1_SIZE);
L1KVTensorPingPong[i] = tmpBufL1KV[i].template Get<T>();

// AFTER：编译期常量直接构造 LocalTensor
L1KVTensorPingPong0 = LocalTensor<T>(TPosition::B1,
    (Q_L1_SIZE + 2 * P_L1_SIZE) * 2, KV_L1_SIZE);
// 偏移 = 之前所有 buffer 大小之和 * 2（ping-pong），大小 = 元素数
```

**适用条件**：buffer 数量、大小、偏移在编译期完全确定，无动态分配需求。

### 6.7 超大结构体的三类风险（原则 P7）

```c++
// 反面 1：单结构体 >128B，跨多 cacheline，D-Cache miss 增多
struct HugeCtx {                  // 假设 sizeof = 256B
    int64_t fields[32];           // 横跨 4 个 cacheline
};

// 反面 2：超大结构体无法整体驻留寄存器 → 必然 Spill 到栈
void compute(HugeCtx ctx) {       // 值传递也救不回来：编译器仍会 Spill
    // 每次访问 ctx.fields[i] 都生成 Load
}

// 反面 3：指针传递引入别名分析失败
void compute(HugeCtx* a, HugeCtx* b) {
    a->fields[0] = 1;
    b->fields[0] = 2;             // 编译器无法证明 a != b
    int x = a->fields[0];         // 被迫重新 Load（不能复用上面的写入值）
}

// 正面：按功能拆成 ≤64B 的小结构体，热路径只持有当前阶段所需的小块
struct TileShape   { int64_t m, n, k; };          // 24B
struct LoopState   { uint32_t mIter, nIter, kIter; };  // 12B
// 函数内用值类型局部变量，配合 P4/P5 让编译器尽量保持在寄存器
```

**关键点**：值传递不是万能药 —— 结构体本身太大照样 Spill；解法是**拆分 + 缩小活跃范围**，而不仅是改传参方式。

### 6.8 icache 预取（原则对应 §4 模式 M3）

```c++
// 场景：循环体内调用大函数（如 Matmul 主 Reduce 调 LoadAL1 + IterateK），
// 函数代码体量超过 I-Cache 容量，PC-Cycle 图出现长水平线段（icache miss）。

// 在循环入口或函数调用前 1~2 个基本块处插入预取，
// 提前把即将执行的指令地址段拉入 I-Cache。
for (uint64_t k = 0; k < maxK; ++k) {
    // 在使用前提前预取下一轮要执行的代码段
    icache_preload((void*)&LoadAL1);   // 伪代码：实际用 AscendC 内置预取 API
    icache_preload((void*)&IterateK);

    LoadAL1(...);
    IterateK(...);
}
```

**调参原则**：
- 预取过早 → 被后续代码挤出 I-Cache，浪费带宽；
- 预取过晚 → 指令还未就绪，miss 仍然发生；
- 经验值：在目标代码执行前 1~2 个基本块处发出预取最稳妥。
- **反例**：循环次数 < 5 时，预取 + 三段式拆分（P2）的代码膨胀本身可能反过来诱发 I-Cache miss，需 profiling 验证。

### 6.9 tilingdata 直接读入参指针

```c++
// BEFORE：栈上拷贝整个大 tilingdata 对象，引入数千 cycle 头开销
TilingData tiling;
memcpy(&tiling, kernelTiling, sizeof(TilingData));

// AFTER：直接通过入参指针读字段，省去拷贝
auto baseM = kernelTiling->matmulTiling.baseM;
```

**收益示例**：FusedInferAttentionScore 头开销 9060 → 4117 cycle（-54.6%）；某极端 case -70.5%。

---

## 7. Code Review 检查表

审查 AscendC kernel 代码时按序检查（命中即提示对应原则）：

- [ ] 类是否存在大量成员变量？是否可以局部化？（P4）
- [ ] 类/结构体内是否有动态下标访问的数组？（P1）
- [ ] 是否有多级指针解引用（`a->b->c`）出现在热路径？（P6）
- [ ] 是否有变量在函数顶部定义但只在底部使用？（P5）
- [ ] 单个结构体大小是否超过 64B？是否可拆分？（P7）
- [ ] 是否有 `while(iterate())` 形态的状态机循环可改为显式 for？（P3）
- [ ] Reduce 主循环内是否仍有 `if (k==0)`/`if (k==maxK-1)` 等热路径分支？（P2）
- [ ] 是否有 tilingdata 整块拷贝到栈对象？能否改为直接读入参指针？
- [ ] FlashAttention/MM 类 buffer 布局是否已知？能否静态创建 LocalTensor？
- [ ] 大函数循环体是否可能触发 icache miss？是否需要预取？

---

## 8. 注意事项与边界

- **三段式拆分（P2）的反例**：循环次数 < 5 时，代码膨胀可能反而触发 I-Cache miss，需权衡。
- **icache 预取调参**：预取过早浪费带宽，过晚无效；建议在循环入口或函数调用前 1-2 个基本块处预取。
- **量化数据来源说明**：所有量化收益（-15%、-33%、-50%、-54.6% 等）均来自 Ascend 950 + CANN 9.0 实测；不同芯片/版本数值可能浮动，但优化趋势通用。
- **Vector 类算子**：占 ScalarBound 用例 <3%，本 skill 主要面向 Cube/Mix 场景，Vector 场景需单独评估。
- **优化前提**：本 skill 的所有原则都是为了帮助编译器更好地完成寄存器分配和常量传播 —— 修改前应有 profiling 数据支撑，不要无差别套用。

---

## 9. 参考实测收益（Ascend 950 / CANN 9.0）

| 算子 | Scalar 平均降幅 | 端到端平均提升 |
|------|----------------|---------------|
| FusedInferAttentionScore | **33.22%** | **14.74%** |
| QuantBatchMatmul | **50.15%** | **10.37%** |

ScalarBound 在两个算子上均**完全消除**。
