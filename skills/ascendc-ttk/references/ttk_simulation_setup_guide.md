# Ascend950 (A5) TTK 仿真环境搭建与运行指南

本文档指导你从零搭建 Ascend950 (A5) ESL 仿真环境，并通过 TBEToolkits (TTK) 框架运行算子仿真测试。整个流程无需真实 NPU 硬件。

## 前置条件

| 项目 | 要求 |
|------|------|
| 操作系统 | Linux (aarch64 或 x86_64) |
| CANN 工具链 | 已安装 CANN（如 9.0.0），路径示例 `/home/developer/Ascend/cann-9.0.0/` |
| Docker | 已安装且 daemon 可运行（用于提取仿真器 .so） |
| Python | 3.8+，已安装 torch（TTK 依赖） |
| TBEToolkits | 已克隆到本地，路径示例 `{workspace_root}/opstest/tbetoolkits/` |

## 架构概览

```
TTK (run.sh)
  │
  ├── 编译算子 kernel（使用 CANN ccec 编译器）
  │
  └── 运行仿真
        │
        ├── 加载仿真器 .so（ESL model）
        │     └── $ASCEND_HOME_PATH/<arch>-linux/simulator/dav_3510/camodel/
        │           ├── libruntime_camodel.so   ← 核心仿真 runtime
        │           ├── libpem_davinci.so       ← 指令级精确仿真器 (PEM)
        │           ├── libstars.so             ← STARS 任务调度仿真
        │           ├── libUB.so                ← Unified Buffer 仿真
        │           └── ... (约 50 个 .so)
        │
        ├── 依赖 CANN 基础库
        │     └── $ASCEND_HOME_PATH/<arch>-linux/lib64/
        │           ├── libplatform.so
        │           ├── libmmpa.so
        │           └── libc_sec.so
        │
        └── 输出结果
              ├── <csv>_result.csv            ← 精度/性能结果
              └── model_results/<case>/static/log_ca/
                    ├── core0.veccore0.instr_log.dump   ← 向量核指令 trace
                    └── core0.cubecore0.instr_log.dump  ← Cube 核指令 trace
```

TTK 通过 `--1982model` 参数启用 Ascend910D1 (A5) ESL 仿真。内部路径解析逻辑：

```
$ASCEND_HOME_PATH / <arch>-linux / simulator / Ascend950PR_9599 / camodel / libruntime_camodel.so
```

其中 `Ascend950PR_9599` 是指向 `dav_3510` 的软链接。

---

## Step 1: 安装 CANN 工具链

如果 CANN 尚未安装，参考华为官方文档安装。安装完成后确认：

```bash
# 确认 CANN 安装目录存在
ls /home/developer/Ascend/cann-9.0.0/bin/setenv.bash

# 设置环境变量
source /home/developer/Ascend/cann-9.0.0/bin/setenv.bash

# 验证关键环境变量
echo $ASCEND_HOME_PATH       # 应输出 /home/developer/Ascend/cann-9.0.0
echo $ASCEND_OPP_PATH        # 应输出 .../opp
which ccec                   # 应能找到 ccec 编译器
```

`setenv.bash` 会自动设置以下关键变量：
- `ASCEND_HOME_PATH` — CANN 安装根目录
- `ASCEND_OPP_PATH` — 算子包目录
- `PATH` — 加入 ccec 编译器、profiler 等工具路径
- `LD_LIBRARY_PATH` — 加入 `lib64/` 等运行时库路径
- `PYTHONPATH` — 加入 TBE Python 包路径

---

## Step 2: 获取 TBEToolkits (TTK)

TTK 是华为官方的算子测试框架。确认其已存在：

```bash
ls {workspace_root}/opstest/tbetoolkits/run.sh
```

如果没有，需要从内部仓库克隆或从 CANN 工具包中获取。TTK 的核心目录结构：

```
tbetoolkits/
├── run.sh                          # 入口脚本
├── run_tbe_toolkits.py             # Python 主程序
├── tbetoolkits/                    # 核心框架代码
│   └── utilities/
│       └── io.py                   # 参数解析
├── examples/
│   └── case_store/
│       └── op/                     # 预置测试用例 CSV（约 302 个算子）
│           ├── add.csv
│           ├── abs.csv
│           ├── softmax.csv
│           └── ...
└── model_results/                  # 仿真输出目录（运行后生成）
```

