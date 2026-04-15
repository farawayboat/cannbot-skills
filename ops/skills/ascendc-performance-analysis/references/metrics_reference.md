# 指标参考手册

AscendC 算子性能分析中涉及的流水线单元、性能指标、硬件规格及工具使用参考。

---

## 1. 流水线单元

### 1.1 计算单元

| 单元 | 全称 | 功能描述 | 数据来源 |
|------|------|---------|---------|
| **Cube** | 矩阵计算单元 | 执行矩阵乘法，以 fp16 为例每次可完成 16×16 矩阵乘法 | L0A × L0B → L0C |
| **Vector** | 向量计算单元 | 执行 SIMD 向量运算，支持多次迭代和带间隔向量运算 | UB → 计算 → UB |
| **Scalar** | 标量计算单元 | 流程控制、分支判断、地址/参数计算，相当于核内小 CPU | GM(ICache/DCache) |

**关键特性**：
- Scalar 承担指令发射功能，是核内的调度单元
- 实际应用中应尽量减少 Scalar 计算（如 if/else 分支和变量运算）
- Cube float 算力仅为 half 算力的 1/4

### 1.2 搬运单元

| 单元 | 全称 | 搬运路径 | 适用场景 |
|------|------|---------|---------|
| **MTE1** | Move To Engine 1 | L1 → L0A/L0B, L1 → BT Buffer | Cube 数据加载 |
| **MTE2** | Move To Engine 2 | GM → {L1, L0A/B, UB} | 数据加载（主搬运通道） |
| **MTE3** | Move To Engine 3 | UB → GM | 结果写回 |
| **FixPipe** | 随路处理单元 | L0C → {GM, L1}, L1 → FP Buffer | 量化/激活/格式转换 |

**搬运注意事项**：
- MTE2/MTE3 同时访问 GM 时共享带宽，总耗时 = (MTE2 搬运量 + MTE3 搬运量) / GM 带宽
- MTE1 和 MMAD 指令队列深度仅 32，容易满导致流水断流
- 基于 Cache Line 大小搬运时性能更优

### 1.3 辅助单元

| 单元 | PID (trace) | 功能描述 |
|------|------------|---------|
| SCALARLDST | 2 | Scalar 内存访问（TilingData、控制变量读写） |
| PUSHQ | 10 | 队列管理（内部调度） |
| FLOWCTRL | 15 | 指令分发和流水线控制 |
| RVECSU | — | 向量辅助单元（设置/控制） |
| RVECEX | — | 向量执行单元 |
| RVECLD | — | 向量加载单元 |
| RVECST | — | 向量存储单元 |
| FC | — | 流控制辅助 |
| FIXP | — | 随路处理辅助 |

### 1.4 Chrome Trace JSON 中的 PID 映射

cannsim 和 msprof 输出的 `trace_core*.json` / `trace.json` 使用 Chrome Trace 格式：

| PID | 单元名 | 说明 |
|-----|-------|------|
| 1 | SCALAR | 标量运算 |
| 2 | SCALARLDST | 标量内存访问 |
| 3 | MTE1 | L1 → L0A/L0B |
| 4 | MTE2 | GM → UB/L1 |
| 5 | VECTOR | 向量运算 |
| 6 | CUBE | 矩阵运算 |
| 7 | MTE3 | UB → GM |
| 10 | PUSHQ | 队列管理 |
| 15 | FLOWCTRL | 流水控制 |

**注意**：PID 与单元名的映射从 trace 文件中的元数据事件 (`ph=="M"`, `name=="process_name"`) 中动态提取，不同版本可能有差异。`perf_analyze.py` 已实现自动解析。

---

## 2. 典型数据流

### 2.1 Vector 算子（Elementwise / 激活函数）

```
GM ──MTE2──→ UB ──Vector──→ UB ──MTE3──→ GM
```

关注指标：VEC 耗时、MTE2 耗时、MTE3 耗时

### 2.2 Cube 算子（MatMul / Conv）

```
GM ──MTE2──→ L1 ──MTE1──→ L0A ─┐
                                 ├─ Cube ──→ L0C ──FixPipe──→ GM/L1
GM ──MTE2──→ L1 ──MTE1──→ L0B ─┘
```

