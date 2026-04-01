---
name: perf-tuning
description: Analyze AscendC operator performance and guide optimization. Use when analyzing cannsim/msprof simulation results, identifying performance bottlenecks, comparing before/after optimization runs, or seeking operator tuning strategies. Triggers on "性能分析", "性能调优", "performance", "bottleneck", "瓶颈", "优化", "perf-tuning", "调优前后对比", "pipeline utilization".
---

# 算子性能调优

解析仿真/Profiling 输出，定位 AscendC 算子性能瓶颈，并提供优化建议。

## 使用前交互协议

收到性能调优请求后，**第一步必须确认目标平台**。

### 1. 确认目标平台（必须）

用户未指定平台时，**必须使用 AskUserQuestion 询问**，不要默认假设：

```
AskUserQuestion(questions=[{
  "question": "请确认目标运行平台？",
  "header": "目标平台",
  "options": [
    {"label": "ascend950", "description": "使用 cannsim 仿真获取流水线 trace，无需物理硬件"},
    {"label": "ascend910b", "description": "使用 msprof 仿真获取性能数据（msprof op simulator）"}
  ],
  "multiSelect": false
}])
```

根据用户选择进入对应路径：

| 平台 | 仿真工具 | 工作流 |
|------|---------|-------|
| **ascend950** | cannsim | 流程 A / B / C |
| **ascend910b** | msprof op simulator | 流程 D / E / F |

### 2. 检查仿真工具环境

#### ascend950：检查 cannsim

```bash
source $ASCEND_HOME_PATH/set_env.sh 2>/dev/null; which cannsim
```

#### ascend910b：检查 msprof

```bash
source $ASCEND_HOME_PATH/set_env.sh 2>/dev/null; which msprof
```

工具不可用时提示用户：

> 仿真工具未安装或环境未配置。请确认：
> 1. CANN 工具包是否已安装？默认路径：`$ASCEND_HOME_PATH/` 或 `/home/developer/Ascend/cann-9.0.0/`
> 2. 是否已执行 `source <CANN_PATH>/set_env.sh`？
> 3. 如使用自定义安装路径，请告知具体路径。

### 3. 确认性能数据来源

| 用户状态 | ascend950 | ascend910b |
|---------|-----------|------------|
| 已有仿真输出 | 直接进入流程 A/B/C | 直接进入流程 D/E/F |
| 无性能数据 | 先运行 cannsim（见"cannsim 仿真调用"） | 先运行 msprof（见"msprof 仿真调用"） |

---

## 工作流

### ascend950 工作流（cannsim）

#### 数据规模选择指导

仿真数据规模直接影响分析结论的有效性。规模过小时头开销（Setup）占比过高，掩盖真实的计算/搬运瓶颈：

| 数据规模 | Setup 占比 | 分析有效性 | 适用场景 |
|---------|-----------|-----------|---------|
| < 1MB | >60% | **无效** — 头开销主导，无法判断计算/搬运瓶颈 | 仅用于功能验证 |
| 1–8MB | 30–60% | **部分有效** — 可初步判断瓶颈方向 | 快速预检 |
| **≥8MB** | <30% | **有效** — 计算/搬运阶段充分展开 | **推荐用于性能分析** |
| >64MB | <10% | 有效但 cannsim 可能 SEGV | 酌情减小或分片 |

**建议**：性能分析时选择 ≥8MB 的输入数据（如 fp16 算子 ≥4M 元素）。如果用户只提供小 shape，先用小 shape 做功能验证，再建议增大 shape 做性能分析。

#### 流程 A：性能分析

通过直接执行（camodel 仿真）产生 `log_ca/*.instr_log.dump` 指令 trace。

**数据来源**：直接执行后，`log_ca/` 目录下生成每核每 veccore 的指令 dump 文件：
```
log_ca/core0.veccore0.instr_log.dump
log_ca/core0.veccore1.instr_log.dump
log_ca/core1.veccore0.instr_log.dump
...
```

**dump 文件格式**（每行一条指令）：
```
<cycle>  <pipeline_unit>  <instruction>  [operands...]
```

**分析步骤**：

1. 编写解析脚本提取以下信息：
   - **每流水线单元指令数**：按 pipeline_unit 列（如 RVECEX, RVECLD, RVECST, RVECSU, SCALAR, MTE2, MTE3, FLOWCTRL）统计
   - **cycle 范围**：每核的 min/max cycle，计算 cycle span
   - **阶段划分**：Setup（首条 RVECEX 前）、Compute（RVECEX 活跃区间）、Tail（最后 MTE3 后）
   - **指令明细**：RVECEX 内部指令分布（RV_VCVT_F2F, RV_VMUL, RV_VCADD 等）