---

## Step 3: 安装仿真器 .so

这是最关键的一步。仿真器 .so 文件**不随标准 CANN 安装包提供**，需要从包含仿真器的 Docker 镜像中提取。

### 3.1 仿真器来源

仿真器 .so 来自华为内部 Docker 镜像：

```
swr.cn-north-4.myhuaweicloud.com/ci_cann/ubuntu24.04_arm:Devloper-A5-v1.1
```

该镜像中的 CANN 安装包含完整的 `simulator/` 目录，而宿主机的 CANN 安装通常不含此目录。

### 3.2 手动安装流程

以下是逐步手动安装流程（等效于自动化脚本的操作）：

```bash
# 设置变量
export ASCEND_HOME=${ASCEND_HOME_PATH:-/home/developer/Ascend/cann-9.0.0}
export ARCH=$(uname -m)                # aarch64 或 x86_64
export ARCH_DIR="${ARCH}-linux"
export DOCKER_IMAGE="swr.cn-north-4.myhuaweicloud.com/ci_cann/ubuntu24.04_arm:Devloper-A5-v1.1"
export CONTAINER_CANN="/home/developer/Ascend/cann-9.0.0"  # 镜像内 CANN 路径

HOST_SIM_DIR="${ASCEND_HOME}/${ARCH_DIR}/simulator"
HOST_LIB_DIR="${ASCEND_HOME}/${ARCH_DIR}/lib64"
```

#### 3.2.1 启动 Docker

```bash
# 确认 Docker 可用
docker info

# 如果 daemon 未运行
sudo dockerd &
sleep 3
```

#### 3.2.2 拉取镜像

```bash
sudo docker pull "${DOCKER_IMAGE}"
```

#### 3.2.3 提取 simulator 目录

使用 `docker run + tar` 管道，不需要真正启动容器：

```bash
sudo mkdir -p "${HOST_SIM_DIR}"

sudo docker run --rm "${DOCKER_IMAGE}" \
    bash -c "cd ${CONTAINER_CANN}/${ARCH_DIR} && tar cf - simulator/" \
    | sudo tar xf - -C "${ASCEND_HOME}/${ARCH_DIR}/"
```

这会将镜像中的整个 `simulator/` 目录解压到宿主机 CANN 对应路径下。

提取后的目录结构：

```
$ASCEND_HOME_PATH/aarch64-linux/simulator/
├── dav_3510/                      # A5 (Ascend950) 仿真器核心目录
│   ├── camodel/                   # CA (Cycle-Accurate) 模型库
│   │   ├── libruntime_camodel.so  # (22MB) 核心仿真 runtime
│   │   ├── libpem_davinci.so      # (35MB) 指令级精确仿真器
│   │   ├── libruntime_cmodel.so   # C-model runtime
│   │   ├── libstars.so            # STARS 任务调度
│   │   ├── libUB.so               # Unified Buffer
│   │   ├── libMATA.so             # 内存地址转换
│   │   ├── libSoC.so              # SoC 顶层
│   │   ├── libCuberWrapper.so     # Cube 核封装
│   │   ├── libSCHE.so             # 调度器
│   │   ├── libcommon.so           # 公共库
│   │   ├── libnpu_drv_camodel.so  # NPU 驱动仿真
│   │   ├── libascend_hal.so -> libnpu_drv_camodel.so
│   │   ├── libruntime.so -> libruntime_camodel.so
│   │   └── ... (约 50 个 .so)
│   ├── lib/                       # 辅助模型库
│   │   ├── libmodel_top.so        # 模型顶层入口
│   │   ├── libffts_model.so       # FFTS 调度模型
│   │   ├── libstars.so            # STARS
│   │   ├── libruntime_camodel.so
│   │   ├── libnpu_drv_camodel.so
│   │   └── ...
│   └── conf/                      # 仿真器配置文件
│       ├── 1982_cloud_config.toml         # 完整 SoC 配置
│       ├── Ascend950pr_9599_sim.toml      # 仿真参数
│       ├── Ascend950pr_9599_stars.toml    # STARS 配置
│       └── ...
├── Ascend950PR_9599 -> dav_3510   # TTK 寻址用的软链接（关键！）
├── dav_1001/                      # Ascend910A 仿真器
├── dav_2201/                      # Ascend910B 仿真器
├── dav_5102/                      # MC62CM12AA 仿真器
└── ... (其他平台)
```

