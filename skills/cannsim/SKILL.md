---
name: cannsim
description: Run AscendC operator simulation on Ascend950 using the CANN Simulator (cannsim). Use when the user wants to simulate, test, or profile an operator on Ascend950 without physical hardware, verify operator precision via bit-accurate simulation, generate instruction pipeline traces for performance analysis, or run a one-command build-install-simulate workflow. Triggers on keywords like "cannsim", "仿真", "simulate", "Ascend950 simulation", "pipeline trace", "性能流水".
---

# CANN Simulator (cannsim)

Simulate AscendC operators on Ascend950 for precision verification and performance analysis without physical NPU hardware.

**Platform restriction**: cannsim is **ascend950-only**. It simulates the Ascend950 SoC instruction set and cannot be used for ascend910b or other platforms.

## Workflow

Simulation involves these steps:

1. Set up CANN environment
2. Build operator for ascend950
3. Install operator package（**必须指定 `--install-path`**）
4. **Sync libraries** to `opp/vendors/` + verify binary_info_config.json
5. Compile example binary (with proto library linked) + verify linking
6. Run simulation via **direct execution** + verify success
7. Analyze results

## Step-by-Step

### 0. Integrity Pre-Check (Recommended)

Before running simulation, verify the build environment is consistent:

```bash
python3 scripts/fusion_ops/gate/test_integrity.py \
    --pre-check --op <op_name> --soc ascend950 \
    --cann $CANN --vendor $VENDOR
```

This checks: binary exists (C1), freshness vs source (C2), identity in config (C3),
`ASCEND_CUSTOM_OPP_PATH` health (C4), proto linkage (C5), library consistency (C6).

If any check fails, fix the issue before proceeding. Common failures:
- **C2 STALE**: Source modified after binary — rebuild required
- **C4 multi-path**: `ASCEND_CUSTOM_OPP_PATH` contains `:` — Rule 7 violation
- **C6 mismatch**: Proto library not synced — run Step 4

### 1. Environment Setup

CANN 可能安装在不同路径，先确认：

```bash
# 常见路径
CANN=$ASCEND_HOME_PATH    # 或手动设置：/home/developer/Ascend/cann-9.0.0
source $CANN/bin/setenv.bash
```

验证：`which cannsim` 和 `which ccec` 应返回路径。

**双 CANN 安装警告**：如果系统同时存在多个 CANN 安装（如 `{cann_path}` 和 `/home/developer/Ascend/cann-9.0.0`），它们的 `libnnopbase.so` 等核心库 MD5 不同（不同构建版本），**混用会 SEGV**。后续所有步骤必须统一使用同一个 `$CANN` 路径。

### 2. Build Operator

```bash
cd <repo_path>   # e.g. {workspace_root}/ops-nn
export ASCEND_HOME_PATH=$CANN
bash build.sh --pkg --soc=ascend950 --ops=<op_name> -j16
```

**注意**：如果 cmake 找不到 ASC 包，检查 `PATH` 是否包含 `/usr/local/bin:/usr/bin:/bin`（cmake 需要系统路径）。

Success indicator: `[SUCCESS] Build package success!` 或 `Self-extractable archive "cann-ops-*-custom*.run" successfully created.`

### 3. Install Package

```bash
./build_out/cann-ops-*-custom*.run --install-path=$CANN
```

**`--install-path=$CANN` 必须指定！** 不指定时安装器默认安装到 `/home/developer/Ascend/cann-9.0.0/`，如果这不是你使用的 CANN 环境，后续步骤全部白做。

安装目标路径为 `$CANN/vendors/<vendor>/`（如 `custom_nn`、`custom_math`）。

**已知问题**：安装器输出 `no need to upgrade custom.proto files` 时，proto 库（`libcust_opsproto_rt2.0.so`）**静默未更新**。即使改了源码也不会生效。不要依赖安装器，Step 4 手动同步每次都要做。

### 4. Sync Libraries + Verify Config（关键步骤，每次编译安装后必做）

