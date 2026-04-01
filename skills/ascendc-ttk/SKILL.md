---
name: ttk
description: Run operator tests using TBEToolkits (TTK) — supports both onboard execution on real Ascend NPU and cycle-accurate simulation via ESL/CA model. Use when the user wants to test operators on real NPU hardware, run cycle-accurate simulation without physical NPU, verify operator precision, obtain performance data (cycles or wall-clock time), or debug operator behavior. Triggers on keywords like "ttk", "仿真", "真机", "eslmodel", "camodel", "TBEToolkits", "cycle", "模拟", "sim", "onboard", "910b", "910d", "算子测试".
---

# TTK 算子测试（ttk）

使用 TBEToolkits (TTK) 框架测试 Ascend 算子，支持两种模式：
- **真机模式 (Onboard)**：在真实 NPU 硬件上编译执行算子，获取实际运行耗时
- **仿真模式 (Simulation)**：无需物理 NPU，通过 ESL/CA 仿真器进行 cycle-accurate 仿真

**TTK 路径**: `{workspace_root}/opstest/tbetoolkits/`

## 执行规则

1. **默认参数**：除非用户明确指定，TTK 默认使用 `-s=false -d --pc=1`（动态 shape、单进程串行）
2. **执行前必须确认**：构建完整 TTK 命令行后，先向用户展示即将执行的命令，等用户确认后再执行。示例：
   ```
   即将执行 TTK 命令：
   cd {workspace_root}/opstest/tbetoolkits && \
   TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh /path/to/test.csv --1982model --model-download=false -s=false -d --pc=1
   ```
3. **结果判定**：必须同时检查两个指标，都满足才算通过：
   - `PRECISION_STATUS: PASS` — 精度对比通过
   - `DYN_MEM: OK,OK,OK` — 内存越界检查通过（GM/UB/L1）
4. **源码同步**：TTK 从 CANN 安装目录（`${ASCEND_HOME_PATH}/opp/built-in/op_impl/.../ascendc/<op_name>/`）编译 kernel 源码，而 `build.sh --pkg` 只安装 binary（.o/.json），**不更新源码**。修改 kernel `.h` 文件后，必须手动拷贝到 CANN 安装目录：
   ```bash
   chmod u+w ${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_<repo>/ascendc/<op_name>/arch35/*.h
   cp ops-<repo>/<category>/<op_name>/op_kernel/arch35/*.h \
      ${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_<repo>/ascendc/<op_name>/arch35/
   ```

## 两种运行模式

### 真机模式 (Onboard)

不加 `--model` 参数时 TTK 默认使用真机模式，自动检测 NPU 设备及平台。

| 项目 | 说明 |
|------|------|
| 前提 | 宿主机有可用的 NPU 设备（通过 `npu-smi info` 确认） |
| 参数 | 无需 `--model` 参数 |
| 平台检测 | TTK 自动通过驱动获取 SoC 型号（如 Ascend910B3） |
| 性能输出 | `STC_PERF` 为实际耗时（微秒 μs） |
| 适用场景 | 功能验证、精度对比、真实性能评测 |

```bash
cd {workspace_root}/opstest/tbetoolkits
source ${ASCEND_HOME_PATH:-/home/developer/Ascend/cann-9.0.0}/bin/setenv.bash
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> -s -d=false
```

### 仿真模式 (Simulation)

通过 `--model` 参数指定仿真器，无需真实 NPU 硬件。

| 模式 | 参数 | 平台 | 仿真器目录 |
|------|------|------|-----------|
| ESL Model | `--1982model` | Ascend910D1 | `Ascend950PR_9599/camodel/` |
| PV Model | `--1982model=pv` | Ascend910D1 | `Ascend950PR_9599/camodel/` |
| CA Model | `--1980model=ca` | Ascend910A | `Ascend910A/lib/` |
| PEM Model | `--1980model` | Ascend910A | `Ascend910A/lib/` |
| ESL Model | `--1971model` | Ascend910B2 | `Ascend910B2/lib/` |