2. **regbase 特有分析要点**：
   - MTE2/MTE3 指令极少（仅搬 TilingData），不作为瓶颈判断依据
   - 关注 RVECEX（计算）、RVECSU（地址计算）、RVECLD/RVECST（寄存器搬运）三者占比
   - RV_VCVT_F2F（类型转换）占 RVECEX 比例高是 fp16 归约类算子的常见特征，但具体占比取决于实现方式（逐元素 Cast vs 批量 Cast）
   - RVECSU 呈周期性脉冲与 RVECEX 交替 → 正常的地址重算模式

3. 生成 ASCII 时间线和分析报告

4. 对照"瓶颈速查表 > regbase 范式"确定瓶颈类型

#### 流程 B：对比分析

1. 分别对调优前后代码运行 cannsim
2. 生成对比报告：
   ```bash
   python3 skills/ascendc-perf-tuning/scripts/perf_compare.py \
       <baseline_dir> <optimized_dir>
   ```
   输出 `perf_comparison.md`（写入当前目录）
3. Read 读取 `perf_comparison.md`，然后**将内容原样输出到对话中**（见"输出展示规范"）
4. 重点检查：总 cycle 是否下降、目标单元是否改善、是否出现瓶颈转移

#### 流程 C：流水图可视化

1. 运行 cannsim 仿真
2. 生成 ASCII 时间轴，**必须用 `-o` 写入文件**：
   ```bash
   python3 skills/ascendc-perf-tuning/scripts/perf_timeline.py \
       <cannsim_output_dir> [-w WIDTH] [-c CORE] [--top N] \
       -o <output_dir>/timeline.txt
   ```
   参数：`-w` 图表宽度（默认 60，建议 100–120）、`-c` 核编号（默认 0）、`--top N` 显示前 N 个单元（默认 7）
3. Read 读取 `timeline.txt`，然后**将内容原样输出到对话中**（见"输出展示规范"）
4. 解读流水图模式 — 详见 `references/analysis_patterns.md`

### ascend910b 工作流（msprof）

#### 流程 D：性能分析

1. 运行 msprof 仿真（见"msprof 仿真调用"）
2. 分析 msprof 输出的 CSV 性能数据：
   - **`PipeUtilization.csv`**：各流水线单元耗时占比（`aiv_vec_ratio`, `aiv_mte2_time`, `aiv_mte3_time` 等）
   - **`ArithmeticUtilization.csv`**：Cube/Vector 指令 cycle 占比（`aic_cube_ratio`, `aiv_vec_ratio`）
   - **`Memory.csv`**：各通路搬运数据量（`gm_to_ub`, `ub_to_gm`）
   - **`OpBasicInfo.csv`**：算子基础信息（`block_dim`, `task_duration`）
3. 根据 PipeUtilization 数据，对照下方"瓶颈速查表"确定瓶颈类型
4. 查阅 `references/optimization_strategies.md` 对应章节制定优化方案

**分析要点**：
- 使用 `aiv_*` 前缀字段分析 Vector 核，使用 `aic_*` 前缀字段分析 Cube 核
- 对比各核 `task_duration`，差异 >10% 说明核间负载不均衡
- 字段含义详见 `references/metrics_reference.md` § 6.4

#### 流程 E：对比分析

1. 分别对调优前后代码运行 msprof op simulator
2. 对比两次输出的 CSV 数据，生成对比表格：

   | 指标 | 调优前 | 调优后 | 变化 |
   |------|-------|-------|------|
   | 总耗时 (us) | — | — | —% |
   | VEC 占比 | — | — | — |
   | MTE2 占比 | — | — | — |
   | MTE3 占比 | — | — | — |

3. 重点检查：总耗时是否下降、目标单元是否改善、是否出现瓶颈转移

#### 流程 F：流水图可视化

1. 运行 msprof 仿真，需添加 `--aic-metrics=TimelineDetail`：
   ```bash
   msprof op simulator --soc-version=Ascend910B \
       --aic-metrics=TimelineDetail --output=./prof ./test_aclnn_<op_name>
   ```
2. 输出 `trace.json`，使用 Chrome Tracing（`chrome://tracing`）查看：
   - W（放大）、S（缩小）、A（左移）、D（右移）
