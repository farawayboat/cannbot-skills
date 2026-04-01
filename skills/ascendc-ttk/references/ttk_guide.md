# TTK 算子测试详细指南

## 1. 运行模式

### 真机模式 (ASCEND_ONBOARD)

在真实 NPU 硬件上编译并执行算子。TTK 通过驱动自动检测 SoC 平台。

**特点**：
- 不需要 `--model` 参数，TTK 默认进入 ONBOARD 模式
- 自动检测设备平台（如 Ascend910B3、Ascend910B2 等）
- `STC_PERF` 输出为实际执行耗时（微秒 μs），非 cycle 数
- 需要 NPU 驱动和设备可用
- 支持 `--device-whitelist` / `--device-blacklist`（使用 TTK 内部索引，从 0 开始）

**注意**：TTK 设备索引与 `npu-smi` 显示的 NPU ID 不同。如系统只有 NPU #5 一块设备，TTK 内部索引为 0。不指定 whitelist 即可自动使用所有可用设备。

### 仿真模式 (ESLMODEL / CAMODEL / PEMMODEL / PVMODEL)

通过 `--model` 参数指定仿真器，在无 NPU 环境下进行仿真。

| 模式 | 参数 | MODE 枚举 | 平台 | 仿真器路径 |
|------|------|----------|------|-----------|
| ESL | `--1982model` | ASCEND_ESLMODEL | Ascend910D1 | `Ascend950PR_9599/camodel/` |
| PV | `--1982model=pv` | ASCEND_PVMODEL | Ascend910D1 | `Ascend950PR_9599/camodel/` |
| CA | `--1980model=ca` | ASCEND_CAMODEL | Ascend910A | `Ascend910A/lib/` |
| PEM | `--1980model` | ASCEND_PEMMODEL | Ascend910A | `Ascend910A/lib/` |
| ESL | `--1971model` | ASCEND_ESLMODEL | Ascend910B2 | `Ascend910B2/lib/` |

**特点**：
- `STC_PERF` 输出为仿真 cycle 数
- ESL 模式可获取指令级 trace 日志和 PMU 计数器
- 需要 `--model-download=false`（已本地安装仿真器时跳过下载）

## 2. CSV 测试用例格式

### 必填字段

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `testcase_name` | string | 用例唯一名称 | `add_fp32_test` |
| `op_name` | string | 算子名称（小写） | `add` |
| `stc_input_dtypes` | tuple str | 输入数据类型 | `"('float32',)"` |
| `stc_input_ori_formats` | tuple str | 原始数据格式 | `"('ND',)"` |
| `stc_inputs` | tuple of tuples | 静态输入 shape | `"((128, 1024), (1, 1024))"` |
| `output_dtypes` | tuple str | 输出数据类型 | `"('float32',)"` |
| `stc_outputs` | tuple of tuples | 静态输出 shape | `"((128, 1024),)"` |
| `stc_input_formats` | tuple str | 输入存储格式 | `"('ND',)"` |
| `output_formats` | tuple str | 输出存储格式 | `"('ND',)"` |

### 动态 shape 字段

| 字段 | 说明 | 示例 |
|------|------|------|
| `dyn_inputs` | 动态输入 shape（-1 表示动态维） | `"((-1, -1), (-1, -1))"` |
| `dyn_input_dtypes` | 动态输入 dtype | `"('float32',)"` |
| `dyn_outputs` | 动态输出 shape | `"((-1, -1),)"` |
| `dyn_input_formats` | 动态输入格式 | `"('ND',)"` |

### 进阶字段

| 字段 | 说明 | 示例 |
|------|------|------|
| `other_compilation_params` | 算子编译/tiling 参数（Python dict 字符串） | `"{'mode': 0, 'block_size': 32}"` |

`other_compilation_params` 传递给算子的 tiling 函数和 golden 函数，用于控制算子行为。具体 key 由算子自身定义，常见模式：
- `mode` — 算子工作模式（整数枚举）
- `dst_type` — 输出数据类型编号（35 = DT_FLOAT8_E5M2, 36 = DT_FLOAT8_E4M3FN）
- 自定义 key — 各算子按需定义（如 block_size、axis、epsilon 等）

### 可选字段

| 字段 | 说明 | 默认值 |
|------|------|--------|
| `precision_tolerances` | 精度容差 `(rtol, atol)` per output | 自动 |
| `input_data_ranges` | 输入数据范围 `(min, max)` per input | 自动 |
| `absolute_precision` | 绝对精度阈值 | `1.00E-08` |

