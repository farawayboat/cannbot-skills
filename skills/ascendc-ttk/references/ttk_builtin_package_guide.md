# 整包编译 + TTK 仿真执行指南

以 `partial_rotary_mul_dynamic_mx_quant` (ascend950) 为例，记录从编译整包到 TTK 仿真精度验证的完整流程。

## 环境信息

| 项目 | 值 |
|------|-----|
| CANN | `$ASCEND_HOME_PATH/` |
| 仿真器 | `$ASCEND_HOME_PATH/aarch64-linux/simulator/Ascend950PR_9599/camodel` |
| TTK | `{workspace_root}/opstest/tbetoolkits/` (v2.7.3) |
| 算子仓 | `{workspace_root}/ops-transformer/` |
| Golden | `{workspace_root}/opstest/tbetoolkits/tbetoolkits/user_defined_modules/op/golden_funcs/` |
| 平台 | Ascend910D1 (ESL 仿真 ascend950) |

## 0. 前置：确认仿真器已搭建

```bash
ls $ASCEND_HOME_PATH/aarch64-linux/simulator/Ascend950PR_9599/camodel/
# 应有 libruntime_camodel.so 等约 50 个 .so
```

如未搭建，参考同目录下的 `ttk_simulation_setup_guide.md`。

## 1. 编译整包

### 1.1 设置 CANN 环境

```bash
source $ASCEND_HOME_PATH/bin/setenv.bash
```

### 1.2 两种编译方式

**方式 A：整包编译（编译仓库下所有算子）**

```bash
cd {workspace_root}/ops-transformer
bash build.sh --pkg --soc=ascend950 -j16
```

- 不带 `--ops` 和 `--vendor_name`，CMake 变量 `ENABLE_BUILT_IN=TRUE`
- 产物安装路径：`opp/built-in/`
- 编译时间较长（全部算子）
- 输出：`build_out/cann-950-ops-transformer_9.0.0_linux-aarch64.run`

**方式 B：单算子编译到 built-in 路径（需 build.sh 已添加 --built-in 标志）**

```bash
cd {workspace_root}/ops-transformer
bash build.sh --pkg --ops=partial_rotary_mul_dynamic_mx_quant --soc=ascend950 --built-in -j16
```

- `--ops` 指定单算子，`--built-in` 强制安装到 `opp/built-in/`
- 编译时间短
- 注意：`--built-in` 标志是额外修改 build.sh 后才有的（修改了 `ENABLE_BUILT_IN_OVERRIDE` 逻辑）

### 1.3 验证编译产物

```bash
# 检查 .run 包是否生成
ls -la build_out/*.run

# 检查包内容是否包含目标算子
bash build_out/cann-950-ops-transformer_9.0.0_linux-aarch64.run --noexec --target /tmp/pkg_check
find /tmp/pkg_check -name "*partial_rotary*" | head -10
rm -rf /tmp/pkg_check
```

## 2. 安装整包到 CANN

```bash
bash build_out/cann-950-ops-transformer_9.0.0_linux-aarch64.run \
    --install-path=$ASCEND_HOME_PATH \
    --quiet
```

### 2.1 验证安装结果

```bash
# 检查 kernel binary
ls $ASCEND_HOME_PATH/opp/built-in/op_impl/ai_core/tbe/kernel/ascend950/partial_rotary_mul_dynamic_mx_quant/

# 检查 dynamic impl（TTK -d 模式必需）
ls $ASCEND_HOME_PATH/opp/built-in/op_impl/ai_core/tbe/impl/ops_transformer/dynamic/partial_rotary_mul_dynamic_mx_quant.py
```

如果 dynamic impl 不存在，TTK 会报 `DYN_OPERATOR_NOT_FOUND`。需要手动复制：

```bash
cp {workspace_root}/ops-transformer/posembedding/partial_rotary_mul_dynamic_mx_quant/op_host/partial_rotary_mul_dynamic_mx_quant.py \
   $ASCEND_HOME_PATH/opp/built-in/op_impl/ai_core/tbe/impl/ops_transformer/dynamic/partial_rotary_mul_dynamic_mx_quant.py
```

## 3. 准备 Golden 函数

TTK 需要在 `tbetoolkits/user_defined_modules/op/golden_funcs/` 下有对应的 golden 函数。

### 3.1 检查 golden 是否存在

```bash
ls {workspace_root}/opstest/tbetoolkits/tbetoolkits/user_defined_modules/op/golden_funcs/partial_rotary_mul_dynamic_mx_quant.py
```

### 3.2 检查 golden 是否已注册

```bash
grep "partial_rotary_mul_dynamic_mx_quant" \
    {workspace_root}/opstest/tbetoolkits/tbetoolkits/user_defined_modules/op/golden_funcs/__init__.py
```

应有：`from . import partial_rotary_mul_dynamic_mx_quant`

Golden 函数通过 `@register_golden(["partial_rotary_mul_dynamic_mx_quant"])` 装饰器注册，
op_name 必须与 CSV 中的 `op_name` 列完全一致。