3. 解读流水图模式 — 详见 `references/analysis_patterns.md`

---

## 瓶颈速查表

### membase 范式（ascend910b 传统 Pipeline）

| 瓶颈类型 | 判断依据 | 优先查阅策略 |
|---------|---------|------------|
| **MTE2 瓶颈** | MTE2 耗时占比最高 | § 4：内存访问优化 — 单次搬运 ≥16KB, 512B 对齐, 避免同地址访问 |
| **VEC 瓶颈** | VEC 耗时占比最高 | § 5：向量计算优化 — UB 融合, 减少 Cast, 低延迟指令 |
| **CUBE 瓶颈** | CUBE 耗时占比最高 | § 6：矩阵计算优化 — BT/FP Buffer, L0C 累加, L1 数据复用 |
| **流水线气泡** | 多个单元均在 30–50%，无明显主导 | § 3：流水编排优化 — DoubleBuffer, 异步 Iterate, CV 并行 |
| **头开销大** | 首个 tile 前延迟高 | § 2：头尾开销优化 — 减少核数, 缩小 TilingData, TPipe 外置 |
| **SCALAR 瓶颈** | SCALAR > 30% | § 2.4–2.5：缩小 TilingData 结构体, TPipe 声明在类外 |
| **搬运瓶颈** | MTE2 + MTE3 均高 | § 4：增大 tile 尺寸, L2 CacheMode, Buffer 共享 |
| **FIXPIPE 瓶颈** | FixPipe 耗时占比极高 | § 4.2：检查 workspace 地址是否 512B 对齐 |
| **核间不均衡** | 各核耗时差异 >10% | § 1.1：核间负载均衡，按基本块总数分核 |

### regbase 范式（ascend950 arch35 MicroAPI）

regbase 范式下流水线单元与 membase 不同。数据通过 RVECLD/RVECST 在 UB 与向量寄存器间搬运，MTE2/MTE3 几乎不用（仅搬 TilingData），因此瓶颈判断依据不同：

| 瓶颈类型 | 判断依据 | 优先查阅策略 |
|---------|---------|------------|
| **RVECEX 瓶颈（计算受限）** | RVECEX 指令数占比最高（>40%），Compute 阶段占总 cycle >60% | § 5：减少类型转换（批量 Cast 替代逐元素 Cast）、融合乘加（VMULA 替代 VMUL+VADD） |
| **RVECSU 瓶颈（地址受限）** | RVECSU 指令数占比 >20%，时间线上呈周期性脉冲与 RVECEX 交替 | 使用步长自增寄存器替代逐次 SADD 地址计算，减少 base+offset 重复计算 |
| **RVECLD/RVECST 瓶颈（寄存器搬运受限）** | RVECLD 或 RVECST 指令数占比 >25% | 增大每次加载的向量长度，减少搬运次数 |
| **头开销大** | Setup 阶段占比 >40%（数据量不足时常见） | 增大数据规模（≥8MB）以摊薄头开销；减少核数 |
| **核间不均衡（内存争用型）** | 各核指令数相同但 cycle 差异 >15% | 非 tiling 问题，是 DDR bank conflict / SLLC 争用。见下方"核间不均衡诊断" |

章节编号（§）对应 `references/optimization_strategies.md`。

### 核间不均衡诊断

核间 cycle 差异 >10% 时，先区分根因再选优化方向：

| 现象 | 根因 | 优化方向 |
|------|------|---------|
| 各核**指令数不同** + cycle 不同 | **Tiling 分配不均** | 调整 tiling 策略，按基本块总数均分（§ 1.1） |
| 各核**指令数相同** + cycle 不同 | **内存访问延迟不均**（DDR bank conflict / SLLC 争用 / 核物理位置差异） | ① 减少并发核数（如 32→16），降低带宽争抢 ② 交织分配行号使相邻核访问不同 DDR bank ③ 减少共享只读数据（如 gamma）的并发读取争用 |

**关键判断**：指令数相同意味着 tiling 分配本身是均衡的，不均衡来自硬件层面的内存访问延迟差异。此时调整 tiling 分配无效，应从减少内存争用入手。

## 性能分析四步法

