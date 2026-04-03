# CANN Simulator (cannsim) Reference Guide

## Overview

cannsim is a SoC-level chip simulation tool for AscendC operator development. It provides bit-accurate precision results and instruction pipeline performance data without requiring physical Ascend hardware.

## Commands

### cannsim record

Run an operator binary in the simulation environment.

```
cannsim record [options] <user_app> [--user_options]
```

| Parameter | Required | Description |
|-----------|----------|-------------|
| `-s <soc>` / `--soc_version <soc>` | Yes | Target SoC (e.g. `Ascend950`) |
| `-o <path>` / `--output <path>` | No | Output directory (default: current dir) |
| `-g` / `--gen-report` | No | Auto-generate performance report after simulation |
| `<user_app>` | Yes | Compiled operator executable |
| `--user_options` | No | Arguments passed to the executable |

### cannsim report

Generate instruction pipeline visualization from simulation results.

```
cannsim report [options]
```

| Parameter | Required | Description |
|-----------|----------|-------------|
| `-e <path>` / `--export <path>` | Yes | Simulation result directory (`cannsim_<ts>_<app>`) |
| `-o <path>` / `--output <path>` | No | Report output directory |
| `-n <ids>` / `--core-id <ids>` | No | Core IDs: `'all'`, `'0-3'`, `'5'` (default: core 0) |

## Output Structure

```
cannsim_<timestamp>_<app>/
├── cannsim.log              # Execution log with operator stdout
├── log/                     # Hardware simulation logs
│   ├── AIC_*.log            # AI Core interconnect
│   ├── L2cache_stats.log    # L2 cache statistics
│   ├── STARS_*.log          # STARS scheduler
│   └── ub_log/              # Unified Buffer logs
├── log_ca/                  # Core-level logs
│   ├── core0_summary_log    # Core 0 execution summary
│   ├── core0.cubecore0_su_perf_summary_log
│   ├── mcu_log.dump         # MCU execution trace
│   └── stars_log*.dump      # STARS detailed logs
└── report/                  # Performance analysis (with --gen-report)
    └── trace_core0.json     # Instruction pipeline (Chrome Tracing format)
```

## Pipeline Trace Fields

View `trace_core*.json` in Chrome at `chrome://tracing`.

| Field | Description |
|-------|-------------|
| VECTOR | Vector compute unit instructions |
| SCALAR | Scalar compute unit instructions |
| Cube | Matrix multiplication unit instructions |
| MTE1 | Data movement: L1 → {L0A/L0B, UBUF} |
| MTE2 | Data movement: {DDR/GM, L2} → {L1, L0A/B, UBUF} |
| MTE3 | Data movement: UBUF → {DDR/GM, L2, L1}, L1 → {DDR/L2} |
| FIXP | Fixed pipeline: L0C → OUT/L1 |
| FLOWCTRL | Control flow instructions |
| ICACHELOAD | Instruction cache misses |

Navigation: W=zoom in, S=zoom out, A=left, D=right.

## Constraints

- Single-card simulation only (device ID must be 0)
- AI Core compute operators only (no MC2 or HCCL)
- Recommended: 16+ CPU cores, 32GB+ RAM
- No driver or firmware installation required
- Binary compatible: same kernel runs on simulator and real hardware

## Typical Simulation Times

| Operator Type | Example | Approx. Time |
|---------------|---------|---------------|
| VECTOR (simple) | Softmax regbase | ~24s |
| CUBE (matmul) | Non-quantized M16N32K16 | ~31s |
| CV MIX (attention) | Flash Attention | ~94s |

## Troubleshooting

**Simulation hangs or is very slow**: Check CPU/memory resources. Large operators with many tiles can take several minutes per core.

**SIGSEGV crash during simulation**: **This is almost always an operator code bug, not a cannsim bug.** See the detailed diagnosis section below.

## SIGSEGV 崩溃与数据错误诊断

**核心原则：cannsim 仿真中的 SIGSEGV 崩溃或输出数据错误，绝大多数是算子 Kernel 代码的 bug，不是 cannsim 本身的问题。** 必须先排查算子代码，修复后重新编译安装再测试，不要直接放弃 cannsim 验证。