## 4. 准备 TTK 测试用例 CSV

### 4.1 CSV 位置

```
ops-transformer/posembedding/partial_rotary_mul_dynamic_mx_quant/tests/ttk_testcases.csv
```

### 4.2 CSV 格式说明

关键列：

| 列名 | 说明 | 示例 |
|------|------|------|
| `testcase_name` | 用例唯一名 | `rope_quant_fp16_e4m3_small` |
| `op_name` | 算子名（必须与 golden 注册名一致） | `partial_rotary_mul_dynamic_mx_quant` |
| `stc_input_dtypes` | 静态输入数据类型 | `('float16', 'float16', 'float16')` |
| `other_compilation_params` | 算子编译参数（传入 tiling/golden） | `{'mode': 0, 'partial_slice': [0, 0], 'dst_type': 36}` |
| `stc_inputs` | 静态输入 shape | `((1, 32, 2, 64), (1, 32, 1, 64), (1, 32, 1, 64))` |
| `output_dtypes` | 输出数据类型 | `('float8_e4m3fn', 'float8_e8m0')` |
| `stc_outputs` | 输出 shape | `((1, 32, 2, 64), (1, 32, 2, 1, 2))` |
| `dyn_inputs` | 动态 shape（-1 表示动态维） | `((-1, -1, -1, -1), ...)` |
| `input_data_ranges` | 输入数据范围 | `((-1, 1), (-1, 1), (-1, 1))` |
| `precision_tolerances` | 精度容差 (rtol, atol) per output | `((0.1, 0.1), (0.1, 0.1))` |
| `absolute_precision` | 绝对精度阈值 | `1.00E-01` |

### 4.3 dst_type 常量

| 值 | 含义 |
|----|------|
| 35 | DT_FLOAT8_E5M2 |
| 36 | DT_FLOAT8_E4M3FN |

### 4.4 示例用例

```csv
rope_quant_fp16_e4m3_small,partial_rotary_mul_dynamic_mx_quant,"('float16', 'float16', 'float16')","{'mode': 0, 'partial_slice': [0, 0], 'dst_type': 36}","((1, 32, 2, 64), (1, 32, 1, 64), (1, 32, 1, 64))","('float8_e4m3fn', 'float8_e8m0')","((1, 32, 2, 64), (1, 32, 2, 1, 2))","('ND',)","('ND',)","((-1, -1, -1, -1), (-1, -1, -1, -1), (-1, -1, -1, -1))","('float16', 'float16', 'float16')","((-1, -1, -1, -1), (-1, -1, -1, -1, -1))","('ND',)","((-1, 1), (-1, 1), (-1, 1))",,"((0.1, 0.1), (0.1, 0.1))",1.00E-01
```

## 5. 运行 TTK

### 5.1 完整执行命令

```bash
# 设置 CANN 环境
source $ASCEND_HOME_PATH/bin/setenv.bash

# 设置 TTK PYTHONPATH（golden 函数依赖）
export PYTHONPATH={workspace_root}/opstest/tbetoolkits:$PYTHONPATH

# 进入 TTK 目录
cd {workspace_root}/opstest/tbetoolkits

# 执行 TTK
bash run.sh <csv_path> --1982model -d -s=false --model-download=false
```

### 5.2 参数说明

| 参数 | 说明 |
|------|------|
| `<csv_path>` | CSV 测试用例文件的绝对路径 |
| `--1982model` | 使用 ESL 仿真模型（非真机） |
| `-d` | 启用 dynamic shape 模式 |
| `-s=false` | 禁用 static shape 模式 |
| `--model-download=false` | 不自动下载仿真模型 |

### 5.3 实际执行示例

**跑全部 5 个用例：**
```bash
cd {workspace_root}/opstest/tbetoolkits
source $ASCEND_HOME_PATH/bin/setenv.bash
export PYTHONPATH={workspace_root}/opstest/tbetoolkits:$PYTHONPATH

bash run.sh {workspace_root}/ops-transformer/posembedding/partial_rotary_mul_dynamic_mx_quant/tests/ttk_testcases.csv \
    --1982model -d -s=false --model-download=false
```

**跑单个用例（避免并行 OOM）：**
```bash
# 先提取单个用例到临时 CSV
head -1 ttk_testcases.csv > /tmp/ttk_single.csv
grep "rope_quant_fp16_e4m3_small" ttk_testcases.csv >> /tmp/ttk_single.csv

# 执行
bash run.sh /tmp/ttk_single.csv --1982model -d -s=false --model-download=false
```

## 6. 结果查看

### 6.1 结果 CSV

TTK 自动生成 `*_result.csv`，与输入 CSV 同目录：

```bash
cat {workspace_root}/ops-transformer/posembedding/partial_rotary_mul_dynamic_mx_quant/tests/ttk_testcases_result.csv
```

### 6.2 关键结果字段