| 项目 | 说明 |
|------|------|
| 前提 | 仿真器 .so 已安装到 `$ASCEND_HOME_PATH/aarch64-linux/simulator/` |
| 性能输出 | `STC_PERF` 为仿真 cycle 数 |
| 适用场景 | 无硬件环境验证精度、指令级 trace 分析、cycle-accurate 性能评估 |

```bash
cd {workspace_root}/opstest/tbetoolkits
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> --1982model --model-download=false -s -d=false
```

## 前置条件

### 通用条件

```bash
# 1. CANN 环境
source ${ASCEND_HOME_PATH:-/home/developer/Ascend/cann-9.0.0}/bin/setenv.bash

# 2. 禁用 torch_npu 自动加载（仿真模式必须，真机模式建议）
export TORCH_DEVICE_BACKEND_AUTOLOAD=0
```

### 真机模式额外条件

```bash
# 确认 NPU 设备可用
npu-smi info
```

### 仿真模式额外条件

确认仿真器库已安装：

```bash
ls $ASCEND_HOME_PATH/aarch64-linux/simulator/dav_3510/camodel/libruntime_camodel.so
```

如果不存在，通过 Docker 镜像提取（一键安装）：

```bash
bash skills/ascendc-ttk/scripts/setup_simulator.sh
```

该脚本会：
1. 从 Docker 镜像中用 `docker run + tar` 提取 `simulator/` 目录
2. 补全宿主机 CANN 缺失的基础依赖库（`libplatform.so`, `libmmpa.so` 等）
3. 创建 TTK 必需的 `Ascend950PR_9599 -> dav_3510` 软链接
4. 修复权限并验证所有 .so 依赖可解析

可通过 `--image` 和 `--ascend-home` 参数自定义镜像和 CANN 路径。

## 编译安装（仿真前必须完成）

TTK 测试的算子必须已安装到 CANN 的 `opp/` 目录下。以下是从源码编译到安装的流程。

### 整包编译（built-in 路径）

```bash
source ${ASCEND_HOME_PATH}/bin/setenv.bash
cd {workspace_root}/ops-transformer   # 或 ops-math, ops-nn, ops-cv

# 方式 A: 编译仓库下所有算子（慢，但保证完整）
bash build.sh --pkg --soc=ascend950 -j16

# 方式 B: 单算子编译到 built-in 路径（需 build.sh 支持 --built-in）
bash build.sh --pkg --ops=<op_name> --soc=ascend950 --built-in -j16
```

### 安装 .run 包到 CANN

```bash
bash build_out/*.run --install-path=${ASCEND_HOME_PATH} --quiet
```

### 验证安装

```bash
# 检查 kernel binary
ls ${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/kernel/ascend950/<op_name>/

# 检查 dynamic impl（TTK -d 模式必需）
ls ${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_*/dynamic/<op_name>.py
```

如果 dynamic impl 不存在，手动复制：
```bash
cp {workspace_root}/ops-<repo>/<category>/<op_name>/op_host/<op_name>.py \
   ${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_<repo>/dynamic/<op_name>.py
```

### Golden 函数准备

TTK 需要 golden 函数作为精度参考。位置：
```
{workspace_root}/opstest/tbetoolkits/tbetoolkits/user_defined_modules/op/golden_funcs/
```

1. 编写 `<op_name>.py`，使用 `@register_golden(["<op_name>"])` 装饰器注册
2. 在 `__init__.py` 中添加 `from . import <op_name>`
3. 运行时设置 `export PYTHONPATH={workspace_root}/opstest/tbetoolkits:$PYTHONPATH`

**没有 golden 函数时**，TTK 报 `STC_GOLD: UNSUPPORTED`，**不等于精度通过**。

## Quick Start

### 一键运行脚本