关注指标：Cube 耗时、MTE2 耗时、MTE1 耗时、FixPipe 耗时

### 2.3 混合算子（MatMul + 后处理）

```
Cube 输出 ──→ L0C ──FixPipe──→ UB ──Vector──→ UB ──MTE3──→ GM
```

关注指标：Cube 与 Vector 之间的并行度（CV 重叠比例）

### 2.4 指令流处理机制

指令从 GM 通过总线加载到 ICache 后，按类型分发：
- **Scalar 指令**：直接由 Scalar 单元执行
- **其他指令**：被 Scalar 调度到独立的指令序列（Vector/Cube/MTE1/MTE2/MTE3），由对应执行单元执行

**关键原则**：
- 同一指令序列内按顺序执行
- 不同指令序列间可以并行执行（这是 DoubleBuffer 等优化的基础）
- 并行执行时通过 SetFlag/WaitFlag 或 PipeBarrier 控制同步

---

## 3. 硬件规格速查

### 3.1 存储层次（每核）

| 存储单元 | 910B1/B2 | 910B3 | 950 | 310P3 | 用途 |
|---------|----------|-------|-----|-------|------|
| **UB** | 192 KB | 192 KB | 248 KB | 256 KB | Vector 输入/输出缓冲 |
| **L1 Buffer** | 512 KB | 512 KB | 512 KB | 1 MB | 矩阵数据缓存/中转 |
| **L0A Buffer** | 64 KB | 64 KB | 64 KB | 64 KB | Cube 左矩阵 |
| **L0B Buffer** | 64 KB | 64 KB | 64 KB | 64 KB | Cube 右矩阵 |
| **L0C Buffer** | 128 KB | 128 KB | 256 KB | 256 KB | Cube 输出/累加 |
| **L2 Cache** | 32 MB | 32 MB | 128 MB | 16 MB | GM 缓存（全芯片共享） |
| **BT Buffer** | 1 KB | 1 KB | 1 KB | 1 KB | 矩阵 Bias |
| **FP Buffer** | — | — | — | — | 量化参数 |

### 3.2 核数

| 芯片 | AIC (Cube核) | AIV (Vector核) | AIC:AIV | 工作模式 |
|------|-------------|---------------|---------|---------|
| 910B1/B2 | 24 | 48 | 1:2 | 分离模式 |
| 910B3 | 20 | 40 | 1:2 | 分离模式 |
| **950** | **32** | **64** | **1:2** | **分离模式** |
| 310P3 | 8 | 7 | ~1:1 | 耦合模式 |
| Atlas 推理系列 | — | — | 同核 | 耦合模式 |

**工作模式说明**：
- **分离模式**（Atlas A2/A3）：Cube 核和 Vector 核分离部署，各有独立 Scalar 单元，可独立加载代码
- **耦合模式**（Atlas 推理系列、310P3）：Cube 和 Vector 共享同一个 Scalar 单元

### 3.3 对齐要求

| 存储单元 | 对齐要求 | 备注 |
|---------|---------|------|
| UB (Unified Buffer) | **32B** | ONE_BLK_SIZE = 32，DataBlock 对齐 |
| L1 Buffer | **32B** | 标准 |
| L0A / L0B Buffer | **512B** | 分形格式（Fractal）对齐 |
| L0C Buffer | **64B** | 分形格式对齐 |
| BT Buffer | **64B** | |
| FP Buffer | **128B** | |
| GM 搬运（最优） | **512B** | ≥16KB 数据量时可达峰值带宽 |

### 3.4 推荐数据排布格式

| 存储单元 | 推荐格式 | 说明 |
|---------|---------|------|
| L0A Buffer | FRACTAL_ZZ | 左矩阵 |
| L0B Buffer | FRACTAL_ZN | 右矩阵 |
| L0C Buffer | FRACTAL_NZ | 输出矩阵 |
| L1 Buffer | FRACTAL_NZ | 搬运到 L0A/L0B 时格式转换开销最低 |
| UB | 无特殊要求 | |

### 3.5 UB Bank 结构（910B/950/A2/A3）