安装器将文件写入 `$CANN/vendors/<vendor>/`，但测试二进制的 RUNPATH 和 CANN 运行时搜索的是 `$CANN/opp/vendors/<vendor>/`。**两个不同目录，必须手动同步。**

```bash
VENDOR=custom_nn  # 根据实际 vendor 名称调整（custom_math / custom_cv / custom_transformer）

# ① Proto 库（最关键——不复制则 SEGV 或 ERROR 361001）
cp -f $CANN/vendors/$VENDOR/op_proto/lib/linux/aarch64/libcust_opsproto_rt2.0.so \
      $CANN/opp/vendors/$VENDOR/op_proto/lib/linux/aarch64/

# ② Op API 库
cp -f $CANN/vendors/$VENDOR/op_api/lib/libcust_opapi.so \
      $CANN/opp/vendors/$VENDOR/op_api/lib/

# ③ binary_info_config.json（算子内核查找配置）
cp -f $CANN/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/config/ascend950/binary_info_config.json \
      $CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/config/ascend950/

# ④ Kernel .o + .json 文件（可能在 <op_name>/ 或 <op_name>_apt/ 子目录下）
for dir in $CANN/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/ascend950/*<op_name>*/; do
  dirname=$(basename "$dir")
  mkdir -p $CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/ascend950/$dirname/
  cp -f "$dir"/*.o "$dir"/*.json \
        $CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/ascend950/$dirname/ 2>/dev/null
done

# ⑤ Per-op kernel config JSON（如 <op_name>_apt.json —— 缺失则 "Parse dynamic kernel config fail"）
cp -f $CANN/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/config/ascend950/*<op_name>*.json \
      $CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/config/ascend950/ 2>/dev/null

# ⑥ Op tiling 库（缺失则 tiling key 计算错误，表现为 "tiling key: NNN not found"）
if [[ -f $CANN/vendors/$VENDOR/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64/libcust_opmaster_rt2.0.so ]]; then
  mkdir -p $CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64/
  cp -f $CANN/vendors/$VENDOR/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64/libcust_opmaster_rt2.0.so \
        $CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64/
fi
```

**验证同步成功**：

```bash
# ① Proto 库 MD5 应一致
md5sum $CANN/vendors/$VENDOR/op_proto/lib/linux/aarch64/libcust_opsproto_rt2.0.so
md5sum $CANN/opp/vendors/$VENDOR/op_proto/lib/linux/aarch64/libcust_opsproto_rt2.0.so
# → 两行 MD5 必须完全相同

# ② binary_info_config 应包含目标算子（PascalCase key）
python3 -c "
import json
c = json.load(open('$CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/config/ascend950/binary_info_config.json'))
print('Operators:', list(c.keys())[:10])
assert '<PascalCaseOpName>' in c, 'MISSING!'
print('OK: <PascalCaseOpName> found')
"
```

**如果 `binary_info_config.json` 中缺少算子条目**（build 系统未自动合并），需要从 `_apt.json` 手动合并：

```python
import json

config_dir = f'{CANN}/opp/vendors/{VENDOR}/op_impl/ai_core/tbe/kernel/config/ascend950'

# 读取 _apt.json
with open(f'{config_dir}/{op_name}_apt.json') as f:
    apt = json.load(f)

# 构造 binary_info_config 格式的 entry
entry = {
    "dynamicRankSupport": True,
    "simplifiedKeyMode": 0,
    "optionalInputMode": "gen_placeholder",
    "optionalOutputMode": "gen_placeholder",
    "params": {
        "inputs": [...],   # 从 apt["binList"][0]["inputs"] 提取
        "outputs": [...],  # 从 apt["binList"][0]["outputs"] 提取
        "attrs": [...]     # 从 apt["binList"][0]["attrs"] 提取（如有）
    },
    "binaryList": []       # 从 apt["binList"] 转换
}

# 合并到 binary_info_config.json
with open(f'{config_dir}/binary_info_config.json') as f:
    config = json.load(f)
config["PascalCaseOpName"] = entry  # key 必须是 PascalCase！
with open(f'{config_dir}/binary_info_config.json', 'w') as f:
    json.dump(config, f, indent=2)
```

