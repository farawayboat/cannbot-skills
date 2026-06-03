---
name: "unified-mssanitizer"
description: "统一算子内存检测技能。支持 AscendC 和 Triton 算子的 mssanitizer 内存检测分析。自动识别算子类型并选择对应检测模式。检测内容包括：非法内存访问、内存泄漏、未初始化内存、数据竞争、UB地址越界。触发关键词：mssanitizer、内存检测、内存泄漏、非法访问、内存错误、内存安全性、预防性检测。适用场景：代码完成后主动检测内存问题、Triton算子内存检测、全面内存检测（5项检测）。注意：程序崩溃/卡死诊断请使用 ascendc-crash-debug skill。"
---

# 统一算子 mssanitizer 内存检测分析

系统化检测 AscendC 和 Triton 算子的内存问题，自动识别算子类型，生成详细分析报告。

## 概述

mssanitizer（MindStudio Sanitizer）是 CANN 提供的内存正确性检测工具套件，用于检测算子开发中的内存问题，包括：
- 内存泄漏（Memory Leak）
- 非法内存访问（Illegal Access）
- 未初始化内存使用（Uninitialized Memory）
- 数据竞争（Data Race）
- 同步问题（Sync Issues）

**支持的算子类型**：
- **AscendC 算子**：支持 Python 模式（自定义算子仓）和 C++ 模式（ops 算子仓）
- **Triton 算子**：支持 Python 模式（pytest 或自定义脚本）

---

## 触发条件

**适用场景**：
- 代码完成后主动检测内存问题（预防性检测）
- Triton 算子内存检测
- 需要全面的 5 项检测（memcheck/racecheck/initcheck/synccheck/device-heap）
- 需要生成详细的解析报告和错误模式分析
- 用户提到 "mssanitizer"、"内存检测"、"内存泄漏"、"非法访问"、"内存安全性" 等关键词

**不适用场景**：
- Ascend C算子运行程序崩溃/卡死后诊断 → 使用 [ascendc-crash-debug skill](skill:ascendc-crash-debug)
- Ascend C算子崩溃日志分析、plog 解析 → 使用 [ascendc-crash-debug skill](skill:ascendc-crash-debug)

---

## 算子类型自动识别

在执行检测前，系统会自动识别算子类型，选择对应的检测模式：

### 识别逻辑

```
算子工程目录
├── 存在 op_graph/ 目录？ ──────── 是 ──→ AscendC ops 算子仓 → C++ 模式
├── 存在 op_host/op_api/ 目录？ ── 是 ──→ AscendC ops 算子仓 → C++ 模式
├── 存在 examples/test_geir_*.cpp？ ── 是 ──→ AscendC ops 算子仓 → C++ 模式 (GE IR)
├── 存在 examples/test_aclnn_*.cpp？ ── 是 ──→ AscendC ops 算子仓 → C++ 模式 (aclnn)
├── Python 文件包含 @triton.jit？ ── 是 ──→ Triton 算子 → Python 模式
├── Python 文件包含 torch.ops.customize？ ── 是 ──→ AscendC 自定义算子 → Python 模式
└── 以上均无 ──→ 提示用户手动指定算子类型
```

---

## 工具脚本

本 skill 提供以下脚本，位于 `scripts/` 目录：

| 脚本 | 用途 | 适用算子 |
|------|------|---------|
| `scripts/run_unified_mssanitizer.sh` | 统一入口：自动识别类型并调用对应脚本 | **通用** |
| `scripts/common/parse_mssanitizer_log.py` | 解析 memcheck 日志生成问题分析报告 | **通用** |
| `scripts/ascendc/run_mssanitizer.sh` | Python 模式：执行全部 5 项检测 | AscendC 自定义算子 |
| `scripts/ascendc/run_mssanitizer_geir.sh` | C++ 模式：自动构建+检测（支持 GE IR 和 aclnn） | AscendC ops 算子 |
| `scripts/ascendc/gen_test_script.py` | 生成 AscendC Python 测试脚本 | AscendC 自定义算子 |
| `scripts/triton/run_mssanitizer_triton.sh` | Triton 模式：执行检测并生成汇总报告 | Triton 算子 |

SKILL 根目录: `<skill_install_path>`

---

## 前置条件（通用）

### 必需的环境变量

