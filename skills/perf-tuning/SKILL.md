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
which cannsim 2>/dev/null || (find /usr/local/Ascend /home -maxdepth 4 -name set_env.sh 2>/dev/null | head -3)
```

#### ascend910b：检查 msprof

```bash
which msprof 2>/dev/null || (find /usr/local/Ascend /home -maxdepth 4 -name set_env.sh 2>/dev/null | head -3)
```

工具不可用时，使用 AskUserQuestion 询问用户 CANN 工具包安装路径：

> 仿真工具未找到。请提供 CANN 工具包的安装路径（包含 `set_env.sh` 的目录）。

### 3. 确认性能数据来源

| 用户状态 | ascend950 | ascend910b |
|---------|-----------|------------|
| 已有仿真输出 | 直接进入流程 A/B/C | 直接进入流程 D/E/F |
| 无性能数据 | 先运行 cannsim（见"cannsim 仿真调用"） | 先运行 msprof（见"msprof 仿真调用"） |

---

## 工作流

### ascend950 工作流（cannsim）

#### 流程 A：性能分析

1. 运行 cannsim 仿真（见"cannsim 仿真调用"）
2. 生成性能报告：
   ```bash
   python3 scripts/perf_analyze.py \
       <cannsim_output_dir>
   ```
   输出 `perf_report.md`（写入 cannsim 输出目录下）
3. 读取 `perf_report.md` 查看分析结果
4. 根据耗时占比表确定瓶颈类型
5. 查阅 `references/optimization_strategies.md` 对应章节制定优化方案

#### 流程 B：对比分析

1. 分别对调优前后代码运行 cannsim
2. 生成对比报告：
   ```bash
   python3 scripts/perf_compare.py \
       <baseline_dir> <optimized_dir>
   ```
   输出 `perf_comparison.md`（写入当前目录）
3. 读取 `perf_comparison.md` 查看对比结果
4. 重点检查：总 cycle 是否下降、目标单元是否改善、是否出现瓶颈转移

#### 流程 C：流水图可视化

1. 运行 cannsim 仿真
2. 生成 ASCII 时间轴：
   ```bash
   python3 scripts/perf_timeline.py \
       <cannsim_output_dir> [-w WIDTH] [-c CORE] [--top N]
   ```
   参数：`-w` 图表宽度（默认 60，建议 100–120）、`-c` 核编号（默认 0）、`--top N` 显示前 N 个单元（默认 7）
3. 查看 stdout 输出的流水线时间轴，示例输出：
   ```
   Pipeline Timeline (Core 0)    Total: 192.09ms
   Time: 0 ─────────────────────────────────────────────────── 192.09ms

   SCALARLDST │████░░█████████░█████░░░░░████████░███████████│ 55.30ms  28.8%
   SCALAR     │███░░░████████░░████░░░░░░███████░░██████████░│ 46.09ms  24.0%
   RVECEX     │░░░░░░░░████░░░░░░████░░░░░░████░░░░░░████░░░│ 36.30ms  18.9%
   RVECST     │░░░░░░░░░░██░░░░░░░░██░░░░░░░░██░░░░░░░░██░░│ 19.03ms   9.9%
   RVECLD     │░░░░░░░░█░░░░░░░░█░░░░░░░░█░░░░░░░░█░░░░░░░░│ 13.86ms   7.2%
   MTE2       │██░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░│ 10.14ms   5.3%
   MTE3       │░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░██│  2.61ms   1.4%

   Parallelism: ▁▂▃▅▇█▇▅▃▂▁▃▅▇█▇▅▃▁  avg=2.3 units active
   Bubbles: 12 gaps, longest at 45.2ms (23.5%)
   DoubleBuffer: MTE2/RVEC overlap 35.2% (Excellent)
   ```
   - 每行 `█` 表示该单元活跃，`░` 表示空闲
   - 右侧显示该单元的总耗时和占比
   - **Parallelism** 行用密度字符展示各时刻并行活跃的单元数
   - **Bubbles** 统计流水线气泡（全单元空闲的间隙）
   - **DoubleBuffer** 评估 MTE2 与 RVEC 的重叠度（双缓冲效果）
4. 解读流水图模式 — 详见 `references/analysis_patterns.md`

### ascend910b 工作流（msprof）

#### 流程 D：性能分析

1. 运行 msprof 仿真（见"msprof 仿真调用"）
2. 分析 msprof 输出的 CSV 性能数据：
   - **`PipeUtilization.csv`**：各流水线单元耗时占比（`aiv_vec_ratio`, `aiv_mte2_time`, `aiv_mte3_time` 等）
   - **`ArithmeticUtilization.csv`**：Cube/Vector 指令 cycle 占比（`aic_cube_ratio`, `aiv_vec_ratio`）
   - **`Memory.csv`**：各通路搬运数据量（`gm_to_ub`, `ub_to_gm`）
   - **`OpBasicInfo.csv`**：算子基础信息（`block_dim`, `task_duration`）
3. 根据 PipeUtilization 数据确定瓶颈类型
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

## 瓶颈分析

根据各流水线单元耗时占比，确定主要瓶颈类型，然后查阅 `references/optimization_strategies.md` 对应章节制定优化方案。

---

## cannsim 仿真调用

**适用平台**：仅 **ascend950**（arch35 指令集）。

### 一键运行（推荐）

```bash
bash ../cannsim/scripts/cannsim_run.sh \
    --op <op_name> --repo <repo_path>
