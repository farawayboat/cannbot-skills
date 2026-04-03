---
name: cann-simulator
description: Run operator simulation on Ascend950 using the CANN Simulator (cannsim). Use when the user wants to simulate, test, or profile an operator on Ascend950, verify operator precision via bit-accurate simulation, generate instruction pipeline traces for performance analysis. Triggers on "cannsim", "cannsim仿真", "cannsim record", "Ascend950仿真", "cann simulator", "cannsim trace".
---

# CANN Simulator (cannsim)

在 Ascend950 上仿真算子，用于精度验证和性能分析。支持有物理硬件和无物理硬件两种场景——无硬件时可完成 cycle-accurate 仿真验证，有硬件时可结合仿真结果做性能对比分析。

**平台限制**：cannsim **仅支持 ascend950**，模拟 Ascend950 SoC 指令集，不能用于 ascend910b 或其他平台。

## 工作流程

仿真包含以下步骤：

1. 配置 CANN 环境
2. 编译算子（目标 ascend950）
3. 安装算子包
4. 编译测试二进制
5. 运行 cannsim 仿真
6. 分析结果

## 分步执行

### 1. 环境配置

```bash
# 设置 CANN 路径（根据实际安装位置调整）
CANN=<CANN_INSTALL_PATH>
source $CANN/bin/setenv.bash
```

验证：`which cannsim` 和 `which ccec` 应返回有效路径。

### 2. 编译算子

```bash
cd <repo_path>
export ASCEND_HOME_PATH=$CANN
bash build.sh --pkg --soc=ascend950 --ops=<op_name> -j16
```

Success indicator: `[SUCCESS] Build package success!`

### 3. 安装算子包

```bash
./build_out/cann-ops-*-custom*.run --install-path=$CANN
```

安装目标路径为 `$CANN/vendors/<vendor>/`（如 `custom_nn`、`custom_math`）。

### 4. 编译测试二进制

```bash
bash build.sh --run_example <op_name> eager cust --vendor_name=custom
```

生成的二进制位于 `build/` 目录下。

### 5. 运行仿真

```bash
cd build
cannsim record ./test_aclnn_<op_name> -s Ascend950 --gen-report
```

仿真耗时约 30–90 秒，取决于算子复杂度。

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

## 常见问题

| 问题 | 可能原因 | 详情 |
|------|---------|------|
| `ERROR: 161001` | kernel binary 未正确生成或安装 | |
| `cannsim record` 报错 | 检查测试二进制是否能正常链接 | |
| 输出全零 | 算子未正确执行，检查日志中是否有 ERROR | |
| SIGSEGV / 输出乱码 | 算子 Kernel 缺少 DMA/Vector 同步 | [详细排查指南](references/cannsim_guide.md#sigsegv-崩溃与数据错误诊断) |

## 参考资源

- **references/cannsim_guide.md**: cannsim 参数详解、输出目录结构、常见问题排查
