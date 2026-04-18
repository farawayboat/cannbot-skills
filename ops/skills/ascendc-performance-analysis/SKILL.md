---
name: ascendc-performance-analysis
description: "Analyze AscendC operator performance by parsing profiling tool output (msprof or cannsim), identifying pipeline bottlenecks, and providing optimization suggestions. Use when users ask for 性能分析, 算子调优, pipeline analysis, msprof/cannsim trace analysis, or bottleneck diagnosis. Triggers on: 性能分析, 算子调优, 流水线分析, msprof分析, cannsim分析, 瓶颈分析, msprof trace, cannsim trace, PipeUtilization, pipeline bottleneck."
---

# 算子性能分析

解析 profiling 工具输出，定位算子性能瓶颈，并提供优化建议。

根据目标平台自动选择分析工具：

| 平台 | 分析工具 | Trace 输出 |
|------|---------|-----------|
| **ascend910b (A3)** | msprof op simulator | CSV 性能数据 + `trace.json` |
| **ascend950 (A5)** | cannsim | `trace_core*.json` (Chrome Trace) |

## 环境探查

收到分析请求后，自动探查环境确定目标平台，不要询问用户。

```bash
# 确认可用工具
which msprof 2>/dev/null && echo "msprof available"
which cannsim 2>/dev/null && echo "cannsim available"
# 确认算子支持的平台
grep -r "AddConfig" <op_dir>/op_host/*_def.cpp 2>/dev/null | grep -iE "910|950"
```

根据探查结果选择对应的工具和流程。

---

## 工作流

### 流程 A：msprof 分析（ascend910b）

1. 运行 msprof 仿真（见"msprof 仿真调用"）
2. 分析 msprof 输出的 CSV 性能数据（详见"msprof CSV 指标解读"）
3. 根据 PipeUtilization 数据确定瓶颈类型
4. 查阅 `references/optimization_strategies.md` 对应章节

### 流程 B：cannsim 分析（ascend950）

1. 运行 cannsim 仿真（见"cannsim 仿真调用"）
2. 生成性能报告：
   ```bash
   python3 scripts/perf_analyze.py <cannsim_output_dir>
   ```
3. 读取生成的 `perf_report.md` 查看分析结果
4. 根据耗时占比表确定瓶颈类型（见"Trace 指令级分析"）
5. 查阅 `references/optimization_strategies.md` 对应章节

### 流程 C：流水图可视化

**msprof（ascend910b）**：运行 msprof 仿真时添加 `--aic-metrics=TimelineDetail`，输出 `trace.json`，使用 Chrome Tracing（`chrome://tracing`）查看。

**cannsim（ascend950）**：生成 ASCII 时间轴：
```bash
python3 scripts/perf_timeline.py \
    <cannsim_output_dir> [-w WIDTH] [-c CORE] [--top N]
```
参数：`-w` 图表宽度（默认 60，建议 100–120）、`-c` 核编号（默认 0）、`--top N` 显示前 N 个单元（默认 7）

Chrome Tracing 快捷键：W（放大）、S（缩小）、A（左移）、D（右移）

解读流水图模式 — 详见 `references/analysis_patterns.md`

---

## msprof 仿真调用

### 分步执行

```bash
# 1. 环境设置（路径根据实际安装位置调整）
source $CANN/set_env.sh

# 2. 编译（确保 _def.cpp 含 AddConfig("ascend910b", ...)）
cd <repo_path>
bash build.sh --pkg --soc=ascend910b --ops=<op_name> --vendor_name=custom -j16

# 3. 安装
./build_out/*.run --install-path=$CANN

# 4. 编译测试二进制
bash build.sh --run_example <op_name> eager cust --vendor_name=custom

# 5. msprof 仿真
cd build
msprof op simulator --soc-version=Ascend910B \
    --aic-metrics=PipeUtilization,ArithmeticUtilization,Memory \
    --output=./msprof_output ./test_aclnn_<op_name>
```

### 常用参数

| 参数 | 说明 | 示例 |
|------|------|------|
| `--soc-version` | 目标芯片（必填） | `Ascend910B` |
| `--aic-metrics` | 采集指标，逗号分隔 | `PipeUtilization,ArithmeticUtilization,Memory` |
| `--output` | 输出目录 | `./msprof_output` |
| `--timeout` | 超时时间（分钟） | `5` |