### 症状分类

| 症状 | 说明 | 根因方向 |
|------|------|---------|
| **SIGSEGV 崩溃** | cannsim 进程异常终止，GDB 调用栈含 `post_tick` / `pem_aic_core` | Kernel 指令序列非法 |
| **输出数据乱码** | 运行完成但结果与 golden 大量不匹配 | Kernel 缺少流水线同步 |
| **输出全零** | 运行完成但 y/amax 全为 0 | op_api 层 tensor 传递错误 |
| **库加载崩溃** | aclInit 之前就 SIGSEGV | LD_LIBRARY_PATH 或库版本不匹配 |

### 崩溃调用栈特征

| 调用栈关键词 | 根因 | 修复方向 |
|-------------|------|---------|
| `post_tick_all_post_observers` | Kernel 缺少 DMA/Vector 同步屏障 | 添加 PipeBarrier 或改用 TQue |
| `pem_aic_core::work` | Kernel 指令序列非法（非对齐访问、越界等） | 检查 DataCopyPad 参数、buffer 对齐 |
| `0x0000000000000000 in ??` | NULL 函数指针，通常由上述代码 bug 触发 | 同上 |
| `libascendcl.so` / `dlopen` | 库路径错误 | 检查 LD_LIBRARY_PATH |

### 最常见根因：缺少流水线同步

cannsim 是 **cycle-accurate** 模拟器，严格模拟硬件时序。DMA（MTE2/MTE3）和 Vector 计算是**异步**的。缺少同步时：
- cannsim 中 Vector 单元读到未初始化的 UB 数据
- 产生非法指令序列或错误计算结果
- 严重时触发 SIGSEGV，轻度时输出乱码
- **真实硬件可能偶尔侥幸正确**，但 cannsim 严格暴露问题

