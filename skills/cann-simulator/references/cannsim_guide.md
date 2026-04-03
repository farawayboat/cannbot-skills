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

**SIGSEGV crash during simulation**: **This is almost always an operator code bug, not a cannsim bug.** cannsim is cycle-accurate and will crash on illegal instruction sequences that real hardware might silently produce wrong results for. The most common cause is missing pipeline synchronization between DMA (MTE2/MTE3) and Vector operations. See SKILL.md "SIGSEGV 崩溃诊断" section for detailed diagnosis checklist and fix patterns. Key fixes:
1. Add `PipeBarrier<PIPE_MTE2>()` after every GM→UB `DataCopyPad` before reading the buffer
2. Add `PipeBarrier<PIPE_V>()` after Vector compute before UB→GM `DataCopyPad`
3. Or use `TQue<VECIN/VECOUT>` with `EnQue/DeQue` for automatic synchronization
4. Only suspect cannsim itself if the crash happens before `aclInit` (library loading stage)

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
