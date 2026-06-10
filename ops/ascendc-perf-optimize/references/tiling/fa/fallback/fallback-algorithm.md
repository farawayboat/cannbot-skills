# FA 族 — 兜底算法（HOST_OPT）

> FA 类算子（FIA、IFA、`flash_attention_score`、`prompt_flash_attention`、`mla_prolog_v*` 等）host 侧 Tiling 优化算法。
>
> 在三不变硬约束下（TilingData 结构体 / tiling 输入签名 / kernel 源码），按 **三层可改区域**（算法重写 / 公式调整 / 常量调优）路由到对应优化策略。

---

## 1. 路由流程

```
给定：算子名 + Shape (B, N_q, N_kv, S_q, S_kv, D, ...) + dtype + tiling 入口函数

Step 0 — 适用性判断：
  ├─ 输出 O = softmax(Q·Kᵀ/√d + mask)·V → FA 类算子，进入 Step 1
  └─ 非 FA 类 → 返回「暂未收录」

Step 1 — 三不变硬约束检查：
  ├─ TilingData 结构体是否被改动需求？ → 是 → 标 "out of scope" 停止
  ├─ tiling 输入签名是否被改动需求？ → 是 → 标 "out of scope" 停止
  ├─ kernel 源码是否被改动需求？ → 是 → 标 "out of scope" 停止
  └─ 全部满足 → 进入 Step 2

Step 2 — 诊断 baseline（读 host tiling + 读 kernel 验证字段消费）：
  ├─ 核间负载不均衡（方差 > 30%） → 倾向算法重写
  ├─ 单核 block 取值偏离最优区间 → 倾向公式调整
  ├─ 常量值在特定 shape 下非最优 → 倾向常量调优
  └─ 综合判断 → 输出 1-3 个候选

Step 3 — 可改区域路由：
  ├─ 算法重写（high 风险）→ 核间分配 / 单核块分配 / 规约启用判据
  ├─ 公式调整（medium 风险）→ 负载估算 / 单核 KV 分块 / 单核 Q 分块 / workspace
  └─ 常量调优（low-medium 风险）→ 负载容差 / pingpong 深度 / 步长粒度
```

---

## 2. 三层可改区域