```bash
# 真机模式
bash skills/ascendc-ttk/scripts/ttk_run.sh \
  --csv <test_case.csv> --mode onboard --shape static

# 仿真模式
bash skills/ascendc-ttk/scripts/ttk_run.sh \
  --csv <test_case.csv> --mode sim --model 1982model --shape static
```

### 手动运行

```bash
cd {workspace_root}/opstest/tbetoolkits

# 真机模式（不加 --model 参数）
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> -s=false -d --pc=1

# 仿真模式
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> --1982model --model-download=false -s=false -d --pc=1
```

## Workflow

### Step 1: 准备测试用例 CSV

CSV 格式（第一行为表头）：

```
testcase_name,op_name,stc_input_dtypes,stc_input_ori_formats,stc_inputs,output_dtypes,stc_outputs,stc_input_formats,output_formats,dyn_inputs,dyn_input_dtypes,dyn_outputs,dyn_input_formats,precision_tolerances,input_data_ranges,absolute_precision
```

示例（float32 Add，shape (128,1024) + (1,1024)）：

```csv
add_test_01,add,"('float32',)","('ND',)","((128, 1024), (1, 1024))","('float32',)","((128, 1024),)","('ND',)","('ND',)","((-1, -1), (-1, -1))","('float32',)","((-1, -1),)","('ND',)",,"((0, 0), (-0.001, 0))",1.00E-08
```

**进阶 CSV 字段**（复杂算子需要）：

| 字段 | 说明 | 示例 |
|------|------|------|
| `other_compilation_params` | 算子编译/tiling 参数（dict 字符串），传给 tiling 和 golden 函数 | `"{'mode': 0, 'block_size': 32}"` |

常用 key 示例：`mode`（工作模式）、`dst_type`（输出 dtype 编号，35=E5M2, 36=E4M3FN）。具体 key 由算子定义。

**预置用例**: `{workspace_root}/opstest/tbetoolkits/examples/case_store/op/` 下约 302 个算子的测试用例。

### Step 2: 运行

```bash
cd {workspace_root}/opstest/tbetoolkits

# --- 真机模式 ---

# 基本执行（默认参数：动态 shape、单进程）
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> -s=false -d --pc=1

# 按名称指定特定用例
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> -s=false -d --pc=1 -t=add_test_01

# 按索引指定用例（0 为第一条）
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> -s=false -d --pc=1 --ti=0

# --- 仿真模式 ---

# Ascend910D1 ESL 仿真（最常用）
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> --1982model --model-download=false -s=false -d --pc=1

# Ascend910A CA 仿真
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> --1980model=ca --model-download=false -s=false -d --pc=1

# --- 通用 ---

# 只编译不执行
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> --co

# 导出输入输出数据
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> -d --dump
```

常用参数：

| 参数 | 说明 |
|------|------|
| `-s` / `-s=false` | 启用/禁用静态 shape 测试（默认 `-s=false`） |
| `-d` / `-d=false` | 启用/禁用动态 shape 测试（默认 `-d`） |
| `--pc=<N>` | 并行进程数（默认 `--pc=1`，避免 OOM） |
| `-t=<name>` | 按名称指定运行某个 testcase（**必须用 `=` 连接**，不能 `-t name`） |
| `--ti=<index>` | 按索引指定运行某条用例（0 为第一条），如 `--ti=0` 或 `--ti=0,1,2` |
| `--co` | 仅编译不执行 |
| `--dump` | 生成输入、输出和 golden 的 bin 文件（用于离线定位精度问题） |
| `--seed=<N>` | 固定随机种子（如 `--seed=1`），使输入数据可复现，定位问题时使用 |
| `--no-prof` | 关闭 profiling |
| `--proc-timeout=120` | 单用例超时（秒） |
| `--model-download=false` | 跳过仿真器下载（仿真模式，本地已有时使用） |

### Step 3: 分析结果

#### 结果字段