| 环境变量 | 说明 | 获取方式 |
|---------|------|---------|
| `ASCEND_HOME_PATH` | CANN 安装路径 | CANN set_env.sh 设置 |
| `LD_LIBRARY_PATH` | 动态库路径 | 包含 CANN lib64 |

### 环境激活

```bash
# AscendC 算子环境
source /root/miniconda3/bin/activate cann_env
source /root/miniconda3/envs/cann_env/Ascend/cann-8.5.0/set_env.sh

# Triton 算子环境
source /root/miniconda3/bin/activate triton_env
source /usr/local/Ascend/ascend-toolkit/set_env.sh
```

### 关键约束（通用）

1. **CANN 版本锁定**：容器中可能存在多套 CANN，脚本会显式覆盖为用户指定路径
2. **`libhccl.so` 依赖**：mssanitizer 修改 `LD_LIBRARY_PATH` 后可能丢失 libhccl.so，脚本已自动补全
3. **容器兼容性**：脚本只使用 `grep`（非 `rg`），确保 Docker 容器内可用
4. **日志为空 = 无错误**：mssanitizer 只在检测到错误时才写入日志文件

---

## 检测工具类型（通用）

mssanitizer 提供四种检测工具：

| 工具 | 命令参数 | 检测内容 |
|------|---------|---------|
| 内存检测 | `-t memcheck` | 非法内存访问、非法释放、内存泄漏、UB地址越界 |
| 竞争检测 | `-t racecheck` | 多核并行竞争条件、数据竞争 |
| 未初始化检测 | `-t initcheck` | 未初始化内存读取 |
| 同步检测 | `-t synccheck` | 同步错误、同步点问题 |

### 常用参数说明（通用）

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-t <tool>` | 指定检测工具 | memcheck |
| `--leak-check=<yes/no>` | 是否检测内存泄漏 | no |
| `--check-device-heap=<yes/no>` | 检测 Device 接口泄漏 | no |
| `--check-cann-heap=<yes/no>` | 检测 AscendCL 接口泄漏（AscendC） | no |
| `--log-file=<file>` | 日志输出文件 | stdout |
| `--log-level=<level>` | 日志级别（warn） | warn |
| `--kernel-name=<name>` | 只检测指定名称的 kernel | all |
| `--block-id=<id>` | 只检测指定 block | all blocks |
| `--cache-size=<size>` | 单 block 记录缓存大小（MB） | 100 |

---

## ━━━━━━━━━━ AscendC 算子检测分支 ━━━━━━━━━━

### 检测模式对比

| 特性 | Python 模式 | C++ 模式 (GE IR) | C++ 模式 (aclnn) |
|------|------------|-----------------|-----------------|
| **适用工程** | 自定义算子仓 | ops 算子仓 | ops 算子仓 |
| **工程特征** | 无 op_graph/、无 examples/ | 有 op_graph/、有 test_geir_*.cpp | 有 examples/、有 test_aclnn_*.cpp |
| **测试载体** | Python 脚本 | C++ 可执行文件 | C++ 可执行文件 |
| **日志前缀** | `memcheck_device_` | `geir_memcheck_device_` | `geir_memcheck_device_` |
| **优势** | 覆盖多种 shape/dtype | 直接调用算子 kernel | 无需 op_graph |
| **劣势** | fallback 可能绕过自定义算子 | 需编译 C++ 文件 | 需编译 C++ 文件 |

### AscendC 特有约束

1. **`--check-device-heap` 与 `--check-cann-heap` 互斥**：不能同时启用，必须分两次跑 memcheck
2. **ops 算子仓优先 C++ 模式**：能直接调用算子 kernel，检测结果更准确

### AscendC 检测流程

#### 模式 A：Python 模式（自定义算子仓）

**阶段 1：生成测试脚本**

```bash
SKILL_DIR="<skill_install_path>"

python3 "${SKILL_DIR}/scripts/ascendc/gen_test_script.py" \
    --operator <operator_name> \
    --fallback <fallback_function> \
    --dtypes float16 float32 \
    --output <project>/mssanitizer_test/<operator_name>_test.py