> 三层定义见下。每层在具体算子中对应哪些函数，由执行者在 Step B（调用链提取）中识别。
> 候选生成的完整判据与准入规则见 [tiling-flow.md §7](tiling-flow.md#7-step-g--候选生成规则)。

| 层 | 风险 | 变化幅度 | 目标代码类型 |
|----|------|---------|------------|
| **算法重写** | high | 最大 | 核间分配算法 / 单核块分配 / 规约启用判据 |
| **公式调整** | medium | 中等 | 负载估算公式 / 单核 KV 分块公式 / 单核 Q 分块公式 / workspace 估算 |
| **常量调优** | low-medium | 最小 | 负载分配容差 / pingpong 预加载深度 / K 维步长 / M 维步长 |

### 2.1 算法重写

完全重写一个推导算法的内部逻辑，输入输出契约不变。

| 算法类型 | 抽象描述 |
|---|---|
| 核间分配算法 | 接收 (B, N, S, ...) 与切分参数，输出每核处理范围数组 |
| 单核块分配 | 接收单核 cost 上限，输出该核分到的块清单 |
| 规约启用判据 | 决定是否走 KV 维度规约路径，输出布尔标志 + 规约任务表 |

### 2.2 公式调整

改某个推导公式的具体表达，输入输出语义不变。

| 公式类型 | 抽象描述 |
|---|---|
| 负载估算公式 | 给定 (M, KV) 块大小输出预估 cost，决定分核边界 |
| 单核 KV 分块公式 | 决定 KV 方向单核基本块大小（影响 inner_loop） |
| 单核 Q 分块公式 | 决定 Q 方向单核基本块大小（影响 L0A 占用） |
| workspace 估算公式 | 决定 mm1/mm2/规约累积所需 workspace |

### 2.3 常量调优

改单一常量值。

| 常量类型 | 抽象描述 |
|---|---|
| 负载分配容差 | 容许单核与平均负载偏离的倍数 |
| pingpong 预加载深度 | 决定双缓冲预取拍数 |
| K 维步长 / M 维步长 | 内层循环步进粒度 |

---

## 3. FA 计算流约束（架构无关）

### 3.1 数据复用模式

```
单核内层循环：
  Q_tile (固定，不流式)
    × K_tile (KV-stream，每轮换一片)        → MM1
    softmax 在线规约（rowmax/rowsum 状态跨轮累积）
    × V_tile (KV-stream，每轮换一片)        → MM2
    accumulate
```

→ Q 占的 L1/L0A 是常驻；K/V 占的 L1/L0B 需要按 inner_loop 流式更新。

### 3.2 在线 softmax 状态

每个 q_tile 的 rowmax / rowsum 跨整个 KV 维度累积，**不能跨 inner_loop 重置**。

→ inner_loop 越大，每轮要做 rowmax 比较 / rowsum 累加 / 历史 rescale，**scalar 开销随 inner_loop 线性增长**。

### 3.3 跨核规约的必要性

当 `B × N_kv × inner_split_count` 不足以填满 `aic_num` 时，单 (B, N) 内 KV 维度可被切到多核，最后规约合并（FlashDecode / SplitKV）。

→ 启用规约的**必要条件**：kernel 必须有规约入口、`S_q == 1`（一般）、规约任务数 ≤ 分核数组上限。

### 3.4 kernel 内同步代价

跨 pipe（MTE2 ↔ Cube ↔ Vector）需事件同步，单次同步开销有限但累积。inner_loop 大到一定程度后同步开销超过单轮 MTE2/Cube 实工作量，重叠收益归零。

---

## 4. 调度原则

> 以下描述 split / block / pingpong 三档的**调优目标和依赖关系**（为什么这样调）。
> 具体的执行步骤和 kernel 验证方法见 [tiling-flow.md Step A-F](tiling-flow.md#1-流程总览)。

### 4.1 split 档（多核切分）

**目标**：让 `B × N_kv × KV_reduction_num ≈ aic_num`，每核任务量方差尽量小。

**执行者可改的 host 算法**：
- 重写**核间分配算法**（§2.1）
- 调**负载估算公式**系数偏向（§2.2）
- 调**负载分配容差**常量（§2.3）
- 改**规约启用判据**让更多场景启用（前提：kernel 支持）

### 4.2 block 档（单核分块）

**目标**：让单核的 Q-tile / KV-tile 分块取值合理，inner_loop 不至于过小（buffer 浪费）也不至于过大（scalar 累积）。

**执行者可改的 host 算法**：
- 重写**单核 KV 分块公式**让块大小按 shape 自适应而非固定档
- 重写**单核 Q 分块公式**让档表更密
- 调对齐粒度常量

### 4.3 pingpong 档（缓冲与流水）

**目标**：让 BUFCNT ≥ 2，使 MTE2 与 Cube 能并行。

**执行者可改的 host 算法**：
- 调**pingpong 预加载深度**常量（如果 kernel 实际读这个值）
- 改 workspace 切片数（间接控制双缓冲可行性）

---

## 5. 硬约束 vs 软信号

| 类别 | 处理 |
|---|---|
| L0A overflow（Q-tile 一次性放不下且 kernel 无 step_M） | **硬** |
| L0C overflow（累加器无法步进） | **硬** |
| PA 对齐违反 | **硬** |
| `reduction_enabled` 但 S_q ≠ 1 | **硬** |
| `reduction_head_num > max_core_array_len` | **硬** |
| L0B / L1 / UB over-budget | **软**——若 kernel 有 stepK / 内分块则可吸收 |

---

## 6. 反模式

| 反模式 | 症状 |
|---|---|
| 把 kernel 的 `if-else` 阈值当作"唯一抓手" | 漏掉 host 算法 / 公式 / 常量等大量可改区域 |
| 不读 kernel 直接按 host tiling + 经验档表给推荐 | patch 落地后 kernel 行为意外变化 |
| 假设所有 FA 算子用同一套档表 | 不同算子 BUFCNT 触发条件完全不同 |
| 把 inner_loop 经验数字写死 | 不同 kernel 实现下范围差几倍 |
| 切分维写死未覆盖某维退化 | 核间负载方差 > 30% |
| 打开 dbuf 但 inner_loop=1 | buffer 无效 |

---

## 7. 调优顺序

> 调优顺序的原因见下。执行时按此顺序对应 tiling-flow.md 的 Step F→G→H。

**先读 kernel 求证 → 再 split → 再 block → 最后 pingpong**：

0. **读 kernel** 求证 tiling 字段在 kernel 侧的实际消费方式、合理取值范围
1. split 决定每核拿多大任务，是 block 可行空间的上界
2. block 决定单次资源占用，是 pingpong 可行性的上界
3. pingpong 只在前两档稳定后才有意义

---

## 8. 索引

| 文档 | 内容 |
|------|------|
| [tiling-flow.md](tiling-flow.md) | FA Tiling 优化工作流 SOP（Step A-I） |
| [tiling-fields.md](tiling-fields.md) | FA TilingData 字段分类与语义 |
| [script/run_benchmark.py](script/run_benchmark.py) | NPU wall-clock 基准测试脚本 |
| [script/compare_runs.py](script/compare_runs.py) | Welch t-test + 三档 verdict 对比脚本 |