```
总 bank 数:       48
bank group:       16 组（每组 3 个 bank）
单 bank 大小:     128 行 × 32B = 4KB
每周期访问:       每个 bank group 1 行（32B）
```

多操作同时访问同一 bank / bank group 时会产生 bank 冲突（读写、写写、读读），导致访问排队。

### 3.6 缓存结构

| 缓存 | 大小 | 加载单位 | 说明 |
|------|------|---------|------|
| ICache | 16K / 32K | 2KB | 代码段缓存，Kernel 过大会频繁加载 |
| DCache | 16K / 32K | 64B (Cache Line) | 数据段缓存（TilingData 等） |
| L2 Cache | 见 3.1 | 128B / 256B / 512B (Cache Line) | 全芯片共享，缓存 GM 数据 |

**ICache 约束**：ICache 硬件规格限制 32KB。如果 Kernel 代码过大，可通过拆分 TilingKey 或使用模板函数减小代码段。

---

## 4. 指标解读

### 4.1 单单元利用率解读

| 利用率 | 解读 |
|-------|------|
| **>80%** | 该单元是明确瓶颈，优化此单元收益最大 |
| **50–80%** | 显著贡献者，优化有收益 |
| **10–50%** | 次要贡献者 |
| **<10%** | 基本空闲 |

### 4.2 多单元模式诊断

| 模式 | 诊断 | 优化方向 |
|------|------|---------|
| 一个单元 >70%，其余 <20% | 清晰瓶颈 | 集中优化主导单元 |
| 多个单元 30–50% | 流水线气泡 | 改善调度，使能 DoubleBuffer |
| SCALAR >30% | 标量控制开销大 | 缩减 TilingData，TPipe 外置 |
| MTE2 + MTE3 均高 | 搬运受限 | 增大 tile，改善对齐 |
| VEC 高 + MTE2 低 | 计算受限 | UB 融合，低延迟指令 |
| CUBE 高 + MTE1 低 | 矩阵计算受限 | 优化 tile 维度，L0 复用 |
| FixPipe 极高 | 随路处理受限 | 检查地址 512B 对齐 |

### 4.3 特殊指标

| 指标 | 含义 |
|------|------|
| ICACHELOAD 频繁 | Kernel 代码超出 ICache 容量（32KB），需简化或拆分 |
| FLOWCTRL 高 | 控制流复杂或同步点过多 |
| PUSHQ 活动多 | 队列管理开销大，可能 Buffer 配置不当 |
| MTE1 队列满 | L1→L0 指令队列深度 32 已满，考虑使用 Load3D |

### 4.4 核间负载均衡判断

通过 Profiling 数据中各核的耗时对比：
- 最大值与最小值差距 >10% → 负载不均衡
- 需要调整 Tiling 策略，按基本块总数均分

---

## 5. 理论性能计算

### 5.1 搬运理论耗时

```
搬运耗时 = 数据量 (Byte) / 理论带宽 (Byte/s)
```

**示例**：float 4096×4096 矩阵，GM 峰值带宽 1.8TB/s
```
数据量   = 4096 × 4096 × 4 = 64 MB
理论耗时 = 64 MB / 1.8 TB/s = 35.6 μs
```

**注意**：
- MTE2/MTE3 同时工作时共享带宽：总耗时 = (MTE2 数据量 + MTE3 数据量) / GM 带宽
- 小数据块搬运时实际带宽远低于理论峰值（≥16KB 时才接近峰值）
- 不同芯片理论带宽不同

### 5.2 计算理论耗时

```
计算耗时 = 数据量 (Element) / 理论算力 (Element/s)
```

**示例**：32K 个 float 元素的单指令 Vector 计算，理论峰值算力 11.06 TOPS
```
理论耗时 = 32K / 11.06 TOPS = 0.003 μs
```

### 5.3 Roofline 模型判断

```
算术强度 = 浮点运算次数 / 传输字节数   (Ops/Byte)

若 算术强度 < 平衡点 → 访存受限（Memory Bound）
若 算术强度 > 平衡点 → 计算受限（Compute Bound）
```

**平衡点** = 理论峰值算力 / 理论峰值带宽

### 5.4 性能目标评估

