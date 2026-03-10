---
name: cannsim
description: 使用 CANN Simulator (cannsim) 在 Ascend950 上仿真 AscendC 算子。用于无物理硬件时仿真测试算子、验证精度、生成指令流水线 trace 进行性能分析。触发关键词："cannsim"、"仿真"、"simulate"、"Ascend950 仿真"、"流水线 trace"、"性能流水"。
---

# CANN Simulator (cannsim)

在 Ascend950 上仿真 AscendC 算子，用于精度验证和性能分析，无需物理 NPU 硬件。

**平台限制**：cannsim **仅支持 ascend950**，模拟 Ascend950 SoC 指令集，不能用于 ascend910b 或其他平台。

## 工作流程

仿真包含以下步骤：

1. 配置 CANN 环境
2. 编译算子（目标 ascend950）
3. 安装算子包
4. 编译测试二进制
5. 运行 cannsim 仿真
6. 分析结果

## 快速开始（一键运行）

使用内置脚本执行完整流水线：

```bash
bash scripts/cannsim_run.sh --op <op_name> --repo <repo_path>
```

示例：
```bash
bash scripts/cannsim_run.sh --op add --repo <your_ops_repo>
```

参数：`--soc`、`--vendor`、`--cores`、`--skip-build`、`--skip-install`。运行 `--help` 查看详情。

> **注意**：cannsim_run.sh 基于 `build.sh` 构建体系。如果项目使用 cmake 或其他构建方式，请参考"分步执行"手动操作。

## 分步执行

### 1. 环境配置

```bash
source <CANN_PATH>/set_env.sh
```

验证：`which cannsim` 和 `which ccec` 应返回有效路径。

### 2. 编译算子

使用项目的构建系统编译算子，确保目标平台为 ascend950：

```bash
cd <repo_path>
# build.sh 方式
bash build.sh --pkg --soc=ascend950 --ops=<op_name> -j16

# 或 cmake 方式（根据项目实际情况）
# cd ops/<op_name>/build && cmake .. -DSOC=ascend950 && make -j
```

### 3. 安装算子包

```bash
# build.sh 方式会生成 .run 安装包
./build_out/*.run
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/custom_math/op_api/lib/:${LD_LIBRARY_PATH}
```

### 4. 编译测试二进制

编译生成可执行的测试程序：

```bash
# build.sh 方式
bash build.sh --run_example <op_name> eager cust

# 或手动编译测试程序（需链接 aclnn 库）
```

生成的二进制位于 `build/test_aclnn_<op_name>`。直接执行可能因硬件不匹配而失败——这是正常现象，二进制仍可用于仿真。

### 5. 运行仿真

```bash
cd build
cannsim record ./test_aclnn_<op_name> -s Ascend950 --gen-report
```

仿真耗时：约 30–90 秒，取决于算子复杂度。

### 6. 分析结果

**精度验证**：查看 `cannsim_*/cannsim.log` 中的算子输出值。

**性能流水线**：在 Chrome 浏览器中打开 `cannsim_*/report/trace_core0.json`，访问 `chrome://tracing`。使用 W/S/A/D 键导航。

多核 trace 生成：
```bash
cannsim report -e cannsim_<timestamp>_<app> -o ./report -n 'all'
```

## 关键约束

- 算子 `_def.cpp` 中必须包含 `AddConfig("ascend950", ...)`
- 仅支持单卡（device ID = 0）
- 仅支持 AI Core 计算算子（不支持 MC2/HCCL）
- 无需安装驱动或固件
- 二进制与真实 Ascend950 硬件兼容

## 参考资源

- **scripts/cannsim_run.sh**：自动化 编译→安装→仿真→报告 流水线
- **references/cannsim_guide.md**：cannsim 参数详解、输出目录结构、流水线 trace 字段、常见问题排查