#### 3.2.4 提取基础依赖库

仿真器 .so 运行时依赖 CANN 的基础库。如果宿主机 CANN 安装缺少这些库，也需要从镜像中提取：

```bash
# 需要的基础库列表
REQUIRED_LIBS=(
    libplatform.so
    libmmpa.so
    libc_sec.so
    libascend_watchdog.so
    libunified_dlog.so
    libascend_protobuf.so.3.13.0.0
)

# 检查是否缺少
for lib in "${REQUIRED_LIBS[@]}"; do
    if [ ! -f "${HOST_LIB_DIR}/${lib}" ]; then
        echo "MISSING: ${lib}"
    fi
done

# 如有缺少，从镜像提取
sudo docker run --rm "${DOCKER_IMAGE}" \
    bash -c "cd ${CONTAINER_CANN}/${ARCH_DIR} && tar cf - \
        lib64/libplatform.so \
        lib64/libmmpa.so \
        lib64/libc_sec.so \
        lib64/libascend_watchdog.so \
        lib64/libunified_dlog.so \
        lib64/libascend_protobuf.so.3.13.0.0 \
        2>/dev/null" \
    | sudo tar xf - -C "${ASCEND_HOME}/${ARCH_DIR}/"

# 创建 protobuf 软链接
if [ -f "${HOST_LIB_DIR}/libascend_protobuf.so.3.13.0.0" ] && \
   [ ! -e "${HOST_LIB_DIR}/libascend_protobuf.so" ]; then
    sudo ln -sf libascend_protobuf.so.3.13.0.0 "${HOST_LIB_DIR}/libascend_protobuf.so"
fi
```

#### 3.2.5 创建 TTK 必需的软链接

TTK 通过 `--1982model` 参数内部查找 `Ascend950PR_9599` 目录，但仿真器实际安装在 `dav_3510`。必须创建软链接：

```bash
# 这个软链接是 TTK 定位仿真器的关键
sudo ln -sf dav_3510 "${HOST_SIM_DIR}/Ascend950PR_9599"
```

#### 3.2.6 修复权限

```bash
sudo chmod -R a+rX "${HOST_SIM_DIR}/"
```

### 3.3 验证安装

```bash
HOST_SIM_DIR="${ASCEND_HOME_PATH}/$(uname -m)-linux/simulator"
HOST_LIB_DIR="${ASCEND_HOME_PATH}/$(uname -m)-linux/lib64"

# 1. 核心仿真器 .so 存在
ls -la "${HOST_SIM_DIR}/dav_3510/camodel/libruntime_camodel.so"
ls -la "${HOST_SIM_DIR}/dav_3510/camodel/libpem_davinci.so"

# 2. 软链接正确
readlink "${HOST_SIM_DIR}/Ascend950PR_9599"   # 应输出 dav_3510

# 3. lib 目录
ls -la "${HOST_SIM_DIR}/dav_3510/lib/libruntime_camodel.so"

# 4. 基础依赖库可解析
LD_LIBRARY_PATH="${HOST_LIB_DIR}:${HOST_SIM_DIR}/dav_3510/camodel" \
    ldd "${HOST_SIM_DIR}/dav_3510/camodel/libruntime_camodel.so" | grep "not found"
# 应无输出（无未解析依赖）
```

如果 `ldd` 报告有 `not found` 的库，需要从镜像中额外提取对应的 .so 到 `lib64/` 目录。

---

## Step 4: 准备测试用例 CSV

TTK 使用 CSV 文件定义测试用例。每行一个用例。

### 4.1 CSV 格式

第一行为表头，必需字段：

