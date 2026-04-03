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

| 问题 | 可能原因 |
|------|---------|
| `ERROR: 161001` | kernel binary 未正确生成或安装 |
| `cannsim record` 报错 | 检查测试二进制是否能正常链接 |
| 输出全零 | 算子未正确执行，检查日志中是否有 ERROR |

## ⚠️ SIGSEGV 崩溃诊断（重要）

**cannsim 仿真中的 SIGSEGV 崩溃，绝大多数情况下是算子 Kernel 代码的 bug，不是 cannsim 本身的问题。** 必须先排查算子代码，修复后重新编译安装再测试，不要直接放弃 cannsim 验证。

### 崩溃根因分类

| 崩溃特征 | 根因 | 修复方向 |
|---------|------|---------|
| **`post_tick_all_post_observers` 调用栈** | Kernel 缺少 DMA/Vector 同步屏障 | 添加 PipeBarrier 或改用 TQue |
| **`pem_aic_core::work` 调用栈** | Kernel 指令序列非法（非对齐访问、越界等） | 检查 DataCopyPad 参数、buffer 对齐 |
| **`0x0000000000000000 in ??`** | NULL 函数指针，通常由上述代码 bug 触发 | 同上 |
| 库加载阶段崩溃（aclInit 之前） | LD_LIBRARY_PATH 或库版本不匹配 | 检查 CANN 路径一致性 |

### 最常见原因：缺少流水线同步

cannsim 是 **cycle-accurate** 模拟器，严格模拟硬件时序。DMA（MTE2/MTE3）和 Vector 计算是**异步**的：

```
❌ 错误代码（cannsim 会崩溃或输出乱码，真机可能偶尔侥幸正确）：

DataCopyPad(inBuf, gmX[offset], cp, pad);  // DMA 异步发射
Cast(fp32Buf, inBuf, CAST_NONE, count);    // Vector 立即执行 → 读到未初始化数据！

❌ 结果：cannsim 中 Vector 单元读到随机 UB 数据，产生非法指令序列，触发 SIGSEGV
```

```
✅ 正确代码方案一（PipeBarrier 显式同步）：

DataCopyPad(inBuf, gmX[offset], cp, pad);
PipeBarrier<PIPE_MTE2>();                   // 等待 DMA 完成
Cast(fp32Buf, inBuf, CAST_NONE, count);    // 安全读取
...
Cast(outBuf, fp32Buf, roundMode, count);
PipeBarrier<PIPE_V>();                      // 等待 Vector 完成
DataCopyPad(gmY[offset], outBuf, cp);      // 安全写回
```

```
✅ 正确代码方案二（TQue 双缓冲，框架自动同步，推荐）：

// CopyIn
auto inLocal = inQueue_.AllocTensor<T>();
DataCopyPad(inLocal, gmX[offset], cp, pad);
inQueue_.EnQue(inLocal);                    // EnQue 隐式同步 DMA

// Compute
auto inLocal = inQueue_.DeQue<T>();         // DeQue 确保数据就绪
Cast(fp32Buf, inLocal, CAST_NONE, count);
...
outQueue_.EnQue(outLocal);
inQueue_.FreeTensor(inLocal);

// CopyOut
auto outLocal = outQueue_.DeQue<T_FP8>();   // DeQue 确保计算完成
DataCopyPad(gmY[offset], outLocal, cp);
outQueue_.FreeTensor(outLocal);
```

### cannsim 崩溃前的排查清单

**在运行 cannsim 之前**，检查 Kernel 代码的以下必须项：

- [ ] 每个 `DataCopyPad(UB←GM)` 之后、首次使用该 UB buffer 之前，有 `PipeBarrier<PIPE_MTE2>()` 或 TQue `EnQue/DeQue`
- [ ] 每个 Vector 计算完成后、`DataCopyPad(GM←UB)` 之前，有 `PipeBarrier<PIPE_V>()` 或 TQue `EnQue/DeQue`
- [ ] `ReduceMax` 等归约操作完成后、读取标量结果 (`GetValue`) 之前，有 `PipeBarrier<PIPE_V>()`
- [ ] `DataCopyPad` 的 `blockLen` 参数不超过 `uint16_t` 上限 (65535)
- [ ] UB buffer 地址 32B 对齐（TQue 自动保证，TBuf 手动分配需检查）
- [ ] 跨核同步正确（`SyncAll()` 或 `AtomicCas` 在所有核的 workspace 写完成后）

### 崩溃后的排查流程

1. **不要假设是 cannsim 的 bug** — 99% 是算子代码问题
2. 检查 GDB 调用栈中是否包含 `post_tick` / `pem_aic_core` / `core_wrapper` — 如果有，是 Kernel 指令级问题
3. 对照上方排查清单逐项检查 Kernel 代码
4. 修复后重新 `bash build.sh --soc=ascend950` + 安装算子包 + 重新运行 cannsim
5. 如果修复同步后仍崩溃，再检查 buffer 对齐和 DataCopyPad 参数

## 参考资源

- **references/cannsim_guide.md**: cannsim 参数详解、输出目录结构、常见问题排查