### 数据格式说明

- 所有 tuple 字段用 Python tuple 语法表示，外层用双引号包裹
- dtype 只需写一个即表示所有输入/输出共用该类型
- 支持的 dtype: `float16`, `float32`, `bfloat16`, `int8`, `int16`, `int32`, `int64`, `complex64`, `bool`, `float8_e4m3fn`, `float8_e5m2`, `float8_e8m0`
- 支持的 format: `ND`, `NCHW`, `NHWC`, `NC1HWC0`, `FRACTAL_NZ`, `FRACTAL_Z`

## 3. 结果字段完整说明

### 性能结果（Performance result）

| 字段 | 真机模式 | 仿真模式 |
|------|---------|---------|
| `DYN_PERF` | 动态 shape 耗时（μs） | 动态 shape cycle 数 |
| `STC_PERF` | 静态 shape 耗时（μs） | 静态 shape cycle 数 |
| `CST_PERF` | const shape 耗时（μs） | const shape cycle 数 |
| `BIN_PERF` | binary 模式耗时（μs） | binary 模式 cycle 数 |

### 精度结果（Comparison result）

| 字段 | 含义 |
|------|------|
| `DYN_GOLD` | 动态 shape golden 对比通过率 |
| `STC_GOLD` | 静态 shape golden 对比通过率 |
| `CST_GOLD` | const shape golden 对比通过率 |
| `BIN_GOLD` | binary 模式 golden 对比通过率 |

### 内存检查（Memory check）

| 字段 | 含义 |
|------|------|
| `DYN_MEM` | 动态 shape 越界检查 |
| `STC_MEM` | 静态 shape 越界检查 |
| `CST_MEM` | const shape 越界检查 |
| `BIN_MEM` | binary 模式越界检查 |

### 状态码

| 状态 | 说明 |
|------|------|
| `PASS` | 全部通过 |
| `FAIL` | 部分检查未通过 |
| `COMPILE_FAILURE` | 编译失败 |
| `INPUT_GEN_FAILURE` | 输入数据生成失败 |
| `TIMEOUT` | 超时 |
| `*_OFF` | 该模式未启用 |
| `UNKNOWN` | 未执行 |

### PMU 计数器（仿真模式 AIC_PMU）

| 字段 | 含义 |
|------|------|
| `TOTAL` | 算子总 cycle 数 |
| `VECTOR` | 向量单元繁忙 cycle |
| `CUBE` | Cube 单元繁忙 cycle |
| `SCALAR` | 标量单元繁忙 cycle |
| `MTE1` | MTE1 (L1→UB) 繁忙 cycle |
| `MTE2` | MTE2 (GM→L1/UB) 繁忙 cycle |
| `MTE3` | MTE3 (UB→GM) 繁忙 cycle |
| `FIXPIPE` | FixPipe 繁忙 cycle |

## 4. 仿真器路径解析

TTK 的 `instance_refactor.py` 按以下规则拼接仿真器路径：

```python
asc_home_path = os.getenv('ASCEND_HOME_PATH')
arch_dir = platform.uname()[-1] + "-linux"   # aarch64-linux
simplat = switches.dev_plat                    # e.g. "Ascend910D1"
simver = "lib"                                 # default

# Special mapping for Ascend910D1
if simplat == "Ascend910D1":
    simplat = "Ascend950PR_9599"
    simver = "camodel"

sim_dir = os.path.join(asc_home_path, arch_dir, "simulator", simplat, simver)
# → /home/developer/Ascend/cann-9.0.0/aarch64-linux/simulator/Ascend950PR_9599/camodel
```

仿真器目录下的关键文件：
- `libruntime_camodel.so` — RTS 运行时（被 TTK 的 RTSInterface 加载）
- `libnpu_drv_camodel.so` — NPU 驱动仿真
- `libpem_davinci.so` — PEM DaVinci 仿真核心（~31MB）
- `libEslTop.so` + `libEslTop_Unions.so` — ESL 顶层
- `sim` — 仿真器可执行文件

## 5. 环境变量速查