---

## cannsim 仿真调用

### 分步执行

```bash
# 1. 环境设置（路径根据实际安装位置调整）
source $CANN/set_env.sh

# 2. 编译（确保 _def.cpp 含 AddConfig("ascend950", ...)）
cd <repo_path>
bash build.sh --pkg --soc=ascend950 --ops=<op_name> --vendor_name=custom -j16

# 3. 安装
./build_out/*.run --install-path=$CANN

# 4. 编译测试二进制
bash build.sh --run_example <op_name> eager cust --vendor_name=custom

# 5. 仿真（约 30–90 秒）
cd build
cannsim record ./test_aclnn_<op_name> -s Ascend950 --gen-report
```

仿真输出 `cannsim_*/report/trace_core0.json` 可在 Chrome Tracing 中查看。

---

## msprof CSV 指标解读

msprof 输出 CSV 文件，直接提供流水线占比数据，无需手动解析 trace。

### PipeUtilization.csv 关键字段

| 字段 | 含义 | VEC Bound 时典型值 |
|------|------|-------------------|
| `aiv_vec_ratio` | Vector 指令 cycle 占比 | **>50%**（主导） |
| `aiv_mte2_time(us)` | AIV 上 MTE2 搬入耗时 | 相对低 |
| `aiv_mte3_time(us)` | AIV 上 MTE3 搬出耗时 | 相对低 |
| `aiv_time(us)` | 每个 AIV 核总执行时间 | 用于核间对比 |
| `aiv_total_cycles` | 每个 AIV 核总 cycle 数 | 用于计算理论利用率 |
| `aic_cube_ratio` | Cube 指令 cycle 占比 | VEC 算子应接近 0 |
| `aic_mte2_ratio` | AIC 上 MTE2 占比 | Cube 场景关注 |
| `aic_fixpipe_ratio` | FixPipe 占比 | 异常高说明地址未对齐 |

### ArithmeticUtilization.csv 关键字段

| 字段 | 含义 | 用途 |
|------|------|------|
| `aiv_vec_ratio` | VEC 指令 cycle 占比 | 与 PipeUtilization 交叉验证 |
| `aiv_vec_fops` | VEC 浮点操作总数 | 计算实际算力利用率 |
| `aic_cube_ratio` | Cube 指令 cycle 占比 | Cube 算子关注 |
| `aic_cube_fops` | Cube 浮点操作总数 | 计算 Cube 利用率 |

### Memory.csv 关键字段

| 字段 | 含义 | 用途 |
|------|------|------|
| `gm_to_ub` | GM->UB 搬运量（Byte） | 验证搬运效率 |
| `ub_to_gm` | UB->GM 搬运量（Byte） | 验证搬运效率 |
| `gm_to_l1` | GM->L1 搬运量（Byte） | Cube 场景关注 |

### 核间对比分析

对比各核的 `aiv_time(us)` 或 `aiv_total_cycles`：
- 差异 <10% -> 负载均衡
- 差异 >10% -> 负载不均衡，需检查 Tiling 策略
- 差异 >30% -> 严重不均衡，首先优化分核

---

## Trace 指令级分析

### Chrome Trace JSON 解读

cannsim 输出 `cannsim_*/report/trace_core*.json`，msprof 输出 `trace.json`，格式均为 Chrome Trace Event Format。每条事件结构：

```json
{"ph":"X", "pid":5, "name":"vec_add", "ts":1000, "dur":50, "tid":0}
```

| 字段 | 含义 |
|------|------|
| `ph` | 事件类型。`"X"` = 完成事件（有起止时间），`"M"` = 元数据（进程/线程命名） |
| `pid` | 流水线单元 ID（见下方映射表） |
| `name` | 指令名称（如 `vec_add`, `vec_mul`, `vcvt_f2f`, `data_copy` 等） |
| `ts` | 起始时间（微秒） |
| `dur` | 持续时间（微秒） |
| `tid` | 线程 ID（通常为 0） |

**PID → 流水线单元映射**：

| PID | 单元名 | 说明 |
|-----|-------|------|
| 1 | SCALAR | 标量运算（流程控制、地址计算） |
| 2 | SCALARLDST | 标量内存访问（读 TilingData 等） |
| 3 | MTE1 | L1 → L0A/L0B 搬运 |
| 4 | MTE2 | GM → UB/L1 搬运（主输入通道） |
| 5 | VECTOR | 向量运算 |
| 6 | CUBE | 矩阵运算 |
| 7 | MTE3 | UB → GM 搬运（主输出通道） |
| 10 | PUSHQ | 队列管理 |
| 15 | FLOWCTRL | 流水控制 |