```
❌ 错误代码（cannsim 会崩溃或输出乱码）：

DataCopyPad(inBuf, gmX[offset], cp, pad);  // DMA 异步发射
Cast(fp32Buf, inBuf, CAST_NONE, count);    // Vector 立即执行 → 读到未初始化数据！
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

### cannsim 运行前排查清单

**在运行 cannsim 之前**，逐项检查 Kernel 代码：

- [ ] 每个 `DataCopyPad(UB←GM)` 之后、首次使用该 UB buffer 之前，有 `PipeBarrier<PIPE_MTE2>()` 或 TQue `EnQue/DeQue`
- [ ] 每个 Vector 计算完成后、`DataCopyPad(GM←UB)` 之前，有 `PipeBarrier<PIPE_V>()` 或 TQue `EnQue/DeQue`
- [ ] `ReduceMax` 等归约操作完成后、读取标量结果 (`GetValue`) 之前，有 `PipeBarrier<PIPE_V>()`
- [ ] `DataCopyPad` 的 `blockLen` 参数不超过 `uint16_t` 上限 (65535)
- [ ] UB buffer 地址 32B 对齐（TQue 自动保证，TBuf 手动分配需检查）
- [ ] 跨核同步正确（`SyncAll()` 或 `AtomicCas` 在所有核的 workspace 写完成后）

### 崩溃/数据错误排查流程

1. **不要假设是 cannsim 的 bug** — 先排查算子代码
2. 查看 `cannsim_*/cannsim.log` 确认崩溃阶段（aclInit 前 vs Kernel 执行中 vs 清理阶段）
3. 如果是 Kernel 执行中崩溃/数据错误，对照上方排查清单逐项检查
4. 修复后重新 `bash build.sh --soc=ascend950` + 安装算子包 + 重新运行 cannsim
5. 如果修复同步后仍有问题，检查 buffer 对齐和 DataCopyPad 参数
6. 仅当 aclInit 之前崩溃时，才排查 LD_LIBRARY_PATH 和库版本

**"aclnnXxxGetWorkspaceSize failed" in direct run**: This is expected when running the binary directly without cannsim on non-matching hardware. The binary is still valid for simulation.

**Output directory not created**: Ensure the user has write permission on the working directory.

**cannsim not found**: Run `source <CANN_TOOLKIT>/bin/setenv.bash` to configure PATH.

**"aclnnXxxGetWorkspaceSize failed" during cannsim simulation**: Unlike direct execution failure (which is expected on non-matching hardware), this error during cannsim indicates a real problem. Common causes:

1. **Attribute 枚举值错误**：`_def.cpp` 中的 Attr 类型或 tiling 中硬编码的枚举值不正确（如 `dstType=28` 应为 `ge::DT_BF16=27`）。用 `ge::DT_*` 宏替代数字。
2. **Input/Output DataType 数组不匹配**：`_def.cpp` 中各 Input/Output 的 DataType 数组长度不一致，或位置对应关系错误。
3. **ExtendCfgInfo opFile.value 指向不存在的 kernel 文件**：检查 `opFile.value` 是否与实际的 `_apt.cpp` 文件名（不含后缀）一致。
4. **算子未正确安装**：重新执行 `build.sh --pkg` 并安装 `.run` 包，确保 `LD_LIBRARY_PATH` 包含安装路径。
5. **binary_info_config.json 缺少算子条目**（ERROR: 161001）：build 系统生成 `<op>_apt.json` 但不自动合并到 `binary_info_config.json`。需手动合并，且 key 必须是 PascalCase（如 `AddRmsNormDynamicMxQuant`）。详见 SKILL.md Step 4。
6. **Proto library 未链接**：自定义 vendor 的测试二进制必须链接 `-lcust_opsproto_rt2.0`，否则 InferShape/InferDataType 不会注册。

**"cannsim record" Python AttributeError**: `cannsim record` 的 Python 封装（`record.py:497`）在 stage2 失败时会抛出 `AttributeError: 'CannsimRecord' object has no attribute 'target_dir'`。这是 cannsim 工具的已知 bug。**解决方案**：不使用 `cannsim record`，改用直接执行方式（在正确的 LD_LIBRARY_PATH 下直接运行测试二进制）。

**"double free or corruption (!prev)" (exit code 134)**: 在算子执行完毕后 ACL 清理阶段（`aclFinalize`/`aclrtResetDevice`）出现。这是 camodel 仿真环境的已知问题，不影响算子计算结果（输出数据在 abort 前已保存）。可安全忽略。

**libmsprofiler.so / libruntime.so not found**: LD_LIBRARY_PATH 不完整。完整路径需包含：
- `$CANN/tools/simulator/Ascend950PR_9599/camodel`（camodel，必须在最前）
- `$CANN/lib64`
- `$CANN/aarch64-linux/lib64`（libmsprofiler.so 在此）
- `$CANN/opp/vendors/<vendor>/op_api/lib`
- `$CANN/opp/vendors/<vendor>/op_proto/lib/linux/aarch64`
- `$CANN/lib64/plugin/opskernel`
- `$CANN/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64`
- `/usr/local/Ascend/driver/lib64` 及子目录

**RPATH vs RUNPATH**: 编译测试二进制时必须加 `-Wl,--enable-new-dtags` 生成 RUNPATH（而非 RPATH）。RPATH 优先级高于 LD_LIBRARY_PATH，会导致 camodel 库无法通过 LD_LIBRARY_PATH 注入，仿真启动失败。

**Scale 值偏移固定常数**: 量化算子的 scale 输出全部偏移相同的值（如偏移 7），通常是 `dst_type` 枚举值传错。例如 FP8_E4M3FN 的正确枚举值是 36（不是 24）。参见 SKILL.md 中的数据类型映射表。

**Claude Code Bash 工具 export 不持久**: Claude Code 的 Bash 工具每次调用都是独立的 shell 进程，`export` 的环境变量不会跨调用保留。解决方案：将所有环境变量设置和执行命令写入一个 wrapper shell script，然后用 `bash script.sh` 执行。

**Platform restriction**: cannsim is **ascend950-only**. It simulates the Ascend950 SoC (arch35) instruction pipeline. Cannot be used for ascend910b, ascend310p, or other SoC platforms. If you need to test on ascend910b, use physical hardware or the ascend910b emulation toolchain.