```

示例：
```bash
bash ../cannsim/scripts/cannsim_run.sh \
    --op neg --repo <your_ops_repo>
```

主要参数：`--op`（必填）、`--repo`（必填）、`--skip-build`、`--skip-install`、`--cores <ids>`。

### 手动分步执行

```bash
# 1. 环境设置（路径根据实际安装位置调整）
source <CANN_PATH>/set_env.sh

# 2. 编译（确保 _def.cpp 含 AddConfig("ascend950", ...)）
cd <repo_path>
bash build.sh --pkg --soc=ascend950 --ops=<op_name> --vendor_name=custom -j16

# 3. 安装
./build_out/*.run
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/custom_math/op_api/lib/:${LD_LIBRARY_PATH}

# 4. 编译测试二进制（直接执行可能失败属正常现象）
bash build.sh --run_example <op_name> eager cust --vendor_name=custom

# 5. 仿真（约 30–90 秒）
cd build
cannsim record ./test_aclnn_<op_name> -s Ascend950 --gen-report
```

仿真输出 `cannsim_*/report/trace_core0.json` 可直接作为流程 A/B/C 的输入。

更多参数说明、输出目录结构和常见问题排查见 cannsim skill：`../cannsim/SKILL.md`。

## msprof 仿真调用

**适用平台**：**ascend910b**（也可用于 ascend950）。

### 分步执行

```bash
# 1. 环境设置（路径根据实际安装位置调整）
source <CANN_PATH>/set_env.sh

# 2. 编译（确保 _def.cpp 含 AddConfig("ascend910b", ...)）
cd <repo_path>
bash build.sh --pkg --soc=ascend910b --ops=<op_name> --vendor_name=custom -j16

# 3. 安装
./build_out/*.run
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
- cannsim 输入必须是有效输出目录，含 `cannsim.log` 和 `report/trace_core*.json`
- msprof 输入为 CSV 文件和可选的 `trace.json`
- Trace JSON 为 Chrome Trace 格式（`ph`, `pid`, `dur` 字段），单元名从元数据事件动态提取
- cannsim 仅支持 ascend950，msprof 支持 ascend910b 和 ascend950

## 参考资源

| 文件 | 内容 | 何时读取 |
|------|------|---------|
| `scripts/perf_analyze.py` | 解析 cannsim 单次仿真 → 性能报告 | 流程 A（ascend950） |
| `scripts/perf_compare.py` | 对比 cannsim 两次仿真 → 差异报告 | 流程 B（ascend950） |
| `scripts/perf_timeline.py` | 生成 ASCII 流水线时间轴 | 流程 C（ascend950） |
| `references/optimization_strategies.md` | 优化策略详解（Tiling/头开销/流水编排/内存/向量） | 确定瓶颈类型后，按 § 编号查阅对应章节 |
| `references/metrics_reference.md` | 流水线单元定义、硬件规格、指标解读阈值、msprof 使用 | 需要硬件规格或指标含义时；ascend910b 分析时重点查阅 § 6 |
| `references/analysis_patterns.md` | 流水图解读 | 使用流程 C/F 或分析 trace.json 时 |