1. **分析流水占比** — 通过 PipeUtilization 数据查看各流水线利用率，找到耗时最长的流水
2. **分析 Tiling 情况** — 检查是否用满所有核，是否存在核间负载不均衡
3. **分析仿真流水图** — 在 Chrome Trace 或 ASCII 流水图中查看是否存在断流
4. **检查头开销** — 对比空 Kernel 与实际 Kernel 的 TaskDuration，评估头开销占比

---

## cannsim 仿真调用

**适用平台**：仅 **ascend950**（arch35 指令集）。

### 一键运行（推荐）

```bash
bash skills/cannsim/scripts/cannsim_run.sh \
    --op <op_name> --repo <repo_path>
```

示例：
```bash
bash skills/cannsim/scripts/cannsim_run.sh \
    --op neg --repo {workspace_root}/ops-math
```

主要参数：`--op`（必填）、`--repo`（必填）、`--skip-build`、`--skip-install`、`--cores <ids>`。

### 手动分步执行

```bash
# 1. 环境设置
source $ASCEND_HOME_PATH/set_env.sh

# 2. 编译（确保 _def.cpp 含 AddConfig("ascend950", ...)）
cd <repo_path>
bash build.sh --pkg --soc=ascend950 --ops=<op_name> --vendor_name=custom -j16

# 3. 安装
./build_out/cann-ops-math-custom_linux-*.run
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/custom_math/op_api/lib/:${LD_LIBRARY_PATH}

# 4. 编译测试二进制（直接执行可能失败属正常现象）
bash build.sh --run_example <op_name> eager cust --vendor_name=custom

# 5. 直接执行仿真（约 30–90 秒）
#    原理：把 camodel 仿真库路径放到 LD_LIBRARY_PATH 最前面，
#    让二进制链接到仿真器而非真机 driver，从而在无硬件环境下执行。
#    必须用脚本一次性设置环境变量并执行，因为 Bash 工具每次调用是独立 shell。

CANN=$ASCEND_HOME_PATH
VENDOR=custom_nn  # 根据实际 vendor 调整

CAMODEL=$CANN/tools/simulator/Ascend950PR_9599/camodel

export ASCEND_HOME_PATH=$CANN
export ASCEND_TOOLKIT_HOME=$CANN
export ASCEND_OPP_PATH=$CANN/opp
export ASCEND_AICPU_PATH=$CANN
export ASCEND_CUSTOM_OPP_PATH=$CANN/opp/vendors/$VENDOR  # 只设单路径！

export LD_LIBRARY_PATH=${CAMODEL}:$CANN/lib64:$CANN/aarch64-linux/lib64:$CANN/opp/vendors/$VENDOR/op_api/lib:$CANN/opp/vendors/$VENDOR/op_proto/lib/linux/aarch64:$CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64:$CANN/lib64/plugin/opskernel:$CANN/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64:/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver

export PATH=$CANN/bin:$CANN/tools/ccec_compiler/bin:/usr/local/bin:/usr/bin:/bin:$PATH

cd <binary_dir>
mkdir -p log/ub_log log_ca run_log  # camodel 需要这些目录
./<binary_name>
# exit 134 (SIGABRT) 是 camodel 清理阶段的已知问题，不影响结果
```

仿真输出在二进制所在目录的 `log_ca/core*.veccore*.instr_log.dump`。

更多参数说明和常见问题排查见 cannsim skill：`skills/cannsim/SKILL.md`。

## msprof 仿真调用

**适用平台**：**ascend910b**（也可用于 ascend950）。

### 分步执行

```bash
# 1. 环境设置
source $ASCEND_HOME_PATH/set_env.sh

# 2. 编译（确保 _def.cpp 含 AddConfig("ascend910b", ...)）
cd <repo_path>
bash build.sh --pkg --soc=ascend910b --ops=<op_name> --vendor_name=custom -j16

# 3. 安装
./build_out/cann-ops-math-custom_linux-*.run
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/custom_math/op_api/lib/:${LD_LIBRARY_PATH}

# 4. 编译测试二进制
bash build.sh --run_example <op_name> eager cust --vendor_name=custom

# 5. msprof 仿真
cd build
msprof op simulator --soc-version=Ascend910B \
    --aic-metrics=PipeUtilization,ArithmeticUtilization,Memory \
    --output=./msprof_output ./test_aclnn_<op_name>
```

### 生成流水图（可选）

```bash
msprof op simulator --soc-version=Ascend910B \
    --aic-metrics=TimelineDetail --output=./msprof_output ./test_aclnn_<op_name>
```

### 常用参数