1. 计算各流水的理论耗时
2. 比较实际耗时与理论值
3. 若实际接近理论 → 该流水已达上限，应通过流水并行隐藏
4. 若实际远大于理论 → 有优化空间，按对应类别优化

---

## 6. msProf 工具使用

### 6.1 上板模式（msprof op）

```bash
# 基本采集
msprof op --output=$HOME/output ./my_op_binary

# 指定采集指标
msprof op --aic-metrics=Default,Roofline --output=./prof ./my_op

# 指定算子名称和数量
msprof op --kernel-name="add|mul" --launch-count=5 --output=./prof ./app

# 预热（避免降频影响）
msprof op --warm-up=10 --output=./prof ./my_op
```

### 6.2 仿真模式（msprof op simulator）

```bash
# 基本仿真调优
msprof op simulator --soc-version=Ascend950 --output=./prof ./my_op

# 生成指令流水图（需 -g 编译选项）
msprof op simulator --soc-version=Ascend950 \
    --aic-metrics=TimelineDetail --output=./prof ./my_op

# 指定超时时间（分钟）
msprof op simulator --soc-version=Ascend950 \
    --timeout=5 --output=./prof ./my_op

# 指定核 ID（多核场景只解析部分核）
msprof op simulator --soc-version=Ascend950 \
    --core-id="0|31" --aic-metrics=TimelineDetail ./my_op

# 内存通路吞吐率波形图
msprof op simulator --soc-version=Ascend950 \
    --aic-metrics=PMSampling --output=./prof ./my_op
```

### 6.3 可采集的性能指标（--aic-metrics）

| 指标名 | 说明 | 默认采集 |
|-------|------|---------|
| **Default** | 包含下方所有默认项 | 是 |
| ArithmeticUtilization | Cube/Vector 指令 cycle 占比 | 是 |
| L2Cache | L2 Cache 命中率 | 是 |
| Memory | 内存吞吐数据 | 是 |
| MemoryL0 | L0 级内存数据 | 是 |
| MemoryUB | UB 级内存数据 | 是 |
| PipeUtilization | 各流水线单元耗时占比 | 是 |
| ResourceConflictRatio | 同步事件指令细节 | 是 |
| **Roofline** | Roofline 瓶颈分析图 | 否 |
| **TimelineDetail** | 指令流水图 + 代码热点图 | 否 |
| **KernelScale** | 指定代码段范围采集 | 否 |
| **Occupancy** | 核间负载分析图 | 否 |
| **MemoryDetail** | L2 Cache 详细数据 + 活跃带宽 | 否 |
| **Source** | 算子代码热点图 | 否 |
| **PMSampling** | 内存通路吞吐率波形图 | 否 |
| **BasicInfo** | 算子基础信息 | 否 |

### 6.4 输出文件说明

#### CSV 性能数据文件

| 文件名 | 内容 | 关键字段 |
|-------|------|---------|
| `ArithmeticUtilization.csv` | Cube/Vector 指令 cycle 占比 | `aic_cube_ratio`, `aiv_vec_ratio`, `aic_cube_fops`, `aiv_vec_fops` |
| `PipeUtilization.csv` | 各流水线耗时占比 | `aiv_mte2_time`, `aiv_mte3_time`, `aiv_vec_ratio`, `aic_mte2_ratio` |
| `L2Cache.csv` | L2 Cache 命中率 | `hit_rate` |
| `Memory.csv` | 各通路搬运数据量 | `gm_to_ub`, `ub_to_gm` |
| `OpBasicInfo.csv` | 算子基础信息 | `block_dim`, `task_duration` |

#### PipeUtilization.csv 关键字段（Atlas A2/A3）

| 字段 | 含义 |
|------|------|
| `aic_time(us)` | 每个 AIC 核执行时间 |
| `aic_total_cycles` | 每个 AIC 核执行 cycle 总数 |
| `aiv_time(us)` | 每个 AIV 核执行时间 |
| `aiv_total_cycles` | 每个 AIV 核执行 cycle 总数 |
| `aic_cube_ratio` | Cube 指令 cycle 占比 |
| `aic_mte2_ratio` | AIC 上 MTE2 占比 |
| `aiv_vec_ratio` | Vector 指令 cycle 占比 |
| `aiv_mte2_time(us)` | AIV 上 MTE2 耗时 |
| `aiv_mte3_time(us)` | AIV 上 MTE3 耗时 |
| `aic_fixpipe_ratio` | FixPipe 占比 |