**关键**：`binary_info_config.json` 的 key 必须是 **PascalCase**（如 `AddRmsNormDynamicMxQuant`），不能是 snake_case。nnopbase 按 opType 查找，opType 是 PascalCase。

### 5. Compile Example Binary

优先使用 build.sh：

```bash
bash build.sh --run_example <op_name> eager cust --vendor_name=custom
```

**如果 build.sh --run_example 失败**，手动编译（常见于 custom vendor 算子）：

```bash
VENDOR=custom_nn  # 或 custom_math, custom_cv 等

g++ -std=c++17 -O2 \
  -I$CANN/opp/vendors/${VENDOR}/op_api/include \
  -I$CANN/include \
  -L$CANN/lib64 -L$CANN/aarch64-linux/lib64 \
  -L$CANN/opp/vendors/${VENDOR}/op_api/lib \
  -L$CANN/opp/vendors/${VENDOR}/op_proto/lib/linux/aarch64 \
  -L$CANN/lib64/plugin/opskernel \
  -L$CANN/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64 \
  -Wl,-rpath,$CANN/lib64:$CANN/aarch64-linux/lib64:$CANN/opp/vendors/${VENDOR}/op_api/lib:$CANN/opp/vendors/${VENDOR}/op_proto/lib/linux/aarch64:$CANN/lib64/plugin/opskernel:$CANN/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64 \
  -Wl,--enable-new-dtags \
  -Wl,--allow-shlib-undefined \
  <source_dir>/examples/test_aclnn_<op_name>.cpp \
  -lascendcl -lnnopbase -lopapi -lcust_opapi -lcust_opsproto_rt2.0 \
  -o <output_binary>
```

**三个关键链接选项**：
- **`-lcust_opsproto_rt2.0`**：必须链接 proto 库，否则 InferShape/InferDataType 不会注册，nnopbase 找不到算子
- **`-Wl,--enable-new-dtags`**：生成 RUNPATH 而非 RPATH。RPATH 会覆盖 LD_LIBRARY_PATH 导致 cannsim 的 camodel 库无法注入；RUNPATH 允许 LD_LIBRARY_PATH 优先
- **`-Wl,--allow-shlib-undefined`**：允许未定义符号（部分库在 camodel 环境才提供）

**编译后验证（3 项全部必须通过）**：

```bash
# ① proto 库已链接
readelf -d <binary> | grep "NEEDED.*opsproto"
# 预期: (NEEDED) Shared library: [libcust_opsproto_rt2.0.so]

# ② RUNPATH 有 6 个路径
readelf -d <binary> | grep RUNPATH
# 预期: 一行包含 6 个冒号分隔的路径

# ③ 全部 NEEDED 库（至少 5 个）
readelf -d <binary> | grep NEEDED
# 预期: libascendcl.so, libnnopbase.so, libopapi.so, libcust_opapi.so, libcust_opsproto_rt2.0.so
```

### 6. Run Simulation（直接执行）

**Wrapper script 模板**（必须用脚本，因为 Claude Code 的 Bash 工具每次调用是独立 shell，`export` 不会持久化）：

```bash
#!/bin/bash
# cannsim_exec.sh — 直接执行算子二进制进行仿真
CANN=${CANN_PATH:-$ASCEND_HOME_PATH}
VENDOR=${VENDOR_NAME:-custom_nn}

export ASCEND_HOME_PATH=$CANN
export ASCEND_TOOLKIT_HOME=$CANN
export ASCEND_OPP_PATH=$CANN/opp
export ASCEND_AICPU_PATH=$CANN

# ★ ASCEND_CUSTOM_OPP_PATH 只设单路径！
# 双路径会导致始终加载旧 kernel（见"关键规则 §7"）
export ASCEND_CUSTOM_OPP_PATH=$CANN/opp/vendors/$VENDOR

export PATH=$CANN/bin:$CANN/tools/ccec_compiler/bin:/usr/local/bin:/usr/bin:/bin:$PATH

CAMODEL=$CANN/tools/simulator/Ascend950PR_9599/camodel
export LD_LIBRARY_PATH=${CAMODEL}:$CANN/lib64:$CANN/aarch64-linux/lib64:$CANN/opp/vendors/$VENDOR/op_api/lib:$CANN/opp/vendors/$VENDOR/op_proto/lib/linux/aarch64:$CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64:$CANN/lib64/plugin/opskernel:$CANN/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64:/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver

# 创建 camodel 日志目录（避免 pem_log.cc:159 报错噪音）
BINARY_DIR="$(dirname "$1")"
mkdir -p "$BINARY_DIR"/{log/ub_log,log_ca,run_log}

# ★ 必须 cd 到二进制所在目录再执行
# camodel 从二进制所在目录的相对路径查找配置文件
cd "$BINARY_DIR"
./$(basename "$1") "${@:2}"
```