```
testcase_name,op_name,stc_input_dtypes,stc_input_ori_formats,stc_inputs,output_dtypes,stc_outputs,stc_input_formats,output_formats,dyn_inputs,dyn_input_dtypes,dyn_outputs,dyn_input_formats,precision_tolerances,input_data_ranges,absolute_precision
```

| 字段 | 说明 | 示例 |
|------|------|------|
| `testcase_name` | 用例名（唯一标识） | `add_test_01` |
| `op_name` | 算子名（对应 CANN 内置算子或自定义算子名） | `add` |
| `stc_input_dtypes` | 输入数据类型（Python tuple 字符串） | `"('float32',)"` |
| `stc_input_ori_formats` | 输入原始格式 | `"('ND',)"` |
| `stc_inputs` | 静态 shape（Python tuple of tuples） | `"((128, 1024), (1, 1024))"` |
| `output_dtypes` | 输出数据类型 | `"('float32',)"` |
| `stc_outputs` | 输出 shape | `"((128, 1024),)"` |
| `stc_input_formats` | 输入计算格式 | `"('ND',)"` |
| `output_formats` | 输出格式 | `"('ND',)"` |
| `dyn_inputs` | 动态 shape（-1 表示动态维度） | `"((-1, -1), (-1, -1))"` |
| `dyn_input_dtypes` | 动态输入数据类型 | `"('float32',)"` |
| `dyn_outputs` | 动态输出 shape | `"((-1, -1),)"` |
| `dyn_input_formats` | 动态输入格式 | `"('ND',)"` |
| `precision_tolerances` | 精度容差 (rtol, atol) | `"((0,0),)"` |
| `input_data_ranges` | 输入数据生成范围 (min, max) | `"((0, 1), (-1, 1))"` |
| `absolute_precision` | 绝对精度阈值 | `1.00E-08` |

### 4.2 示例 CSV 文件

创建 `my_test.csv`：

```csv
testcase_name,op_name,stc_input_dtypes,stc_input_ori_formats,stc_inputs,output_dtypes,stc_outputs,stc_input_formats,output_formats,dyn_inputs,dyn_input_dtypes,dyn_outputs,dyn_input_formats,precision_tolerances,input_data_ranges,absolute_precision
add_int8_small,add,"('int8',)","('ND',)","((8,), (8,))","('int8',)","((8,),)","('ND',)","('ND',)","((-1,), (-1,))","('int8',)","((-1,),)","('ND',)","((0,0),)","((-10, -2), (0, 1))",0.00E+00
add_fp32_medium,add,"('float32',)","('ND',)","((128, 1024), (1, 1024))","('float32',)","((128, 1024),)","('ND',)","('ND',)","((-1, -1), (-1, -1))","('float32',)","((-1, -1),)","('ND',)",,"((0, 0), (-0.001, 0))",1.00E-08
```

### 4.3 使用预置用例

TTK 自带约 302 个算子的预置用例，无需手写 CSV：

```bash
ls {workspace_root}/opstest/tbetoolkits/examples/case_store/op/
# 输出: abs.csv  add.csv  softmax.csv  ...
```

---

## Step 5: 运行仿真

### 5.1 设置环境

```bash
# 1. 加载 CANN 环境变量
source ${ASCEND_HOME_PATH}/bin/setenv.bash

# 2. 禁用 torch_npu 自动加载（仿真模式必须）
export TORCH_DEVICE_BACKEND_AUTOLOAD=0

# 3. 进入 TTK 目录
cd {workspace_root}/opstest/tbetoolkits
```

**`TORCH_DEVICE_BACKEND_AUTOLOAD=0` 的作用**：阻止 PyTorch 自动加载 `torch_npu` 扩展。仿真模式下没有真实 NPU 驱动，如果 torch_npu 尝试初始化会报 `undefined symbol rtResetXpuDevice` 错误。

### 5.2 运行命令

```bash
# 基本仿真命令格式
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh <csv_file> --1982model --model-download=false -s -d=false

# 参数说明：
#   <csv_file>             测试用例 CSV 文件路径
#   --1982model            启用 Ascend910D1 (A5) ESL 仿真模式
#   --model-download=false 跳过仿真器在线下载（本地已安装）
#   -s                     启用静态 shape 测试
#   -d=false               禁用动态 shape 测试（仿真模式下建议只跑静态以节省时间）
```