**注意**：PID 映射从 trace 中 `ph=="M"` 且 `name=="process_name"` 的元数据事件中动态提取，不同 CANN 版本可能有差异。

**提取流水线占比的方法**：

```python
import json

with open("trace_core0.json") as f:
    events = json.load(f)

# 按 pid 分组，统计每个流水线单元的总 dur
pipe_dur = {}
for ev in events:
    if ev.get("ph") == "X":
        pid = ev["pid"]
        pipe_dur[pid] = pipe_dur.get(pid, 0) + ev["dur"]

total = sum(pipe_dur.values())
for pid, dur in sorted(pipe_dur.items(), key=lambda x: -x[1]):
    print(f"PID {pid:2d}: {dur:10.1f} us  ({dur/total*100:5.1f}%)")
```

**提取 VEC 内部指令分布**（确认 VEC bound 后的深入分析）：

```python
# 只看 pid=5 (VECTOR) 的事件，按 name 分类
vec_events = [ev for ev in events if ev.get("ph") == "X" and ev["pid"] == 5]
instr_dur = {}
for ev in vec_events:
    name = ev["name"]
    instr_dur[name] = instr_dur.get(name, 0) + ev["dur"]

vec_total = sum(instr_dur.values())
for name, dur in sorted(instr_dur.items(), key=lambda x: -x[1]):
    print(f"{name:20s}: {dur:10.1f} us  ({dur/vec_total*100:5.1f}%)")
```

**阶段划分分析**：

从 trace 中可以识别三个阶段：

| 阶段 | 判断方法 | 含义 |
|------|---------|------|
| **Setup** | 首条 VECTOR 事件之前的所有 SCALAR/SCALARLDST 活动 | 核启动 + TilingData 读取 + 地址初始化 |
| **Compute** | 第一条到最后一条 VECTOR 事件之间 | 实际计算阶段 |
| **Tail** | 最后一条 VECTOR 事件之后的 MTE3 活动 | 尾部数据写回 |

Setup 占总时间比例过高（>40%）说明数据规模太小或头开销大。

---

## Chrome Trace 流水图解读

**快速判断瓶颈**：在 `chrome://tracing` 中加载后，目视观察：

| 观察到的模式 | 瓶颈类型 |
|-------------|---------|
| VECTOR 行几乎全满，MTE2/MTE3 行大量空白 | **VEC bound** |
| MTE2 行几乎全满，VECTOR 行有大量等待间隙 | **MTE2 bound** |
| 所有行都有规律性空白间隙 | **流水线气泡**（同步开销） |
| 前段大量 SCALAR/SCALARLDST，VECTOR 很晚才开始 | **头开销大** |
| MTE2 和 VECTOR 交替出现 | **DoubleBuffer 生效** |
| MTE2 全部在前，VECTOR 全部在后 | **DoubleBuffer 未生效** |

**VEC bound 时的 trace 特征**：

```
Time: 0 ---------------------------------------- 100ms

SCALAR     |##............................| 5%
SCALARLDST |##............................| 4%
MTE2       |.##....##....##....##.........|15%
VECTOR     |..############################|65%  <- 主导
MTE3       |..........................####.|10%
```

特征：VECTOR 行持续活跃，MTE2 有明显空闲等待，说明搬运速度快于计算速度。

---

## 瓶颈分析

根据各流水线单元耗时占比，确定主要瓶颈类型，然后查阅 `references/optimization_strategies.md` 对应章节制定优化方案。

### 瓶颈速查表