使用：`bash cannsim_exec.sh <path_to_binary> [args...]`

**LD_LIBRARY_PATH 关键路径解释**：
- `camodel/`：**必须在最前面**，提供硬件仿真库（替代真实 driver）
- `lib64/` + `aarch64-linux/lib64/`：CANN 运行时（libascendcl, libruntime, libmsprofiler 等）
- `op_api/lib/`：aclnn 算子 API
- `op_proto/lib/`：算子 proto（InferShape/InferDataType）
- `op_tiling/lib/`：算子 tiling（vendor 级和 built-in 两个路径）
- `plugin/opskernel/`：nnopbase
- `driver/lib64/`：driver stub

**仿真成功验证（3 个检查点全部必须通过）**：

```bash
# ① GetWorkspaceSize 返回成功
grep "workspaceSize" <output_log>
# 预期: workspaceSize = <number>
# 如果没有 → GetWorkspaceSize 调用失败（见 Common Errors）

# ② 算子执行完成
grep "Operator execution completed" <output_log>
# 预期: Operator execution completed successfully.
# 如果没有但有 ① → 算子执行过程中出错

# ③ 输出文件存在且非零
ls -la output_*.bin
# 各文件大小应 > 0 字节
```

**关于 Exit Code**：
- `0`：正常退出
- `134`（SIGABRT）：`double free or corruption (!prev)` — **不影响结果**，camodel 清理阶段的已知 bug。只要 3 个检查点通过即视为成功
- `139`（SIGSEGV）：需排查（见 Common Errors）

### 7. Analyze Results

**精度验证**：算子二进制将输入/输出保存为 .bin 文件，用 Python 脚本对比 golden reference。

**性能分析**：如需 pipeline trace，使用 cannsim report：
```bash
cannsim report -e cannsim_<timestamp>_<app> -o ./report -n 'all'
```

## CANN 数据类型映射（重要）

测试二进制通常通过环境变量传递数据类型。**ge::DataType 和 aclDataType 的枚举值相同**（见 `common_pitfalls.md` §5.3 和 §27）：

| 枚举值 | ge:: 枚举名 | ACL 枚举名 | 说明 |
|--------|------------|-----------|------|
| 0 | `ge::DT_FLOAT` | `ACL_FLOAT` | float32 |
| 1 | `ge::DT_FLOAT16` | `ACL_FLOAT16` | fp16 |
| 2 | `ge::DT_INT8` | `ACL_INT8` | int8 |
| 27 | `ge::DT_BF16` | `ACL_BF16` | bfloat16 |
| **35** | `ge::DT_FLOAT8_E5M2` | `ACL_FLOAT8_E5M2` | **FP8 E5M2** |
| **36** | `ge::DT_FLOAT8_E4M3` | `ACL_FLOAT8_E4M3FN` | **FP8 E4M3FN** |
| **37** | `ge::DT_FLOAT8_E8M0` | `ACL_FLOAT8_E8M0` | **FP8 E8M0（MX scale 专用）** |
| **40** | — | `ACL_FP4_E2M1` | **FP4 E2M1** (packed fp4x2) |
| **41** | — | `ACL_FP4_E1M2` | **FP4 E1M2** (packed fp4x2) |