### 5.3 运行示例

```bash
cd {workspace_root}/opstest/tbetoolkits

# 示例 1: 跑预置 add 算子，只跑 add_fpga 用例
source ${ASCEND_HOME_PATH}/bin/setenv.bash
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh \
    examples/case_store/op/add.csv \
    --1982model --model-download=false \
    -s -d=false \
    -t=add_fpga

# 示例 2: 跑 add.csv 中所有用例
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh \
    examples/case_store/op/add.csv \
    --1982model --model-download=false \
    -s -d=false

# 示例 3: 跑自定义 CSV
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh \
    /path/to/my_test.csv \
    --1982model --model-download=false \
    -s -d=false

# 示例 4: 只编译不执行
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh \
    examples/case_store/op/add.csv \
    --co

# 示例 5: 导出输入输出数据
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh \
    examples/case_store/op/add.csv \
    --1982model --model-download=false \
    -s -d=false --dump
```

### 5.4 常用参数速查

| 参数 | 说明 |
|------|------|
| `-s` / `-s=false` | 启用/禁用静态 shape 测试 |
| `-d` / `-d=false` | 启用/禁用动态 shape 测试 |
| `-t=<name>` | 指定运行某个 testcase（注意使用 `=` 连接） |
| `--ti=0,1,2` | 按索引选择用例 |
| `--co` | 仅编译不执行 |
| `--dump` | 导出输入输出数据 |
| `--no-prof` | 关闭 profiling |
| `--proc-timeout=120` | 单用例超时（秒） |
| `--model-download=false` | 跳过仿真器在线下载 |
| `--1982model` | Ascend910D1 (A5) ESL 仿真 |
| `--1982model=pv` | Ascend910D1 PV 仿真 |
| `--1980model=ca` | Ascend910A CA 仿真 |
| `--1971model` | Ascend910B2 ESL 仿真 |

---

## Step 6: 解读结果

### 6.1 终端输出

运行结束后 TTK 会打印结果摘要：

```
########################
Performance result:                Comparison result:                 Memory check:
DYN_PERF: DYN_OFF                  DYN_GOLD: DYN_OFF                  DYN_MEM: UNKNOWN
STC_PERF: (0, 0)                   STC_GOLD: 100.0%                   STC_MEM: OK
CST_PERF: CST_OFF                  CST_GOLD: CST_OFF                  CST_MEM: UNKNOWN
BIN_PERF: BIN_OFF                  BIN_GOLD: BIN_OFF                  BIN_MEM: UNKNOWN
STATUS: FAIL                       PRECISION_STATUS: PASS
########################
```

### 6.2 字段含义

| 字段 | 说明 | 仿真模式注意事项 |
|------|------|------------------|
| `PRECISION_STATUS` | **精度验证是否通过**（最重要的指标） | `PASS` = 算子逻辑正确 |
| `STC_GOLD` | 静态 shape 的 golden 对比通过率 | `100.0%` = 所有输出元素与标准答案一致 |
| `STC_MEM` | 内存越界检查 | `OK` = 无越界 |
| `STC_PERF` | 性能数据 | 仿真模式下显示 `(0, 0)` 是正常的（ESL 模式 PMU 计数器不完整） |
| `STATUS` | 综合状态 | 仿真模式下即使 `PRECISION_STATUS: PASS`，`STATUS` 也可能因 perf=0 显示 `FAIL`，**这不代表算子有问题** |

**关键判断逻辑**：
- `PRECISION_STATUS: PASS` + `STC_GOLD: 100.0%` + `STC_MEM: OK` → 算子功能正确
- `STATUS: FAIL` 但 `PRECISION_STATUS: PASS` → 仅 PMU 数据缺失，不影响正确性
- `STC_GOLD: UNSUPPORTED` → golden 参考不可用，**不等于精度通过**，需换方式验证

### 6.3 结果 CSV 文件