```

**参数说明**：
- `--operator`：自定义算子名称（对应 `torch.ops.customize.<name>`）
- `--fallback`：`torch.nn.functional` 中的回退函数名（如 `gelu`、`relu`）
- `--dtypes`：要测试的数据类型列表

**阶段 2：执行检测**

```bash
bash "${SKILL_DIR}/scripts/ascendc/run_mssanitizer.sh" \
    <project>/mssanitizer_test/<operator_name>_test.py \
    <cann_root>
```

脚本自动执行：
1. memcheck (device-heap)
2. memcheck (cann-heap)
3. racecheck
4. initcheck
5. synccheck
6. 生成汇总报告 + 解析报告

#### 模式 B：C++ 模式（ops 算子仓）

**一键执行**

```bash
SKILL_DIR="<skill_install_path>"

bash "${SKILL_DIR}/scripts/ascendc/run_mssanitizer_geir.sh" \
    <project_dir> \
    <cann_root>
```

**参数说明**：
- 第 1 个参数：算子工程目录（如 `<project_dir>/activation/gelu_quant`）
- 第 2 个参数：CANN 安装根路径（可选）

脚本自动执行：
1. 检测工程结构，定位 test_geir_*.cpp 或 test_aclnn_*.cpp
2. 自动构建测试可执行文件
3. 执行 5 项检测
4. 生成汇总报告 + 解析报告

### AscendC 常见错误模式

#### 1. DataCopy 参数错误

**症状**：illegal write/read 错误

**典型错误**：
```cpp
// ❌ 错误：乘以 sizeof(T)
DataCopy(xLocal, xGlobal, totalLength * sizeof(T));

// ✅ 正确：直接使用元素数量
DataCopy(xLocal, xGlobal, totalLength);
```

**修复步骤**：
1. 检查 DataCopy 的第三个参数（元素数量，非字节数）
2. 确认源/目标地址是否越界

#### 2. 内存分配/释放不配对

**症状**：memory leak 错误

**典型错误**：
```cpp
// ❌ 错误：忘记释放
LocalTensor<T> xLocal = xQueue.AllocTensor<T>();
// 缺少 xQueue.FreeTensor(xLocal);

// ✅ 正确：配对使用
LocalTensor<T> xLocal = xQueue.AllocTensor<T>();
xQueue.FreeTensor(xLocal);
```

**修复步骤**：
1. 检查所有 AllocTensor 是否有对应的 FreeTensor
2. 检查 EnQue/DeQue 是否配对

#### 3. UB 缓冲区大小不足

**症状**：UB address out of bounds 错误

**修复步骤**：
1. 检查 pipe.InitBuffer 分配的大小是否足够
2. 确认是否需要 32 字节对齐

---

## ━━━━━━━━━━ Triton 算子检测分支 ━━━━━━━━━━

### Triton 检测特点

- **无需预编译**：通过 mssanitizer 直接拉起 Python 脚本
- **需关闭内存池**：必须设置 `PYTORCH_NO_NPU_MEMORY_CACHING=1`
- **需强制重编译**：建议设置 `TRITON_ALWAYS_COMPILE=1`
- **全量检测**：设置 `TRITON_ENABLE_SANITIZER=1`

### Triton 特有环境变量

```bash
export PYTORCH_NO_NPU_MEMORY_CACHING=1  # 关闭内存池（必须）
export TRITON_ALWAYS_COMPILE=1          # 强制 JIT 重编译
export TRITON_ENABLE_SANITIZER=1        # 启用全量检测
```

### Triton 检测流程

#### 方式一：使用已有 pytest 测试（推荐）

```bash
PYTORCH_NO_NPU_MEMORY_CACHING=1 TRITON_ALWAYS_COMPILE=1 TRITON_ENABLE_SANITIZER=1 \
    mssanitizer -t memcheck --kernel-name=<kernel_name> \
    -- pytest -sv tests/test_xxx.py::test_case_name
```

**推荐原因**：
- 已有测试经过验证，输入数据正确
- pytest 可精确指定单个测试用例
- 避免自行构造用例引入问题

#### 方式二：自行构造测试脚本

应严格参照已有测试的输入生成逻辑：
- 使用相同的 B、T、H 参数范围
- 使用相同的数据初始化方式
- 使用相同的 padding、reshape 预处理

> **⚠️ 实战经验**：自行构造的小规模用例可能触发 kernel 边界问题导致崩溃，检测结果不可信。

#### 执行检测

```bash
SKILL_DIR="<skill_install_path>"