| 字段 | 真机模式 | 仿真模式 |
|------|---------|---------|
| `STC_GOLD: 100.0%` | golden 对比通过率 | 同左 |
| `STC_MEM: OK` | 内存越界检查通过 | 同左 |
| `STC_PERF` | 实际耗时（μs） | 仿真 cycle 数 |
| `PRECISION_STATUS: PASS` | 精度验证通过 | 同左 |
| `STATUS: PASS` | 整体通过 | 同左 |

#### 仿真日志（仅仿真模式）

ESL 仿真的指令级 trace 日志位于：
```
{workspace_root}/opstest/tbetoolkits/model_results/<testcase_name>/static/log_ca/
```

包含：
- `core0.veccore0.instr_log.dump` — 向量核指令流水
- `core0.cubecore0.instr_log.dump` — Cube 核指令流水
- PMU 计数器数据

#### 结果 CSV

输出结果写入 `<input_csv>_result.csv`（与输入同目录）。动态模式下关键字段：`dyn_precision`（精度百分比）、`precision_status`、`memory_oob_status`、`dyn_block_dim`。

#### 日志文件

| 日志 | 路径 |
|------|------|
| 主日志 | `tbetoolkits-info.log` |
| 精度对比详情 | `tbetoolkits-compare.log` |
| 告警 | `tbetoolkits-warning.log` |
| 错误 | `tbetoolkits-error.log` |
| 编译日志 | `kernel_meta/dyn_op_*.log` |

日志位于 TTK 目录下（`{workspace_root}/opstest/tbetoolkits/`）。

## 常见问题

### Q: 真机模式报 `Available device count is zero`
TTK 内部使用从 0 开始的设备索引，不是 `npu-smi` 显示的 NPU ID。如果系统只有一个 NPU（即使 NPU ID 是 5），TTK 内部索引为 0。不要使用 `--device-whitelist=<npu-smi-id>`，直接不指定即可。

### Q: `libruntime_camodel.so: cannot open shared object`
仿真器未安装。运行 `setup_simulator.sh` 安装，或确认 `$ASCEND_HOME_PATH/aarch64-linux/simulator/` 路径正确。

### Q: `torch_npu ImportError: undefined symbol rtResetXpuDevice`
设置 `export TORCH_DEVICE_BACKEND_AUTOLOAD=0`。

### Q: 仿真模式 `STC_PERF: (0, 0)` 但 `PRECISION_STATUS: PASS`
PMU 性能计数器在某些 ESL 模式下不完整，精度已通过则算子逻辑正确。

### Q: `Ascend950PR_9599` 目录不存在
手动创建软链接：
```bash
ln -sf dav_3510 $ASCEND_HOME_PATH/aarch64-linux/simulator/Ascend950PR_9599
```

### Q: `STC_GOLD: UNSUPPORTED`
Golden 参考不可用，**不等于精度通过**。原因：TTK 无该算子的 golden 函数。需要编写 golden 函数并注册（见"Golden 函数准备"章节）。

### Q: `DYN_OPERATOR_NOT_FOUND`
TTK `-d` 模式找不到 dynamic impl `.py`。检查 `${ASCEND_HOME_PATH}/opp/built-in/op_impl/ai_core/tbe/impl/ops_*/dynamic/<op_name>.py` 是否存在。如不存在，从源码手动复制（见"验证安装"章节）。

### Q: 并行仿真被 OOM kill（exit code -9）
多用例并行仿真时被系统 OOM killer 杀掉，result CSV 中显示 `PROFILE_CRASH`。**解决**：拆分 CSV 逐个跑，或只选部分用例 `--ti=0`。

### Q: 用例超时（TIMEOUT / proc-timeout killed）如何判定
超时不一定是算子 bug。**必须检查仿真日志区分三种情况**：

```
日志路径: {workspace_root}/opstest/tbetoolkits/model_results/<testcase_name>/dynamic/log_ca/
```