详细结果写入 `<input_csv>_result.csv`，与输入 CSV 同目录。

### 6.4 指令级 trace 日志

仿真会在以下目录生成每个核的指令流水日志：

```
{workspace_root}/opstest/tbetoolkits/model_results/<testcase_name>/static/log_ca/
```

文件命名规则：
```
core{N}.veccore{M}.instr_log.dump        # 向量核指令日志
core{N}.veccore{M}.instr_popped_log.dump  # 向量核出队日志
core{N}.cubecore{M}.instr_log.dump        # Cube 核指令日志
core{N}.cubecore{M}.instr_popped_log.dump # Cube 核出队日志
```

trace 日志示例（每行一条指令，含 cycle、PC、指令类型、操作数）：
```
[info] [00005903] (PC: 0x9003b4f000) SCALAR : (Binary: 0x02004880) (ID: 000896) MOV_XD_SPR XD:X0=..., SPR:PARA_BASE
[info] [00005907] (PC: 0x9003b4f00c) SCALAR : (Binary: 0x073aff20) (ID: 000899) MOV_XD_IMM XD:X29=0xff20, IMM:0xff20
```

字段说明：
- `[00005903]` — 仿真 cycle 数
- `(PC: 0x...)` — 程序计数器地址
- `SCALAR` / `VECTOR` / `MTE` — 指令流水线类型
- `(ID: 000896)` — 指令序号
- 之后为指令助记符和操作数

---

## 完整一键脚本

将以上所有步骤合并为可直接执行的脚本：

```bash
#!/bin/bash
# ttk_a5_sim.sh — 一键搭建并运行 A5 仿真
set -euo pipefail

ASCEND_HOME="${ASCEND_HOME_PATH:-/home/developer/Ascend/cann-9.0.0}"
TTK_DIR="{workspace_root}/opstest/tbetoolkits"
DOCKER_IMAGE="swr.cn-north-4.myhuaweicloud.com/ci_cann/ubuntu24.04_arm:Devloper-A5-v1.1"
CONTAINER_CANN="/home/developer/Ascend/cann-9.0.0"
ARCH=$(uname -m)
ARCH_DIR="${ARCH}-linux"
HOST_SIM_DIR="${ASCEND_HOME}/${ARCH_DIR}/simulator"
HOST_LIB_DIR="${ASCEND_HOME}/${ARCH_DIR}/lib64"

echo "=== Step 1: 检查 CANN ==="
if [ ! -f "${ASCEND_HOME}/bin/setenv.bash" ]; then
    echo "[ERROR] CANN 未安装: ${ASCEND_HOME}"
    exit 1
fi
echo "[OK] CANN: ${ASCEND_HOME}"

echo "=== Step 2: 检查 TTK ==="
if [ ! -f "${TTK_DIR}/run.sh" ]; then
    echo "[ERROR] TTK 未安装: ${TTK_DIR}"
    exit 1
fi
echo "[OK] TTK: ${TTK_DIR}"

echo "=== Step 3: 安装仿真器 ==="
if [ -f "${HOST_SIM_DIR}/dav_3510/camodel/libruntime_camodel.so" ]; then
    echo "[OK] 仿真器已安装"
else
    echo "[INSTALL] 从 Docker 镜像提取仿真器..."
    sudo docker pull "${DOCKER_IMAGE}"
    sudo mkdir -p "${HOST_SIM_DIR}"
    sudo docker run --rm "${DOCKER_IMAGE}" \
        bash -c "cd ${CONTAINER_CANN}/${ARCH_DIR} && tar cf - simulator/" \
        | sudo tar xf - -C "${ASCEND_HOME}/${ARCH_DIR}/"
    echo "[OK] 仿真器已安装"
fi

# 确保软链接
if [ ! -e "${HOST_SIM_DIR}/Ascend950PR_9599" ]; then
    sudo ln -sf dav_3510 "${HOST_SIM_DIR}/Ascend950PR_9599"
fi

# 补全基础库
for lib in libplatform.so libmmpa.so libc_sec.so libascend_watchdog.so libunified_dlog.so; do
    if [ ! -f "${HOST_LIB_DIR}/${lib}" ]; then
        echo "[EXTRACT] 提取缺失的 ${lib}..."
        sudo docker run --rm "${DOCKER_IMAGE}" \
            bash -c "cd ${CONTAINER_CANN}/${ARCH_DIR} && tar cf - lib64/${lib} 2>/dev/null" \
            | sudo tar xf - -C "${ASCEND_HOME}/${ARCH_DIR}/"
    fi
done

sudo chmod -R a+rX "${HOST_SIM_DIR}/"

echo "=== Step 4: 验证 ==="
LD_LIBRARY_PATH="${HOST_LIB_DIR}:${HOST_SIM_DIR}/dav_3510/camodel" \
    ldd "${HOST_SIM_DIR}/dav_3510/camodel/libruntime_camodel.so" 2>&1 | grep "not found" && {
    echo "[WARN] 存在未解析的库依赖"
} || echo "[OK] 所有依赖已解析"

echo "=== Step 5: 运行仿真 ==="
source "${ASCEND_HOME}/bin/setenv.bash"
export TORCH_DEVICE_BACKEND_AUTOLOAD=0
cd "${TTK_DIR}"

CSV="${1:-examples/case_store/op/add.csv}"
TESTCASE="${2:-}"

CMD="bash run.sh ${CSV} --1982model --model-download=false -s -d=false"
if [ -n "${TESTCASE}" ]; then
    CMD="${CMD} -t=${TESTCASE}"
fi

echo "[RUN] ${CMD}"
eval "${CMD}"
```