| 变量 | 用途 | 推荐值 |
|------|------|--------|
| `ASCEND_HOME_PATH` | CANN 安装根目录 | `/home/developer/Ascend/cann-9.0.0` |
| `ASCEND_OPP_PATH` | 算子包路径 | `$ASCEND_HOME_PATH/opp` |
| `TORCH_DEVICE_BACKEND_AUTOLOAD` | 禁用 torch_npu 自动加载 | `0` |
| `ASCEND_GLOBAL_LOG_LEVEL` | 日志级别 | `3`(error), `1`(info), `0`(debug) |
| `ASCEND_SLOG_PRINT_TO_STDOUT` | 日志输出到 stdout | `1` |
| `PYTHONPATH` | Golden 函数搜索路径 | `{workspace_root}/opstest/tbetoolkits:$PYTHONPATH` |
| `ASCEND_CUSTOM_OPP_PATH` | 自定义算子包路径（vendor 模式） | 值**不可含 `:`** |

## 6. 预置测试用例

TTK 自带大量算子的预置测试用例：

```
{workspace_root}/opstest/tbetoolkits/examples/case_store/op/
├── add.csv
├── mul.csv
├── sub.csv
├── div.csv
├── relu.csv
├── softmax.csv
├── layer_norm.csv
├── conv2d.csv
├── matmul.csv
├── ... (100+ 算子)
```

使用示例：
```bash
# 真机
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh examples/case_store/op/add.csv -s -t=add_example_02

# 仿真
TORCH_DEVICE_BACKEND_AUTOLOAD=0 bash run.sh examples/case_store/op/add.csv --1982model --model-download=false -s -t=add_example_02
```

## 7. 指令级 Trace 日志格式

仿真模式在以下目录生成每个核的指令流水日志：

```
{workspace_root}/opstest/tbetoolkits/model_results/<testcase_name>/static/log_ca/
```

文件命名规则：
- `core{N}.veccore{M}.instr_log.dump` — 向量核指令日志
- `core{N}.veccore{M}.instr_popped_log.dump` — 向量核出队日志
- `core{N}.cubecore{M}.instr_log.dump` — Cube 核指令日志
- `core{N}.cubecore{M}.instr_popped_log.dump` — Cube 核出队日志

Trace 日志每行一条指令，格式：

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

## 8. 仿真器目录结构

```
$ASCEND_HOME_PATH/aarch64-linux/simulator/
├── dav_3510/                      # A5 (Ascend950) 仿真器
│   ├── camodel/                   # CA 模型库（约 50 个 .so）
│   │   ├── libruntime_camodel.so  # (22MB) 核心仿真 runtime
│   │   ├── libpem_davinci.so      # (35MB) 指令级精确仿真器
│   │   ├── libruntime_cmodel.so   # C-model runtime
│   │   ├── libstars.so            # STARS 任务调度
│   │   ├── libUB.so               # Unified Buffer
│   │   ├── libMATA.so             # 内存地址转换
│   │   ├── libSoC.so              # SoC 顶层
│   │   └── ...
│   ├── lib/                       # 辅助模型库
│   │   ├── libmodel_top.so
│   │   ├── libffts_model.so
│   │   └── ...
│   └── conf/                      # 仿真器配置文件
│       ├── 1982_cloud_config.toml
│       ├── Ascend950pr_9599_sim.toml
│       └── ...
├── Ascend950PR_9599 -> dav_3510   # TTK 寻址用软链接（关键！）
├── dav_1001/                      # Ascend910A 仿真器
├── dav_2201/                      # Ascend910B 仿真器
└── dav_5102/                      # MC62CM12AA 仿真器
```

## 9. Golden 函数开发

Golden 函数位于 `{workspace_root}/opstest/tbetoolkits/tbetoolkits/user_defined_modules/op/golden_funcs/`。

基本模板：

```python
from tbetoolkits.user_defined_modules.op.golden_funcs import register_golden

@register_golden(["<op_name>"])
def calc_expect(input_tensors, output_tensors, compile_info, case_info):
    """
    Args:
        input_tensors: list of numpy arrays (输入数据)
        output_tensors: list of numpy arrays (预分配的输出空间)
        compile_info: dict (来自 other_compilation_params)
        case_info: dict (用例元数据)
    Returns:
        list of numpy arrays (期望输出)
    """
    # 实现算子的 Python 参考逻辑
    ...
    return [result_tensor_0, result_tensor_1]
```

注意：
- `op_name` 必须与 CSV 中的 `op_name` 列完全一致
- 必须在 `__init__.py` 中 `from . import <op_name>`
- 运行时需设置 `PYTHONPATH` 包含 TTK 根目录