**致命陷阱（来自 common_pitfalls §27）**：
- **37 ≠ FP8_E5M2**！37 是 `float8_e8m0`（MX scale dtype），FP8_E5M2 是 **35**
- 传错会导致 161002 错误（找不到匹配 kernel binary）
- 传入不存在的枚举值（如 24）时，example 的 `getDstAclType()` 可能 fallback 到默认类型，但 `dst_type` attr 仍传原值给 tiling，导致**输出数值静默错误**（scale 偏移固定常数）

**验证方法**：从 binary.json 的 `simplifiedKey` 中确认真实 dtype 映射：
```bash
# simplifiedKey 格式: OpName/attrs/in0_dtype,fmt/.../out0_dtype,fmt/...
# 其中数字即为 ge::DataType 枚举值
cat ${ASCEND_HOME_PATH}/opp/vendors/<vendor>/op_impl/ai_core/tbe/kernel/ascend950/<op>/*.json | python3 -c "
import json,sys; d=json.load(sys.stdin); print(d.get('supportInfo',{}).get('simplifiedKey',['N/A'])[0])"
```

## 关键规则

| # | 规则 | 违反后果 |
|---|------|---------|
| 1 | **CANN 路径全流程统一**（不要混用两个安装） | 库版本不匹配，SEGV |
| 2 | **`.run` 安装必须加 `--install-path=$CANN`** | 安装到错误路径，后续步骤全部白做 |
| 3 | **每次编译安装后必须执行 Step 4 同步** | proto/config 不更新，运行时 SEGV 或 361001 |
| 4 | **`-lcust_opsproto_rt2.0` 必须链接到测试二进制** | 编译通过，运行时 SEGV 或输出全零 |
| 5 | **`LD_LIBRARY_PATH` 中 camodel 路径必须在最前** | 仿真不生效，调用真机驱动导致失败 |
| 6 | **必须从二进制所在目录（如 examples/）执行** | camodel 找不到相对路径配置，SEGV |
| 7 | **`ASCEND_CUSTOM_OPP_PATH` 只设单路径** | 双路径导致始终加载旧 kernel（见下文） |
| 8 | **`_def.cpp` 基类 I/O DataType 数组长度必须一致** | 编译通过，运行时 ERROR 361001，输出全零 |
| 9 | **改源码后必须完整走 Build → Install → Sync → Compile** | 库与二进制版本不匹配，SEGV 或结果不变 |

### 规则 7 详解：`ASCEND_CUSTOM_OPP_PATH` 双路径陷阱

这是**最隐蔽的坑**。现象：修改 kernel 源码（甚至注释掉全部计算逻辑），重新编译安装后，cannsim 测试仍然通过——改什么都不生效。

**根因**：CANN 有两个 vendor 搜索路径：

| 路径 | 来源 |
|------|------|
| `$CANN/vendors/<vendor>/` | `.run --install-path` 安装目标 |
| `$CANN/opp/vendors/<vendor>/` | 手动同步 / 旧版安装残留 |

如果 `ASCEND_CUSTOM_OPP_PATH` 设置为双路径（用 `:` 分隔），CANN 按顺序搜索，**先找到的就用**。当两个路径下的 kernel .o 来自不同时期的编译，就会始终加载旧版本。

**诊断**：对比两个路径下 kernel .o 的大小和修改时间：
```bash
ls -la $CANN/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/ascend950/<op>/*.o
ls -la $CANN/opp/vendors/$VENDOR/op_impl/ai_core/tbe/kernel/ascend950/<op>/*.o
# 如果大小或时间不同，说明存在旧版本
```

**解决**：`ASCEND_CUSTOM_OPP_PATH` 只设 `$CANN/opp/vendors/$VENDOR`，配合 Step 4 同步确保此路径下始终是最新文件。

### 规则 8 详解：`_def.cpp` DataType 数组长度问题

`_def.cpp` 基类构造函数中，所有 Input 和 Output 的 `.DataType({...})`、`.Format({...})`、`.UnknownShapeFormat({...})` 数组长度必须相同。例如 Input 有 3 种 dtype 配置（BF16, FP16, FP32），则每个 Output 的这 3 个数组也必须有 3 条。