| 瓶颈类型 | 判断依据 | 优先查阅策略 |
|---------|---------|------------|
| **MTE2 瓶颈** | MTE2 耗时占比最高 | S4：内存访问优化 - 单次搬运 >=16KB, 512B 对齐, 避免同地址访问 |
| **VEC 瓶颈** | VEC 耗时占比最高，MTE2 占比低 | S5：向量计算优化 - UB 融合, 减少 Cast, 融合指令, 低延迟归约 |
| **CUBE 瓶颈** | CUBE 耗时占比最高 | S6：矩阵计算优化 - L0C 累加, L1 数据复用 |
| **SCALAR 瓶颈** | SCALAR > 30% | S2：头尾开销优化 - 缩小 TilingData, TPipe 外置 |
| **搬运瓶颈** | MTE2 + MTE3 均高 | S4：增大 tile 尺寸, L2 CacheMode |
| **流水线气泡** | 多个单元均在 30-50%，无明显主导 | S3：流水编排优化 - DoubleBuffer, 异步 Iterate |
| **头开销大** | 首个 tile 前延迟高 | S2：减少核数, 缩小 TilingData |
| **核间不均衡** | 各核耗时差异 >10% | S1.1：核间负载均衡 |

章节编号（S）对应 `references/optimization_strategies.md`。

### VEC Bound 深入分析

VEC bound 是 elementwise / activation / reduction 类算子最常见的瓶颈类型。

**VEC bound 常见场景**：

| 场景 | 特征 | 原因 |
|------|------|------|
| **类型转换密集** | Cast 指令占 VEC 时间 >30% | fp16->fp32 计算->fp32->fp16 往返转换 |
| **多步 elementwise** | 多个串行 Vector 操作 | Add->Mul->Exp 等链式操作未融合 |
| **归约操作** | ReduceSum/Max 耗时高 | 树形归约或循环归约效率低 |
| **激活函数** | Exp/Log/Tanh 等超越函数 | 高延迟指令，无硬件加速 |

**VEC bound 分析步骤**：

1. **确认 VEC bound**：
   - msprof：查看 PipeUtilization，确认 `aiv_vec_ratio` 是耗时主导
   - cannsim：查看 trace 流水线占比，确认 VEC 是耗时主导
2. **分析 VEC 内部指令构成**（关键步骤）：
   - 从 Chrome Trace JSON 中提取 pid=5 (VECTOR) 的事件，按 `name` 字段分类统计 `dur`
   - 分类统计结果：
     - **Cast 类**（`vcvt_f2f`, `vcvt_f2s`, `vcvt_s2f`）-> 类型转换开销
     - **算术类**（`vec_add`, `vec_mul`, `vec_sub`）-> 基本计算
     - **超越函数类**（`vec_exp`, `vec_log`, `vec_rec`, `vec_rsqrt`）-> 高延迟指令
     - **归约类**（`vec_reduce_sum`, `vec_reduce_max`）-> reduction 开销
   - Cast 占比 >20% -> 类型转换密集场景
   - 超越函数占比 >30% -> 深度 VEC bound，优化空间有限
3. **检查 DoubleBuffer 是否生效**：
   - 在 Chrome Trace 中观察 MTE2 和 VECTOR 行的时间重叠
   - 交替 -> DB 生效
   - MTE2 全在前、VECTOR 全在后 -> DB 未生效（参考 `references/analysis_patterns.md`）
4. **检查 UB 融合**：
   - 在 trace 中观察两个 VECTOR 活跃段之间是否插入了 MTE3（写回）+ MTE2（读入）
   - 如果有 -> 中间结果经过了 GM，未融合
5. **量化瓶颈严重程度**：
   - `VEC 占比 50-65%` -> 轻度 VEC bound，DoubleBuffer + UB 融合有较大收益
   - `VEC 占比 65-80%` -> 中度 VEC bound，需要减少 Cast 或融合指令
   - `VEC 占比 >80%` -> 深度 VEC bound，VEC 本身已接近理论极限

VEC bound 确认后，查阅 `references/optimization_strategies.md` S5 了解优化方向。

---

## 关键约束

- msprof 支持 ascend910b（也可用于 ascend950）
- cannsim 仅支持 ascend950（arch35 指令集）
- 分析脚本需 Python 3.6+（仅标准库，无外部依赖）

## 参考资源

| 文件 | 内容 |
|------|------|
| `scripts/perf_analyze.py` | 解析 cannsim 仿真输出 -> 性能报告 |
| `scripts/perf_timeline.py` | 生成 ASCII 流水线时间轴 |
| `scripts/perf_compare.py` | 对比两次仿真结果 |
| `references/optimization_strategies.md` | 优化策略详解 |
| `references/metrics_reference.md` | 流水线单元定义、硬件规格、指标解读 |
| `references/analysis_patterns.md` | 流水图解读 |