| 字段 | 含义 | 正常值 |
|------|------|--------|
| `dyn_precision` | 动态 shape 精度 | `100.0%,100%`（两个 output） |
| `precision_status` | 精度总状态 | `PASS` |
| `memory_oob_status` | 内存越界检查 | `PASS` (`OK,OK,OK`) |
| `perf_status` | 性能状态 | ESL 仿真下通常为 `FAIL`（PMU 不可用） |
| `dyn_name` | 编译出的 kernel 名 | `dyn_op_xxx` |
| `dyn_block_dim` | 使用的 block 数 | 如 `32`, `64` |

### 6.3 日志文件

```bash
# 主日志
cat {workspace_root}/opstest/tbetoolkits/tbetoolkits-info.log

# 精度对比详情
cat {workspace_root}/opstest/tbetoolkits/tbetoolkits-compare.log

# 告警
cat {workspace_root}/opstest/tbetoolkits/tbetoolkits-warning.log

# 错误
cat {workspace_root}/opstest/tbetoolkits/tbetoolkits-error.log

# 单个用例的编译日志
ls {workspace_root}/opstest/tbetoolkits/kernel_meta/dyn_op_*.log
```

## 7. 已知问题与注意事项

### 7.1 并行 OOM (code -9)

5 个用例并行仿真时可能被系统 OOM killer 杀掉（exit code -9）。TTK 日志中表现为：

```
[WARNING] Process xxx exited unexpectedly with code -9
```

result CSV 中所有字段显示 `PROFILE_CRASH`。

**解决方案**：减少并行数或逐个跑。TTK 暂不支持直接指定并行进程数，可通过拆分 CSV 解决。

### 7.2 DYN_OPERATOR_NOT_FOUND

TTK `-d` 模式找不到算子的 dynamic impl `.py` 文件。

**原因**：整包安装时 dynamic impl 安装在 `opp/built-in/op_impl/ai_core/tbe/impl/ops_transformer/dynamic/` 下，
而非 TTK 默认搜索的 `opp/built-in/op_impl/ai_core/tbe/dynamic/` 路径。

**解决方案**：确认 dynamic impl 文件存在于正确路径（见第 2.1 节）。

### 7.3 STATUS: FAIL vs PRECISION_STATUS: PASS

ESL 仿真模型不返回 PMU cycle 计数，导致 `DYN_PERF: (0, 0)`。TTK 综合状态 `STATUS` 会标记 `FAIL`，
但精度状态 `PRECISION_STATUS` 独立为 `PASS`。**精度通过看 `PRECISION_STATUS`，不看 `STATUS`。**

### 7.4 precision_tolerances 宽松度

默认 CSV 模板使用 `(0.1, 0.1)` 容差（10%）。对于 FP8 量化算子，如需严格验证，
应使用更紧的容差或采用 `verify_recipe.py` 的逐字节对比方案。

### 7.5 环境噪音 Warning

以下 warning 均为正常环境噪音，不影响结果：
- `golden function of xxx has already been registered` — TTK 内置 golden 重复注册
- `no l3 cache / no media unit / no dvpp unit / no gpu unit` — ESL 仿真不模拟这些单元
- `Fail reading DDR checkpoints` — 仿真初始化正常
- `UNKNOWN KEY 'TIMEOUT_SID_ENBALE'` — 仿真器配置文件拼写错误（ENBALE→ENABLE）
- `open top case toml file fail` — 性能 toml 缺失

## 8. 整包 vs 自定义包对比

| | 整包 (built-in) | 自定义包 (vendor) |
|---|---|---|
| 编译命令 | `build.sh --pkg --soc=xxx` | `build.sh --pkg --ops=xxx --soc=xxx` |
| CMake 变量 | `ENABLE_BUILT_IN=TRUE` | `ENABLE_BUILT_IN=FALSE` |
| 安装路径 | `opp/built-in/` | `opp/vendors/customize/` |
| TTK 加载 | 默认可加载 | 需确认 vendor 路径在 TTK 搜索范围内 |
| 编译范围 | 仓库下所有算子 | 仅指定算子 |
| 编译时间 | 长 | 短 |

## 附录：环境变量速查

```bash
# CANN 环境初始化（设置 ASCEND_HOME_PATH, PATH, LD_LIBRARY_PATH 等）
source $ASCEND_HOME_PATH/bin/setenv.bash

# TTK golden 函数搜索路径
export PYTHONPATH={workspace_root}/opstest/tbetoolkits:$PYTHONPATH

# 仿真器库路径（setenv.bash 已包含，通常无需手动设置）
# ASCEND_HOME_PATH=$ASCEND_HOME_PATH
# LD_LIBRARY_PATH 包含 $ASCEND_HOME_PATH/lib64 等

# 如果使用 vendor 模式安装的算子，可能需要：
# export ASCEND_CUSTOM_OPP_PATH=$ASCEND_HOME_PATH/opp/vendors/customize
# 注意：ASCEND_CUSTOM_OPP_PATH 值不可含 ':' 字符
```