如果不一致：编译能通过，但运行时 `ERROR: 361001`，输出全零。

## Common Errors Quick Reference

| 错误 | 原因 | 修复 |
|------|------|------|
| `ERROR: 161001` (GetWorkspaceSize) | binary_info_config.json 缺少算子条目，或 kernel binary 未生成（见 common_pitfalls §6.0） | Step 4 同步 + 验证 |
| `ERROR: 361001` (算子注册) | `_def.cpp` 基类 Output DataType 数组长度 ≠ Input 数组长度 | 修复 _def.cpp，重新 Build → Install → Sync |
| SEGV at GetWorkspaceSize | Proto 库版本与测试二进制不匹配（如不同仓库编译） | 确保 proto 和二进制来自同一份源码，重做 Step 4 同步 |
| `NnopbaseExecutorSetRegInfo failed` | nnopbase 找不到 kernel binary | Step 4: 确认 binary_info_config key 是 PascalCase |
| `InferShape not registered` | 缺少 proto library | 编译时加 `-lcust_opsproto_rt2.0` |
| Proto 库静默不更新 | 安装器输出 `no need to upgrade` | 忽略安装器消息，手动 cp（Step 4） |
| 修改代码后仿真结果不变 | `ASCEND_CUSTOM_OPP_PATH` 双路径加载旧 kernel | 改为单路径，重做 Step 4 同步 |
| `libmsprofiler.so: cannot open` | LD_LIBRARY_PATH 不完整 | 使用 wrapper script，确认包含 `aarch64-linux/lib64` |
| `double free or corruption` (exit 134) | camodel 清理阶段已知问题 | 忽略（输出在 abort 前已保存） |
| Scale 值偏移固定常数 | DST_TYPE 枚举值传错 | 查表确认正确的 aclDataType 枚举值 |
| `[ERROR] pem_log.cc:159` | camodel 日志目录不存在 | `mkdir -p <dir>/{log/ub_log,log_ca,run_log}` |

### 输出全零诊断决策树

```
输出 .bin 文件全零
│
├─ 日志中有 "workspaceSize = ..." ?
│   ├─ 没有 → GetWorkspaceSize 失败
│   │   ├─ "ERROR: 361001" → _def.cpp DataType 数组长度问题（见规则 8）
│   │   ├─ SEGV 139 → Proto 库版本不匹配（重做 Step 4 同步）
│   │   └─ "ERROR: 161001" → binary_info_config 缺条目或 kernel 未生成
│   └─ 有 → 继续
│
├─ 日志中有 "Operator execution completed" ?
│   ├─ 没有 → 算子执行过程出错（检查 kernel/tiling 逻辑）
│   └─ 有 → 继续
│
└─ 输出仍全零 → memcpy DeviceToHost 失败（极罕见，检查日志 "copy * from device to host failed"）
```

## Key Constraints

- Operator `_def.cpp` must include `AddConfig("ascend950", ...)` for the target SoC
- Single-card only (device ID = 0)
- AI Core compute operators only (no MC2/HCCL)
- No driver or firmware required
- Binary compatible with real Ascend950 hardware

## Resources

- **references/cannsim_guide.md**: Detailed cannsim parameters, output structure, pipeline trace field reference, troubleshooting

## Cross References (common_pitfalls.md)

以下 `docs/knowledge/common_pitfalls.md` 章节与 cannsim 仿真直接相关：

- **§5.2** `build.sh --run_example` 链接问题 — 手动 g++ 编译模板（本 skill Step 5 已补全）
- **§5.3** Attribute 枚举值不要硬编码 — ge::DataType 完整映射表
- **§6.0** 构建系统"静默成功"陷阱 — build 报成功但 kernel binary 未生成，运行时 161001
- **§7.1** 安装后需更新 LD_LIBRARY_PATH
- **§27** ge::DataType 枚举值与 ACL 枚举值 — FP8/FP4 真实枚举值、37≠E5M2 陷阱