bash "${SKILL_DIR}/scripts/triton/run_mssanitizer_triton.sh" \
    <triton_test_script.py> \
    <cann_root> \
    --kernel-name <kernel_name>
```

**参数说明**：
- 第 1 个参数：测试脚本路径
- 第 2 个参数：CANN 安装根路径（可选）
- `--kernel-name <name>`：只检测指定 kernel（推荐）

### Triton 常见错误模式

#### 1. 非法内存访问（load/store 越界）

**错误日志**：
```
====== ERROR: illegal read of size <N>
======    at 0x<address> on GM
```

**Triton 常见原因**：
- `tl.load()` 中 offset 计算错误
- `mask` 参数缺失或计算错误

**修复建议**：
```python
# ❌ 错误: 缺少 mask
x = tl.load(x_ptr + offsets)

# ✅ 正确: 添加 mask 保护
mask = offsets < n_elements
x = tl.load(x_ptr + offsets, mask=mask)
```

#### 2. 竞争条件（多核数据竞争）

**错误日志**：
```
====== ERROR: Race detected
```

**修复建议**：
```python
# ❌ 错误: 多核并行写入同一位置
tl.store(output_ptr + offsets, value, mask=mask)

# ✅ 正确: 使用 atomic 操作
tl.atomic_add(output_ptr + offsets, value, mask=mask)
```

### Triton 特有注意事项

1. **程序崩溃时结果不可信**：如果检测过程中程序崩溃（EZ9999、CCU error），检测结果不完整
2. **检测可能影响数值精度**：开启检测后，部分算子精度可能受影响
3. **initcheck 对 boundary_check 场景的大量报错**：使用 `tl.make_block_ptr` + `boundary_check` 会产生大量 uninitialized read 报告，需结合代码逻辑判断
4. **日志行号信息可能缺失**：可能显示为 `code in :0`，可通过 serialNo 辅助定位
5. **推荐使用 --kernel-name**：避免 PyTorch 框架算子干扰

---

## 分阶段检测策略（通用）

根据 CANN 软件栈结构，memcheck 分两阶段定位内存泄漏：

```
┌─────────────────────────────────────┐
│     用户代码（Host 侧）              │
├─────────────────────────────────────┤
│  PyTorch / torch_npu 框架（Triton） │
├─────────────────────────────────────┤
│     AscendCL 接口（CANN API）        │
├─────────────────────────────────────┤
│    Device 接口（驱动层接口）         │
└─────────────────────────────────────┘
```

**步骤 1：检测 Device 接口泄漏**
```bash
mssanitizer -t memcheck --check-device-heap=yes --leak-check=yes -- python3 test.py
```

**步骤 2：检测 AscendCL 接口泄漏**
```bash
mssanitizer -t memcheck --check-cann-heap=yes --leak-check=yes -- python3 test.py
```

---

## 错误类型与严重程度（通用）

### 严重程度分类

| 严重程度 | 错误类型 | 处理优先级 |
|---------|---------|-----------|
| 🔴 **严重** | illegal_write, illegal_read, illegal_free | 立即修复 |
| 🟡 **中等** | memory_leak | 尽快修复 |
| 🟢 **轻微** | 未初始化内存使用 | 建议修复 |

### 日志关键字段说明

| 字段 | 说明 | 示例 |
|------|------|------|
| `at 0x... on GM` | 全局内存地址 | `0x12c000000010` |
| `in block on device N` | 设备和 block 信息 | `device 0` |
| `serialNo:N` | 指令序列号，用于定位代码位置 | `serialNo:22` |
| `size N` | 访问的字节数 | `size 8` |

### 问题定位技巧

1. **使用 serialNo 定位**：添加 `-g` 编译选项后可获取源码位置
2. **地址分析**：GM 地址可用于分析内存布局和越界情况
3. **大小分析**：访问大小可帮助判断数据类型和操作类型
4. **illegal_free 关联分析**：如果 illegal_free 伴随 illegal_write，通常是越界写入破坏了内存管理结构

---

## 输出文件（通用）

检测完成后生成以下文件：

### AscendC Python 模式输出

```
<project>/mssanitizer_logs/
├── memcheck_device_<ts>.log           # device-heap 原始日志
├── memcheck_device_analysis_<ts>.md   # device-heap 解析报告
├── memcheck_cann_<ts>.log             # cann-heap 原始日志
├── racecheck_<ts>.log
├── initcheck_<ts>.log
├── synccheck_<ts>.log
└── mssanitizer_summary_<ts>.md        # 汇总报告
```

### AscendC C++ 模式输出

```
<project>/mssanitizer_logs/
├── geir_memcheck_device_<ts>.log
├── geir_memcheck_cann_<ts>.log
├── geir_racecheck_<ts>.log
├── geir_initcheck_<ts>.log
├── geir_synccheck_<ts>.log
└── geir_mssanitizer_summary_<ts>.md
```

### Triton 模式输出

```
<script_dir>/mssanitizer_logs/
├── memcheck_device_<ts>.log
├── racecheck_<ts>.log
├── initcheck_<ts>.log
├── synccheck_<ts>.log
├── memcheck_device_analysis_<ts>.md
└── mssanitizer_summary_<ts>.md
```

---

## 一键检测（推荐）

### 使用统一入口脚本

```bash
SKILL_DIR="<skill_install_path>"