| `instr_log.dump` 状态 | 判定 | 说明 |
|---------|------|------|
| 文件存在但**内容为空**（0 字节） | **仿真未启动** | ESL 仿真器未开始执行指令，通常是环境/启动问题，不是算子 bug |
| `log_ca/` 目录不存在 | **仿真未启动** | 同上，编译或调度阶段就失败了 |
| 文件有内容且末尾有 `done` | **仿真已完成** | 仿真正常结束，不是算子 bug |
| 文件有内容但无 `done` | **仿真卡死** | 算子可能有死循环/死锁，需排查 kernel 代码 |

检查方法：
```bash
LOG_DIR={workspace_root}/opstest/tbetoolkits/model_results/<testcase_name>/dynamic/log_ca

# 1. 检查 instr_log 文件大小（重点看 veccore0）
wc -c ${LOG_DIR}/core0.veccore0.instr_log.dump 2>/dev/null
# 0 字节 → 仿真未启动，不是算子问题

# 2. 文件非空时，检查是否有 done 标记（仿真正常结束）
tail -1 ${LOG_DIR}/core0.veccore0.instr_log.dump | grep "done"
# 有 done → 仿真完成，超时不是算子问题
# 无 done → 仿真卡死，需排查算子
```

只有"仿真卡死"（instr_log 有内容但无 done）才需要定位算子问题。

### Q: 仿真极慢
ESL 仿真是 cycle-accurate 的，大 shape 非常慢。先用小 shape（如 `(1,32,2,64)`）验证正确性，再用大 shape 测性能。

### Q: `STATUS: FAIL` 但 `PRECISION_STATUS: PASS`
仿真模式下 PMU 性能计数器不完整导致 `STC_PERF: (0, 0)`，TTK 综合状态标 FAIL。**精度看 `PRECISION_STATUS`，不看 `STATUS`。**

### Q: 环境噪音 warning
以下 warning 均为正常，不影响结果：
- `golden function of xxx has already been registered` — TTK 内置 golden 重复注册
- `no l3 cache / no media unit / no dvpp unit / no gpu unit` — ESL 不模拟这些单元
- `Fail reading DDR checkpoints` — 仿真初始化正常
- `UNKNOWN KEY 'TIMEOUT_SID_ENBALE'` — 仿真器配置文件拼写错误
- `open top case toml file fail` — 性能 toml 缺失

## 整包 vs 自定义包

| | 整包 (built-in) | 自定义包 (vendor) |
|---|---|---|
| 编译命令 | `build.sh --pkg --soc=xxx` | `build.sh --pkg --ops=xxx --soc=xxx` |
| CMake 变量 | `ENABLE_BUILT_IN=TRUE` | `ENABLE_BUILT_IN=FALSE` |
| 安装路径 | `opp/built-in/` | `opp/vendors/customize/` |
| TTK 加载 | 默认可加载 | 需设置 `ASCEND_CUSTOM_OPP_PATH`（值不可含 `:`） |
| 编译范围 | 仓库下所有算子 | 仅指定算子 |

## 仿真器架构说明

TTK 仿真的核心路径解析逻辑（`instance_refactor.py`）：

```
$ASCEND_HOME_PATH / <arch>-linux / simulator / <platform> / <lib|camodel>
```

- `ASCEND_HOME_PATH`: CANN 安装根目录
- `<arch>`: `aarch64` 或 `x86_64`
- `<platform>`: 由 `--plat` 参数或 model 参数隐式决定
- `<lib|camodel>`: Ascend910D1 用 `camodel`，其他平台用 `lib`

仿真器库通过 `LD_LIBRARY_PATH` 加载，依赖 CANN 基础库（`libplatform.so`, `libmmpa.so`, `libc_sec.so` 等，位于 `$ASCEND_HOME_PATH/aarch64-linux/lib64/`）。

## Resources

- **scripts/setup_simulator.sh**: 从 Docker 镜像提取仿真器到宿主机的自动化脚本
- **scripts/ttk_run.sh**: 一键运行脚本（支持真机和仿真模式）
- **references/ttk_guide.md**: TTK 详细参数、CSV 格式规范、结果字段完整说明