用法：

```bash
# 跑预置 add 算子
bash ttk_a5_sim.sh

# 跑指定算子和用例
bash ttk_a5_sim.sh examples/case_store/op/abs.csv abs_sample_0

# 跑自定义 CSV
bash ttk_a5_sim.sh /path/to/my_test.csv
```

---

## 故障排查

| 症状 | 原因 | 解决方案 |
|------|------|---------|
| `libruntime_camodel.so: cannot open shared object` | 仿真器未安装 | 执行 Step 3 安装仿真器 |
| `Ascend950PR_9599 目录不存在` | 软链接缺失 | `ln -sf dav_3510 $ASCEND_HOME_PATH/<arch>-linux/simulator/Ascend950PR_9599` |
| `torch_npu ImportError: undefined symbol rtResetXpuDevice` | torch_npu 尝试加载真机驱动 | `export TORCH_DEVICE_BACKEND_AUTOLOAD=0` |
| `Please specify name for testcase` | `-t` 参数格式错误 | 使用 `-t=name` 而非 `-t name` |
| `STC_PERF: (0, 0)` 但 `PRECISION_STATUS: PASS` | ESL 模式 PMU 不完整 | 正常现象，精度已通过 |
| `STATUS: FAIL` 但 `PRECISION_STATUS: PASS` | perf=0 导致综合状态 FAIL | 精度验证已通过，可忽略 STATUS |
| `STC_GOLD: UNSUPPORTED` | golden 数据不支持该算子/dtype | **不等于精度通过**，需其他方式验证 |
| `ldd` 报 `xxx.so not found` | 基础依赖库缺失 | 从 Docker 镜像额外提取对应 .so 到 `lib64/` |
| 仿真极慢/卡死 | shape 过大 | 仿真是 cycle-accurate 的，大 shape 非常慢；先用小 shape 验证 |

---

## 附录：不同平台的仿真参数

| 平台 | TTK 参数 | 仿真器目录 | 说明 |
|------|---------|-----------|------|
| Ascend910D1 (A5) ESL | `--1982model` | `dav_3510/camodel/` | 最常用，cycle-accurate |
| Ascend910D1 (A5) PV | `--1982model=pv` | `dav_3510/camodel/` | 性能模型（更快但非 bit-accurate） |
| Ascend910A CA | `--1980model=ca` | `dav_1001/` | 旧平台 CA 仿真 |
| Ascend910A PEM | `--1980model` | `dav_1001/` | 旧平台 PEM 仿真 |
| Ascend910B2 ESL | `--1971model` | `dav_2201/` | 910B 平台 ESL 仿真 |