| 参数 | 说明 | 示例 |
|------|------|------|
| `--soc-version` | 目标芯片（必填） | `Ascend910B` |
| `--aic-metrics` | 采集指标，逗号分隔 | `PipeUtilization,ArithmeticUtilization,Memory` |
| `--output` | 输出目录 | `./msprof_output` |
| `--timeout` | 超时时间（分钟） | `5` |
| `--core-id` | 指定核 ID（多核场景） | `"0\|31"` |
| `--warm-up` | 预热次数 | `10` |

### 输出文件

仿真完成后，输出目录包含：

| 文件 | 内容 | 关键字段 |
|------|------|---------|
| `PipeUtilization.csv` | 各流水线单元耗时占比 | `aiv_vec_ratio`, `aiv_mte2_time`, `aic_mte2_ratio` |
| `ArithmeticUtilization.csv` | Cube/Vector 指令 cycle 占比 | `aic_cube_ratio`, `aiv_vec_ratio` |
| `Memory.csv` | 各通路搬运数据量 | `gm_to_ub`, `ub_to_gm` |
| `OpBasicInfo.csv` | 算子基础信息 | `block_dim`, `task_duration` |
| `trace.json`（需 TimelineDetail）| Chrome Trace 流水图 | 用 `chrome://tracing` 查看 |

详细字段说明见 `references/metrics_reference.md` § 6.3–6.4。

---

## 关键约束

- cannsim 分析脚本需 Python 3.6+（仅标准库，无外部依赖）
- cannsim 直接执行模式的输入为 `log_ca/core*.veccore*.instr_log.dump` 文件（见流程 A）
- `perf_analyze.py` 需要 `cannsim record` 输出（含 `report/trace_core*.json`），作为备用方案
- msprof 输入为 CSV 文件和可选的 `trace.json`
- Trace JSON 为 Chrome Trace 格式（`ph`, `pid`, `dur` 字段），单元名从元数据事件动态提取
- cannsim 仅支持 ascend950，msprof 支持 ascend910b 和 ascend950

### 输出展示规范（重要 — 必须严格遵守）

**Bash 和 Read 工具的输出都会被终端折叠**，导致 ASCII 流水图、对比表格等关键内容用户看不到。
因此必须使用以下三步流程，将内容**直接输出到对话中**：

**必须遵循的三步流程：**

1. **脚本写文件**：用 `-o` 参数将输出写入文件
   ```
   Bash: python3 perf_timeline.py <dir> -w 120 -o <output>/timeline.txt
   ```

2. **Read 读取文件**：用 Read 工具获取文件内容
   ```
   Read("<output>/timeline.txt")
   ```

3. **直接输出到对话**（关键步骤）：将 Read 读到的内容**原样复制到回复文本中**，用 markdown 代码块包裹：
   ````
   ```
   Pipeline Timeline (Core 0)    Total: 12.90ms
   ...（完整内容）...
   ```
   ````

**为什么必须这样做**：只有 agent 直接输出的文本才会完整展示给用户，Bash stdout 和 Read 的工具结果都会被 UI 折叠。

**禁止的做法**：
- ✗ 只调用 Bash 打印到 stdout，不输出到对话
- ✗ 只调用 Read，期望用户自己展开看
- ✗ 只告诉用户文件路径，让用户自己打开

**适用范围**：`perf_report.md`、`perf_comparison.md`、`timeline.txt` 等所有分析结果文件。

## 参考资源

| 文件 | 内容 | 何时读取 |
|------|------|---------|
| `scripts/perf_analyze.py` | 解析 cannsim `report/trace_core*.json` → 性能报告 | 备用（需 `cannsim record` 输出） |
| `scripts/perf_compare.py` | 对比 cannsim 两次仿真 → 差异报告 | 流程 B（ascend950） |
| `scripts/perf_timeline.py` | 生成 ASCII 流水线时间轴 | 流程 C（ascend950） |
| `references/optimization_strategies.md` | 7 大类优化策略详解（Tiling/头开销/流水编排/内存/向量/矩阵/实战） | 确定瓶颈类型后，按 § 编号查阅对应章节 |
| `references/metrics_reference.md` | 流水线单元定义、硬件规格、指标解读阈值、msprof 使用 | 需要硬件规格或指标含义时；ascend910b 分析时重点查阅 § 6 |
| `references/analysis_patterns.md` | 流水图解读、regbase 范式分析、DoubleBuffer 判断 | 使用流程 C/F 或分析 trace.json 时 |