bash "${SKILL_DIR}/scripts/run_unified_mssanitizer.sh" \
    <project_or_script> \
    <cann_root>
```

**参数说明**：
- 第 1 个参数：算子工程目录或测试脚本路径
- 第 2 个参数：CANN 安装根路径（可选，默认 `$ASCEND_HOME_PATH`）

**脚本自动执行**：
1. 识别算子类型（AscendC ops / AscendC 自定义 / Triton）
2. 调用对应检测脚本
3. 执行 5 项检测
4. 生成汇总报告 + 解析报告

---

## 解析日志（通用）

```bash
SKILL_DIR="<skill_install_path>"

python3 "${SKILL_DIR}/scripts/common/parse_mssanitizer_log.py" \
    ./mssanitizer_logs/memcheck_device_<timestamp>.log \
    --output ./mssanitizer_logs/memcheck_analysis_report.md
```

---

## 故障排除（通用）

### 问题: 未找到 mssanitizer

**检查项**:
- 确保 `ASCEND_HOME_PATH` 指向正确的 CANN 根路径
- 确保 CANN 版本支持 mssanitizer（8.0+）
- 容器中可能存在多套 CANN，需显式传入 `cann_root` 参数

### 问题: torch_npu 导入失败 (libhccl.so)

**解决**: 手动执行：
```bash
export LD_LIBRARY_PATH=<cann_root>/lib64:$LD_LIBRARY_PATH
```

### 问题: 日志文件大小为 0

**原因**: mssanitizer 只在检测到错误时才写入日志文件

**解决**: 日志为 0 字节表示该检测项通过，无需处理

### 问题: 日志显示 `<unknown>:0`

**原因**: 算子编译时未添加 `-g` 调试选项

**解决**: 重新编译算子添加 `-g -O0` 选项

---

## 注意事项（通用）

1. **性能影响**：mssanitizer 会显著降低程序运行速度（可能慢 10-100 倍），仅用于调试
2. **内存开销**：检测过程需要额外内存记录分配信息
3. **多次运行**：某些问题可能不是每次都复现，建议多次运行检测

---

## 最佳实践（通用）

1. **添加调试信息**: 编译时添加 `-g -O0` 以获取精确的代码位置
2. **执行所有检测模式**: 运行全部检测模式（脚本已默认执行全部 5 项）
3. **按优先级修复**: 先解决非法访问问题，再处理内存泄漏
4. **重新验证**: 修复后重新运行 mssanitizer 确认问题已解决
5. **定期检测**: 在算子开发完成后、修改内存相关代码后、提交代码前进行检测
6. **使用统一入口**: 优先使用 `run_unified_mssanitizer.sh` 自动识别算子类型

---

## 参考文档

- [错误类型详解](references/error_types.md)
- [AscendC 最佳实践](references/ascendc_best_practices.md)
- [Triton 最佳实践](references/triton_best_practices.md)
- [CANN 官方文档 - mssanitizer 使用指南](https://www.hiascend.com/document/detail/zh/canncommercial/850/devaids/devtoolquickstart/atlasopdev_16_0006.html)