#### 可视化工具

| 工具 | 输入文件 | 可视化内容 |
|------|---------|-----------|
| **Chrome Tracing** | `trace.json` | 指令流水图 + 同步连线 |
| **MindStudio Insight** | `visualize_data.bin` | 热力图、Roofline、流水图、代码热点 |

### 6.5 Chrome Trace 查看方法

1. 在 Chrome 浏览器中打开 `chrome://tracing`
2. 将 `trace.json` 文件拖入空白区域
3. 快捷键：W（放大）、S（缩小）、A（左移）、D（右移）

**流水图关键字段**：
| 字段 | 含义 |
|------|------|
| VECTOR | 向量运算单元 |
| SCALAR | 标量运算单元 |
| Cube | 矩阵乘运算单元 |
| MTE1 | L1 → L0A/L0B 搬运 |
| MTE2 | GM → UB/L1 搬运 |
| MTE3 | UB → GM 搬运 |

### 6.6 代码段精确采集

使用 `TRACE_START` / `TRACE_STOP` 标记只采集关注的代码段：

```cpp
// 编译时需添加 -DASCENDC_TRACE_ON
TRACE_START();
// 关注的计算代码
Compute();
TRACE_STOP();
```

---

## 7. 硬件约束速查表

| 分类 | 约束描述 | 解决方案 |
|------|---------|---------|
| UB 对齐 | 32B 对齐 | 使用非对齐搬运接口或冗余数据技巧 |
| UB Bank 冲突 | 同 bank/group 并发访问排队 | 错开地址，添加 padding |
| GM 同地址访问 | 512B 范围内多核串行化，性能降 10–20% | 错峰访问或改变切分方向 |
| GM 搬运效率 | 单次 <16KB 带宽利用率低 | 使用 DataCopyParams 批量搬运 |
| GM 对齐 | 非 512B 对齐带宽降 30% | Tiling 保证内轴对齐 |
| MTE1/MMAD 队列 | 深度仅 32，容易满 | 使用 Load3D 替代 Load2D |
| ICache | 32KB 限制 | 拆分 TilingKey 或使用模板函数 |
| DCache | 32KB 限制 | — |
| Scalar 写 GM | DCache 与 GM 不保证一致性 | 使用 `DataCacheCleanAndInvalid` |
| L0C | 128KB (910B) / 256KB (950) | — |
| BT Buffer | 1KB，64B 对齐 | — |
| Cube float 算力 | half 算力的 1/4 | — |
| Cube 随路量化 | 不支持 int32→bf16 | AIV 做两步转换或 AIC 做 float→bf16 |
| DataCopy GM→L1 | srcStride 不超过 65535 DataBlock | 超出时拆成多条指令 |
| 搬运拆分 | 按 128B/256B/512B 拆分，非对齐向上取整 | 搬运内轴 512B 对齐最优 |

---

## 8. 同步控制参考

### 8.1 核内同步

| 机制 | 说明 |
|------|------|
| **PipeBarrier** | 保证前序指令所有数据读写完成后，后序指令才执行 |
| **SetFlag / WaitFlag** | 两个指令序列间的"锁"机制 |
| **EventID** | 通过 AllocEventID/FetchEventID 获取，用完立即 ReleaseEventID |

**注意**：
- SetFlag/WaitFlag 必须成对使用，模板参数和事件 ID 完全一致
- 不允许连续设置同一个 EventID
- 不建议手动插入 TEventID 6 和 7（系统预留）

### 8.2 核间同步（Atlas A2/A3）

| 模式 | 说明 |
|------|------|
| 模式 0 | 所有 AIC 核间同步 / 所有 AIV 核间同步 |
| 模式 1 | AI Core 内部 AIV 核间同步 |
| 模式 2 | AI Core 内部 AIC 与 AIV 之间同步 |

**注意**：
- `CrossCoreSetFlag` / `CrossCoreWaitFlag` 必须成对使用
- 同一 flagId 计数器最多设置 15 次
- 不建议与 Matmul 高阶 API 同时使用
