---
name: ascendc-simt-cpp-to-c-conversion
description: SIMT C++ 风格 API 到 C 风格 API 转化技能。指导将 Ascend C SIMT C++ 风格 API（AscendC::Simt 命名空间）转化为等效的 C 风格 API（全局函数）。
---

# SIMT C++ 风格 API 到 C 风格 API 转化技能

## 概述

本技能指导将 Ascend C SIMT C++ 风格 API（`AscendC::Simt` 命名空间）转化为等效的 C 风格 API（全局函数）。C++ API 提供模板化、类型安全的接口，而 C API 提供 CUDA 兼容的全局函数。

## 报告文件生成规则

**生成的分析报告文件（如 `*_simt_api_analysis.md`）必须存放在算子根目录下，禁止存放在 `op_kernel/` 或 `op_host/` 子目录中。**

例如，对于 `max_pool3d_with_argmax_v2` 算子：
- ✅ 正确：`max_pool3d_with_argmax_v2/max_pool3d_with_argmax_v2_simt_api_analysis.md`
- ❌ 错误：`max_pool3d_with_argmax_v2/op_kernel/arch35/max_pool3d_with_argmax_v2_simt_api_analysis.md`

## 转化流程

### ⚠️ 强制流程：用户确认后再修改

**所有转化任务必须遵循以下流程，禁止跳过用户确认步骤：**

1. **第一步：扫描文件**
   - 识别所有需要转化的 C++ 风格 API
   - 统计每种 API 的出现次数和位置

2. **第二步：备份 before 编译产物**
    - ⚠️ **强制检测 `-g` 编译选项**：检查 `ascendc_impl_build.py` 中是否包含 `-g` 选项
    - 若没有 `-g`，**强制添加 `-g`** 后再编译（添加后不需要删除）
    - 编译原始代码（C++ 风格）：`bash build.sh --opkernel --soc=ascend950 --ops={op_name}`
    - 备份 .o 文件到 `before_o/` 目录
    - 输出备份位置

3. **第三步：生成转化方案**
   - 列出所有待转化的 API 及其目标映射
   - **使用 `question` 工具将完整方案提交用户确认**
   - 等待用户确认后才能执行修改

4. **第四步：执行转化**
    - ⚠️⚠️⚠️ **强制添加对应头文件**（根据 API 类型添加对应头文件，不添加会导致编译报错）
      - 必须添加：`#include "simt_api/asc_simt.h"`
      - bf16 转换必须添加：`#include "simt_api/asc_bf16.h"`
      - fp16/half 转换必须添加：`#include "simt_api/asc_fp16.h"`
      - float32 ↔ int/uint 转换必须添加：`#include "simt_api/device_functions.h"`
      - Atomic 操作必须同时添加：`device_atomic_functions.h` + `asc_fp16.h` + `asc_bf16.h`
    - ⚠️ **头文件必须放在 namespace 外部**
    - ⚠️ **添加头文件后不需要删除**
    - 使用 `sed` 工具执行 API 替换
    - 使用 `git diff` 验证结果

5. **第五步：生成 after 编译产物**
   - 编译转换后代码（C 风格）：`bash build.sh --opkernel --soc=ascend950 --ops={op_name}`
   - 备份 .o 文件到 `after_o/` 目录
   - 输出保存位置

6. **第六步：对比分析**
   - 对比 before/after .o 文件大小
   - 在报告中输出详细对比结果

### 编译产物备份与对比

**备份目录结构**：
```
{op_root}/
├── before_o/           # 转换前的编译产物
│   └── *.o             # Kernel 二进制文件
│   └── *.json          # Kernel 元数据
├── after_o/            # 转换后的编译产物
│   └── *.o             # Kernel 二进制文件
│   └── *.json          # Kernel 元数据
└── *_simt_api_conversion.md  # 转换报告（含对比）
```

**备份执行步骤**：

```bash
# Step 0: ⚠️⚠️⚠️ 强制检测并添加 -g 编译选项（必须在编译前执行！）
# 注意：ascendc_impl_build.py 位于算子仓的 scripts/util/ 目录下
# 路径格式：{ops_repo}/scripts/util/ascendc_impl_build.py（ops_repo 为算子所在仓库，不限于特定仓库）

# 根据算子所在仓库确定路径
OPS_REPO="/home/developer/skills/teams/{ops_repo}"  # 根据实际算子仓路径调整
BUILD_FILE="${OPS_REPO}/scripts/util/ascendc_impl_build.py"

# 检查是否包含 -g 选项
if ! grep -q "\-g" "${BUILD_FILE}"; then
    echo "⚠️ 未检测到 -g 编译选项，正在强制添加..."
    # 查找 cflags 参数行并添加 -g
    sed -i 's/cflags\s*=\s*\[/cflags = ["-g", /' "${BUILD_FILE}"
    echo "✅ 已添加 -g 编译选项到 ${BUILD_FILE}"
else
    echo "✅ 已检测到 -g 编译选项，无需添加"
fi
# 注意：添加 -g 后不需要删除，保持文件状态

# Step 1: 定义路径变量
OP_ROOT="/home/developer/skills/teams/ops-nn/pooling/{op_name}"
BINARY_DIR="/home/developer/skills/teams/ops-nn/build/binary/ascend950/bin/ascend950/{op_name}"

# Step 2: 编译原始代码（before）
cd /home/developer/skills/teams/ops-nn
bash build.sh --opkernel --soc=ascend950 --ops={op_name}

# Step 3: 创建备份目录并备份 before .o
mkdir -p ${OP_ROOT}/before_o
cp -r ${BINARY_DIR}/*.o ${OP_ROOT}/before_o/
cp -r ${BINARY_DIR}/*.json ${OP_ROOT}/before_o/

# Step 4: 执行 API 转换（使用 sed 工具）

# Step 5: 编译转换后代码（after）
bash build.sh --opkernel --soc=ascend950 --ops={op_name}

# Step 6: 创建备份目录并备份 after .o
mkdir -p ${OP_ROOT}/after_o
cp -r ${BINARY_DIR}/*.o ${OP_ROOT}/after_o/
cp -r ${BINARY_DIR}/*.json ${OP_ROOT}/after_o/

# Step 7: 对比文件大小
echo "=== Before .o 文件 ===" && ls -la ${OP_ROOT}/before_o/*.o
echo "=== After .o 文件 ===" && ls -la ${OP_ROOT}/after_o/*.o
```

**报告必须包含的内容**：

| 内容 | 说明 |
|------|------|
| -g 编译选项检测结果 | 是否检测到 `-g`，是否需要添加 |
| **头文件添加记录（强制）** | 记录添加的所有头文件及添加位置（强制记录） |
| before_o 目录路径 | 转换前编译产物存放位置 |
| after_o 目录路径 | 转换后编译产物存放位置 |
| 文件大小对比表 | before vs after 每个文件的大小对比 |
| 编译命令 | 记录具体的编译命令 |

**报告模板示例**：

```markdown
## 编译产物对比

### -g 编译选项检测
| 检测项 | 结果 |
|-------|------|
| 是否检测到 -g | ✅ 已检测到 / ❌ 未检测到 |
| 是否需要添加 | 否 / 是（已添加） |
| 修改文件路径 | `{ops_repo}/scripts/util/ascendc_impl_build.py`（ops_repo 为算子所在仓库） |

### 头文件添加记录（强制添加）
| 头文件 | 是否添加 | 添加位置 |
|-------|---------|---------|
| `simt_api/asc_simt.h` | ✅ 强制添加 | namespace 外部 |
| `simt_api/asc_bf16.h` | ✅/❌（根据是否有 bf16 转换） | namespace 外部 |
| `simt_api/asc_fp16.h` | ✅/❌（根据是否有 fp16/half 转换） | namespace 外部 |
| `simt_api/device_functions.h` | ✅/❌（根据是否有 float32 ↔ int/uint 转换） | namespace 外部 |
| `simt_api/device_atomic_functions.h` | ✅/❌（根据是否有 Atomic 操作） | namespace 外部 |

### 备份位置
| 阶段 | 目录路径 |
|------|---------|
| before（C++风格） | `{op_root}/before_o/` |
| after（C风格） | `{op_root}/after_o/` |

### 文件大小对比
| 文件名 | before 大小 | after 大 size | 差异 |
|--------|------------|--------------|------|
| Kernel_xxx.o | 86544 bytes | 86520 bytes | -24 bytes |
| Kernel_yyy.o | 77944 bytes | 77968 bytes | +24 bytes |

### Kernel 二进制原始路径
```
/home/developer/skills/teams/ops-nn/build/binary/ascend950/bin/ascend950/{op_name}/
```
```

### ⚠️⚠️⚠️ 重要：编译前强制检测 `-g` 选项

**所有编译任务必须先检测 `-g` 编译选项，这是强制步骤！**

#### 检测步骤

1. **检测文件位置**：
   - 路径格式：`{ops_repo}/scripts/util/ascendc_impl_build.py`
   - `{ops_repo}` 为算子所在的仓库根目录（如 `ops-nn`、`ops-math`、`ops-cv` 等，不限于特定仓库）
   - 完整路径示例：`/home/developer/skills/teams/{ops_repo}/scripts/util/ascendc_impl_build.py`
2. **检测方法**：使用 `grep -q "\-g" ${BUILD_FILE}` 检查是否包含 `-g`
3. **处理规则**：
   - ✅ 已包含 `-g`：直接编译，无需修改
   - ❌ 未包含 `-g`：**强制添加 `-g`**，然后编译

#### 添加 `-g` 的方法

```bash
# 查找 cflags 参数行并添加 -g
sed -i 's/cflags\s*=\s*\[/cflags = ["-g", /' "${BUILD_FILE}"
```

#### ⚠️ 重要注意事项

- **添加 `-g` 后不需要删除**：保持文件状态，不做还原操作
- **必须在编译前检测**：禁止跳过此步骤直接编译
- **报告必须记录检测结果**：记录是否检测到 `-g`、是否添加、添加位置

### 确认规则

**所有 API 转化都必须先询问用户确认，包括但不限于：**

| C++ API | 目标 C API | 需要确认 |
|---------|-----------|---------|
| `Simt::IsNan` | `isnan` | ✅ 是 |
| `Simt::Dim3` | `dim3` | ✅ 是 |
| `Simt::Min` | `min`（整数）/ `fminf`（float）| ✅ 是 |
| `Simt::Max` | `max`（整数）/ `fmaxf`（float）| ✅ 是 |
| `Simt::GetThreadNum()` | `blockDim.x` (默认) | ✅ 是 |
| `Simt::GetThreadNum<1>()` | `blockDim.y` | ✅ 是 |
| `Simt::GetThreadNum<2>()` | `blockDim.z` | ✅ 是 |
| `Simt::GetThreadIdx()` | `threadIdx.x` (默认) | ✅ 是 |
| `Simt::GetThreadIdx<1>()` | `threadIdx.y` | ✅ 是 |
| `Simt::GetThreadIdx<2>()` | `threadIdx.z` | ✅ 是 |
| `Simt::GetBlockIdx()` | `blockIdx.x` | ✅ 是 |
| `Simt::GetBlockNum()` | `gridDim.x` | ✅ 是 |
| `Simt::UintDiv` | 保持原样 | ✅ 是 |
| `Simt::VF_CALL` | `asc_vf_call` | ✅ 是 |
| `Simt::Cast<bfloat16_t, float, ...>` | `__bfloat162float` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN>` | `__float2bfloat16_rn` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC>` | `__float2bfloat16_rz` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR>` | `__float2bfloat16_rd` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL>` | `__float2bfloat16_ru` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND>` | `__float2bfloat16_rna` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<float, bfloat16_t, ..., SatMode::SAT>` | `_rn_sat` / `_rz_sat` / `_rd_sat` / `_ru_sat` / `_rna_sat` + 添加 `asc_bf16.h` | ✅ 是 |
| `Simt::Cast<half, float, ...>` | `__half2float` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_EVEN>` | `__float2half_rn` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_TRUNC>` | `__float2half_rz` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_FLOOR>` | `__float2half_rd` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_CEIL>` | `__float2half_ru` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, RoundMode::CAST_ROUND>` | `__float2half_rna` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, half, ..., SatMode::SAT>` | `_rn_sat` / `_rz_sat` / `_rd_sat` / `_ru_sat` / `_rna_sat` + 添加 `asc_fp16.h` | ✅ 是 |
| `Simt::Cast<float, int, RoundMode::CAST_EVEN>` | `__float2int_rn` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, int, RoundMode::CAST_TRUNC>` | `__float2int_rz` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, int, RoundMode::CAST_FLOOR>` | `__float2int_rd` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, int, RoundMode::CAST_CEIL>` | `__float2int_ru` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, uint, RoundMode::CAST_EVEN>` | `__float2uint_rn` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, uint, RoundMode::CAST_TRUNC>` | `__float2uint_rz` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, uint, RoundMode::CAST_FLOOR>` | `__float2uint_rd` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<float, uint, RoundMode::CAST_CEIL>` | `__float2uint_ru` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<int, float, RoundMode::CAST_EVEN>` | `__int2float_rn` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<int, float, RoundMode::CAST_TRUNC>` | `__int2float_rz` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<int, float, RoundMode::CAST_FLOOR>` | `__int2float_rd` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<int, float, RoundMode::CAST_CEIL>` | `__int2float_ru` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<uint, float, RoundMode::CAST_EVEN>` | `__uint2float_rn` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<uint, float, RoundMode::CAST_TRUNC>` | `__uint2float_rz` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<uint, float, RoundMode::CAST_FLOOR>` | `__uint2float_rd` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Cast<uint, float, RoundMode::CAST_CEIL>` | `__uint2float_ru` + 添加 `device_functions.h` | ✅ 是 |
| `Simt::Atomic*` (任何 Atomic 操作) | `asc_atomic_*` + **强制添加三个头文件** | ✅ 是 |

**⚠️ Atomic 操作头文件规则**：

| Atomic 操作类型 | 需要添加的头文件（必须同时添加，缺一不可） |
|----------------|----------------------------------------|
| 所有 Atomic 操作 (`AtomicAdd`/`AtomicSub`/`AtomicExch` 等) | `device_atomic_functions.h` + `asc_fp16.h` + `asc_bf16.h` |

**确认示例**：
```
发现以下 C++ API 需要转化：

1. Simt::IsNan → isnan (1处)
2. Simt::GetThreadNum() → blockDim.x (4处)
3. Simt::GetThreadIdx() → threadIdx.x (2处)
4. Simt::UintDiv → 请选择：保持原样 或 使用 __umulhi 实现 (7处)
5. Simt::VF_CALL → asc_vf_call (4处)
6. Simt::Dim3 → dim3 (4处)
7. Simt::Cast<bfloat16_t, float, RoundMode::CAST_EVEN> → __bfloat162float + 添加 asc_bf16.h (3处)
8. Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN> → __float2bfloat16_rn + 添加 asc_bf16.h (2处)
9. Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC> → __float2bfloat16_rz + 添加 asc_bf16.h (1处)
10. Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR> → __float2bfloat16_rd + 添加 asc_bf16.h (1处)
11. Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL> → __float2bfloat16_ru + 添加 asc_bf16.h (1处)
12. Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND> → __float2bfloat16_rna + 添加 asc_bf16.h (1处)
13. Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN, SatMode::SAT> → __float2bfloat16_rn_sat + 添加 asc_bf16.h (1处)
14. Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC, SatMode::SAT> → __float2bfloat16_rz_sat + 添加 asc_bf16.h (1处)
15. Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR, SatMode::SAT> → __float2bfloat16_rd_sat + 添加 asc_bf16.h (1处)
16. Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL, SatMode::SAT> → __float2bfloat16_ru_sat + 添加 asc_bf16.h (1处)
17. Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND, SatMode::SAT> → __float2bfloat16_rna_sat + 添加 asc_bf16.h (1处)
18. Simt::Cast<half, float, RoundMode::CAST_EVEN> → __half2float + 添加 asc_fp16.h (2处)
19. Simt::Cast<float, half, RoundMode::CAST_EVEN> → __float2half_rn + 添加 asc_fp16.h (1处)
20. Simt::Cast<float, half, RoundMode::CAST_TRUNC> → __float2half_rz + 添加 asc_fp16.h (1处)
21. Simt::Cast<float, half, RoundMode::CAST_EVEN, SatMode::SAT> → __float2half_rn_sat + 添加 asc_fp16.h (1处)
22. Simt::Cast<float, int, RoundMode::CAST_EVEN> → __float2int_rn + 添加 device_functions.h (2处)
23. Simt::Cast<float, int, RoundMode::CAST_TRUNC> → __float2int_rz + 添加 device_functions.h (1处)
24. Simt::Cast<float, uint, RoundMode::CAST_EVEN> → __float2uint_rn + 添加 device_functions.h (1处)
25. Simt::Cast<int, float, RoundMode::CAST_EVEN> → __int2float_rn + 添加 device_functions.h (1处)
26. Simt::AtomicAdd<int32_t> → asc_atomic_add + ⚠️ 强制添加三个头文件 (device_atomic_functions.h + asc_fp16.h + asc_bf16.h) (3处)

是否确认执行以上转化？
```

## 转化规则

## ⚠️ 重要： 头文件包含

**所有 SIMT API 转换任务的第一步就是添加头文件！**

使用 C 风格 API 时，**必须**包含以下头文件：
```cpp
#include "simt_api/asc_simt.h"
```

该头文件聚合了所有 SIMT C 风格 API（原子操作、Warp 操作、 数学函数、 同步函数等)。

**⚠️ 特殊类型转换需要额外头文件**：

| 数据类型 | 需要添加的头文件 | 触发条件 |
|---------|-----------------|---------|
| bf16 (`bfloat16_t`) | `#include "simt_api/asc_bf16.h"` | 使用 `Simt::Cast<bfloat16_t, ...>` 或 `Simt::Cast<..., bfloat16_t>` |
| fp16 (`half`) | `#include "simt_api/asc_fp16.h"` | 使用 `Simt::Cast<half, ...>` 或 `Simt::Cast<..., half>` |
| float32 (`float` ↔ int/uint) | `#include "simt_api/device_functions.h"` | 使用 `Simt::Cast<float, int/uint, ...>` 或 `Simt::Cast<int/uint, float, ...>` |

**⚠️⚠️⚠️ 重要：头文件必须强制添加！**

**所有头文件的添加都是强制性的，不可跳过！**

| 触发条件 | 必须添加的头文件 | 强制要求 |
|---------|-----------------|---------|
| 任何 SIMT API 转换 | `simt_api/asc_simt.h` | **强制添加** |
| bf16 类型转换 | `simt_api/asc_bf16.h` | **强制添加** |
| fp16/half 类型转换 | `simt_api/asc_fp16.h` | **强制添加** |
| float32 ↔ int/uint 类型转换 | `simt_api/device_functions.h` | **强制添加** |
| Atomic 操作 | `device_atomic_functions.h` + `asc_fp16.h` + `asc_bf16.h` | **强制同时添加三个（缺一不可）** |

**⚠️ 不添加对应头文件会导致编译报错！**
**⚠️ 头文件必须放在 namespace 外部！**
**⚠️ 添加头文件后不需要删除！**

**⚠️⚠️⚠️ 重要：Atomic 操作必须强制添加三个头文件！**

当检测到 **Atomic 操作**（如 `Simt::AtomicAdd`、`Simt::AtomicSub` 等）时，**必须同时添加以下三个头文件**，否则会导致编译报错：

```cpp
#include "simt_api/device_atomic_functions.h"  // ✅ Atomic 操作必需
#include "simt_api/asc_fp16.h"                  // ✅ Atomic 操作必需
#include "simt_api/asc_bf16.h"                  // ✅ Atomic 操作必需
```

**⚠️ 注意：这三个头文件必须同时添加，缺一不可！**

**示例**：检测到 bf16/fp16/float32 类型转换时：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "simt_api/asc_simt.h"
#include "simt_api/asc_bf16.h"  // ✅ bf16 类型转换必需
#include "simt_api/asc_fp16.h"  // ✅ fp16/half 类型转换必需
#include "simt_api/device_functions.h"  // ✅ float32 ↔ int/uint 类型转换必需

namespace MyNamespace {
using namespace AscendC;
// ...
}
```

**⚠️ 关键规则： 头文件 `#include "simt_api/asc_simt.h"` **必须放在 namespace 外部**，不能放在 namespace 内部！

**正确示例**：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "simt_api/asc_simt.h"  // ✅ 在 namespace 外部

namespace MyNamespace {
using namespace AscendC;
// ...
}
```

**错误示例**：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"

namespace MyNamespace {
#include "simt_api/asc_simt.h"  // ❌ 不能在 namespace 内部
using namespace AscendC;
// ...
}
```

### 2. 添加头文件的方法（⚠️⚠️⚠️ 强制添加）

**所有头文件的添加都是强制性的，不可跳过！不添加会导致编译报错！**

使用 `sed` 工具在 `#include` 列后插入：

```bash
# ⚠️⚠️⚠️ 强制添加基础头文件（任何 SIMT API 转换都必须添加）
sed -i '20a #include "simt_api/asc_simt.h"' masked_scatter_with_position.h

# ⚠️ 强制添加对应类型头文件（不添加会导致编译报错！）
# 检测到 bf16 → 强制添加 asc_bf16.h
sed -i '21a #include "simt_api/asc_bf16.h"' masked_scatter_with_position.h

# 检测到 fp16/half → 强制添加 asc_fp16.h
sed -i '22a #include "simt_api/asc_fp16.h"' masked_scatter_with_position.h

# 检测到 float32 ↔ int/uint → 强制添加 device_functions.h
sed -i '23a #include "simt_api/device_functions.h"' masked_scatter_with_position.h

# ⚠️⚠️⚠️ Atomic 操作 → 强制同时添加三个头文件（缺一不可！）
sed -i '24a #include "simt_api/device_atomic_functions.h"' masked_scatter_with_position.h
sed -i '25a #include "simt_api/asc_fp16.h"' masked_scatter_with_position.h
sed -i '26a #include "simt_api/asc_bf16.h"' masked_scatter_with_position.h
```

**⚠️ 头文件强制添加规则**：

| API 类型 | 必须添加的头文件 | 强制要求 |
|---------|-----------------|---------|
| 任何 SIMT API 转换 | `simt_api/asc_simt.h` | **强制添加** |
| bf16 类型转换 | `simt_api/asc_bf16.h` | **强制添加** |
| fp16/half 类型转换 | `simt_api/asc_fp16.h` | **强制添加** |
| float32 ↔ int/uint 类型转换 | `simt_api/device_functions.h` | **强制添加** |
| Atomic 操作 | `device_atomic_functions.h` + `asc_fp16.h` + `asc_bf16.h` | **强制同时添加三个** |

**⚠️ 注意事项**：
- 根据文件结构调整行号，常见的位置是在 `#include "kernel_tiling/kernel_tiling.h"` 之后
- **头文件必须放在 namespace 外部**
- **添加头文件后不需要删除**
- **不添加对应头文件会导致编译报错！**

该头文件聚合了所有 SIMT C 风格 API（原子操作、Warp 操作、数学函数、同步函数等）。

**⚠️ 重要： 头文件必须放在 namespace 外部，不能放在 namespace 内部！**

**正确示例**：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"
#include "simt_api/asc_simt.h"  // ✅ 在 namespace 外部

namespace MyNamespace {
using namespace AscendC;
// ...
}
```

**错误示例**：
```cpp
#include "kernel_operator.h"
#include "kernel_tiling/kernel_tiling.h"

namespace MyNamespace {
#include "simt_api/asc_simt.h"  // ❌ 不能在 namespace 内部
using namespace AscendC;
// ...
}
```

### 2. 命名空间移除
- **C++ 风格**: `AscendC::Simt::FunctionName()`
- **C 风格**: `asc_function_name()` 或 `__function_name()`

### 3. 函数命名转换
- 驼峰命名法转下划线命名法
- 添加 `asc_` 前缀（原子操作、内存操作等）
- 添加 `__` 前缀（类型转换函数）
- 保持数学函数原名（如 `sinf`, `cosf`）

### 4. 模板函数特化
- 模板参数变为具体类型重载
- 为每种支持的类型（int32_t, uint32_t, float, int64_t, uint64_t）提供单独函数

### 5. 参数类型保持
- 保持 `__gm__`（全局内存）和 `__ubuf__`（统一缓冲区内存）修饰符
- 指针参数类型保持一致

### 6. 函数映射表

#### 原子操作
| C++ API | C API |
|---------|-------|
| `AtomicAdd<T>(__gm__ T*, T)` | `asc_atomic_add(__gm__ T*, T)` |
| `AtomicSub<T>(__gm__ T*, T)` | `asc_atomic_sub(__gm__ T*, T)` |
| `AtomicExch<T>(__gm__ T*, T)` | `asc_atomic_exch(__gm__ T*, T)` |
| `AtomicMax<T>(__gm__ T*, T)` | `asc_atomic_max(__gm__ T*, T)` |
| `AtomicMin<T>(__gm__ T*, T)` | `asc_atomic_min(__gm__ T*, T)` |
| `AtomicInc<T>(__gm__ T*, T)` | `asc_atomic_inc(__gm__ T*, T)` |
| `AtomicDec<T>(__gm__ T*, T)` | `asc_atomic_dec(__gm__ T*, T)` |
| `AtomicCas<T>(__gm__ T*, T, T)` | `asc_atomic_cas(__gm__ T*, T, T)` |
| `AtomicAnd<T>(__gm__ T*, T)` | `asc_atomic_and(__gm__ T*, T)` |
| `AtomicOr<T>(__gm__ T*, T)` | `asc_atomic_or(__gm__ T*, T)` |
| `AtomicXor<T>(__gm__ T*, T)` | `asc_atomic_xor(__gm__ T*, T)` |

#### Warp 级别操作
| C++ API | C API |
|---------|-------|
| `WarpAllSync(int32_t)` | `asc_all(int32_t)` |
| `WarpAnySync(int32_t)` | `asc_any(int32_t)` |
| `WarpBallotSync(int32_t)` | `asc_ballot(int32_t)` |
| `WarpActiveMask()` | `asc_activemask()` |
| `WarpShflSync<T>(T, int32_t, int32_t)` | `asc_shfl(T, int32_t, int32_t)` |
| `WarpShflUpSync<T>(T, uint32_t, int32_t)` | `asc_shfl_up(T, uint32_t, int32_t)` |
| `WarpShflDownSync<T>(T, uint32_t, int32_t)` | `asc_shfl_down(T, uint32_t, int32_t)` |
| `WarpShflXorSync<T>(T, int32_t, int32_t)` | `asc_shfl_xor(T, int32_t, int32_t)` |
| `WarpReduceAddSync<T>(T)` | `asc_reduce_add(T)` |
| `WarpReduceMaxSync<T>(T)` | `asc_reduce_max(T)` |
| `WarpReduceMinSync<T>(T)` | `asc_reduce_min(T)` |

#### 数学函数

**根据具体类型选择不同的替换方法：**

| C++ API | 类型 | C API |
|---------|------|-------|
| `Simt::Abs<int32_t>(x)` | int32_t | `abs(x)` |
| `Simt::Abs<int64_t>(x)` | int64_t | `llabs(x)` |
| `Simt::Abs<float>(x)` | float | `fabsf(x)` |
| `Simt::Fma<float>(x, y, z)` | float | `fmaf(x, y, z)` |
| `Simt::Max<int8_t/16_t/32_t/64_t>(x, y)` | 有符号整数 | `max(x, y)` |
| `Simt::Max<uint8_t/16_t/32_t/64_t>(x, y)` | 无符号整数 | `max(x, y)` |
| `Simt::Max<float>(x, y)` | float | `fmaxf(x, y)` |
| `Simt::Min<int8_t/16_t/32_t/64_t>(x, y)` | 有符号整数 | `min(x, y)` |
| `Simt::Min<uint8_t/16_t/32_t/64_t>(x, y)` | 无符号整数 | `min(x, y)` |
| `Simt::Min<float>(x, y)` | float | `fminf(x, y)` |
| `Simt::Fdim<float>(x, y)` | float | `fdimf(x, y)` |
| `Simt::Mod<float>(x, y)` | float | `fmodf(x, y)` |
| `Simt::Remainder<float>(x, y)` | float | `remainderf(x, y)` |
| `Simt::CopySign<float>(x, y)` | float | `copysignf(x, y)` |
| `Simt::NearbyInt<float>(x)` | float | `nearbyintf(x)` |
| `Simt::NextAfter<float>(x, y)` | float | `nextafterf(x, y)` |

**Min/Max 转换规则**：
- 整数类型（int8_t, int16_t, int32_t, int64_t, uint8_t, uint16_t, uint32_t, uint64_t）：使用 `min`/`max`
- float 类型：使用 `fminf`/`fmaxf`
- half 类型：使用 `fminf`/`fmaxf`（需先转为 float）

#### 类型转换

**⚠️ 重要：bf16/fp16 数据类型转换需要额外头文件**

对于 `bfloat16_t` 相关的类型转换，**必须**额外包含以下头文件：
```cpp
#include "simt_api/asc_bf16.h"  // bf16 类型转换必需
```

对于 `half` (fp16) 相关的类型转换，**必须**额外包含以下头文件：
```cpp
#include "simt_api/asc_fp16.h"  // fp16/half 类型转换必需
```

**bf16 类型转换映射表**：

| C++ API | C API | 说明 |
|---------|-------|------|
| `Simt::Cast<bfloat16_t, float, RoundMode::CAST_EVEN>` | `__bfloat162float(val)` | bf16 → float，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN>` | `__float2bfloat16_rn(val)` | float → bf16 (CAST_RINT)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC>` | `__float2bfloat16_rz(val)` | float → bf16 (CAST_TRUNC)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR>` | `__float2bfloat16_rd(val)` | float → bf16 (CAST_FLOOR)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL>` | `__float2bfloat16_ru(val)` | float → bf16 (CAST_CEIL)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND>` | `__float2bfloat16_rna(val)` | float → bf16 (CAST_ROUND)，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN, SatMode::SAT>` | `__float2bfloat16_rn_sat(val)` | float → bf16 + 饱和模式，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC, SatMode::SAT>` | `__float2bfloat16_rz_sat(val)` | float → bf16 (TRUNC) + 饱和模式，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR, SatMode::SAT>` | `__float2bfloat16_rd_sat(val)` | float → bf16 (FLOOR) + 饱和模式，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL, SatMode::SAT>` | `__float2bfloat16_ru_sat(val)` | float → bf16 (CEIL) + 饱和模式，需要 `asc_bf16.h` |
| `Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND, SatMode::SAT>` | `__float2bfloat16_rna_sat(val)` | float → bf16 (ROUND) + 饱和模式，需要 `asc_bf16.h` |

**fp16 (half) 类型转换映射表**：

| C++ API | C API | 说明 |
|---------|-------|------|
| `Simt::Cast<half, float, RoundMode::CAST_EVEN>` | `__half2float(val)` | half → float，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_EVEN>` | `__float2half_rn(val)` | float → half (CAST_RINT)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_TRUNC>` | `__float2half_rz(val)` | float → half (CAST_TRUNC)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_FLOOR>` | `__float2half_rd(val)` | float → half (CAST_FLOOR)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_CEIL>` | `__float2half_ru(val)` | float → half (CAST_CEIL)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_ROUND>` | `__float2half_rna(val)` | float → half (CAST_ROUND)，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_EVEN, SatMode::SAT>` | `__float2half_rn_sat(val)` | float → half + 饱和模式，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_TRUNC, SatMode::SAT>` | `__float2half_rz_sat(val)` | float → half (TRUNC) + 饱和模式，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_FLOOR, SatMode::SAT>` | `__float2half_rd_sat(val)` | float → half (FLOOR) + 饱和模式，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_CEIL, SatMode::SAT>` | `__float2half_ru_sat(val)` | float → half (CEIL) + 饱和模式，需要 `asc_fp16.h` |
| `Simt::Cast<float, half, RoundMode::CAST_ROUND, SatMode::SAT>` | `__float2half_rna_sat(val)` | float → half (ROUND) + 饱和模式，需要 `asc_fp16.h` |

**float32 ↔ int/uint 类型转换映射表**：

| C++ API | C API | 说明 |
|---------|-------|------|
| `Simt::Cast<float, int, RoundMode::CAST_EVEN>` | `__float2int_rn(val)` | float → int (CAST_RINT)，需要 `device_functions.h` |
| `Simt::Cast<float, int, RoundMode::CAST_TRUNC>` | `__float2int_rz(val)` | float → int (CAST_TRUNC)，需要 `device_functions.h` |
| `Simt::Cast<float, int, RoundMode::CAST_FLOOR>` | `__float2int_rd(val)` | float → int (CAST_FLOOR)，需要 `device_functions.h` |
| `Simt::Cast<float, int, RoundMode::CAST_CEIL>` | `__float2int_ru(val)` | float → int (CAST_CEIL)，需要 `device_functions.h` |
| `Simt::Cast<float, uint, RoundMode::CAST_EVEN>` | `__float2uint_rn(val)` | float → uint (CAST_RINT)，需要 `device_functions.h` |
| `Simt::Cast<float, uint, RoundMode::CAST_TRUNC>` | `__float2uint_rz(val)` | float → uint (CAST_TRUNC)，需要 `device_functions.h` |
| `Simt::Cast<float, uint, RoundMode::CAST_FLOOR>` | `__float2uint_rd(val)` | float → uint (CAST_FLOOR)，需要 `device_functions.h` |
| `Simt::Cast<float, uint, RoundMode::CAST_CEIL>` | `__float2uint_ru(val)` | float → uint (CAST_CEIL)，需要 `device_functions.h` |
| `Simt::Cast<int, float, RoundMode::CAST_EVEN>` | `__int2float_rn(val)` | int → float (CAST_RINT)，需要 `device_functions.h` |
| `Simt::Cast<int, float, RoundMode::CAST_TRUNC>` | `__int2float_rz(val)` | int → float (CAST_TRUNC)，需要 `device_functions.h` |
| `Simt::Cast<int, float, RoundMode::CAST_FLOOR>` | `__int2float_rd(val)` | int → float (CAST_FLOOR)，需要 `device_functions.h` |
| `Simt::Cast<int, float, RoundMode::CAST_CEIL>` | `__int2float_ru(val)` | int → float (CAST_CEIL)，需要 `device_functions.h` |
| `Simt::Cast<uint, float, RoundMode::CAST_EVEN>` | `__uint2float_rn(val)` | uint → float (CAST_RINT)，需要 `device_functions.h` |
| `Simt::Cast<uint, float, RoundMode::CAST_TRUNC>` | `__uint2float_rz(val)` | uint → float (CAST_TRUNC)，需要 `device_functions.h` |
| `Simt::Cast<uint, float, RoundMode::CAST_FLOOR>` | `__uint2float_rd(val)` | uint → float (CAST_FLOOR)，需要 `device_functions.h` |
| `Simt::Cast<uint, float, RoundMode::CAST_CEIL>` | `__uint2float_ru(val)` | uint → float (CAST_CEIL)，需要 `device_functions.h` |
| `Cast<RoundMode, T>(T)` | 其他类型转换 | 其他类型转换 |

**bf16/fp16/float32 类型转换命名规则**：
- `RoundMode::CAST_EVEN` 或 `CAST_RINT` → 接口后缀 `_rn`（round to nearest even）
- `RoundMode::CAST_TRUNC` → 接口后缀 `_rz`（round toward zero）
- `RoundMode::CAST_FLOOR` → 接口后缀 `_rd`（round down）
- `RoundMode::CAST_CEIL` → 接口后缀 `_ru`（round up）
- `RoundMode::CAST_ROUND` → 接口后缀 `_rna`（round to nearest, away from zero）
- 存在 `SatMode::SAT` → 接口后缀 `_sat`（saturation mode）
- 组合使用：`_rn_sat` / `_rz_sat` / `_rd_sat` / `_ru_sat` / `_rna_sat`

#### 内存操作
| C++ API | C API |
|---------|-------|
| `Load<T>(__gm__ T*)` | `asc_ldcg(__gm__ T*)` / `asc_ldca(__gm__ T*)` |
| `Store<T>(__gm__ T*, T)` | `asc_stcg(__gm__ T*, T)` / `asc_stwt(__gm__ T*, T)` |

#### 同步函数
| C++ API | C API |
|---------|-------|
| `ThreadBarrier()` | `asc_syncthreads()` |
| `ThreadFence()` | `asc_threadfence()` |

#### 线程/块维度操作

根据模板参数决定维度，无模板参数时默认使用 `.x`：

| C++ API | C API |
|---------|-------|
| `Simt::GetThreadNum()` | `blockDim.x` |
| `Simt::GetThreadNum<1>()` | `blockDim.y` |
| `Simt::GetThreadNum<2>()` | `blockDim.z` |
| `Simt::GetThreadIdx()` | `threadIdx.x` |
| `Simt::GetThreadIdx<1>()` | `threadIdx.y` |
| `Simt::GetThreadIdx<2>()` | `threadIdx.z` |
| `Simt::GetBlockIdx()` | `blockIdx.x` |
| `Simt::GetBlockNum()` | `gridDim.x` |

#### 快速除法操作

**`Simt::UintDiv` 必须保持原样，不能转换。**

`Simt::UintDiv` 只支持无符号类型（`uint32_t` 和 `uint64_t`），调用时需添加类型转换：

```cpp
// ✅ 正确：添加 static_cast 类型转换
FASTDIV_T dim0Idx = Simt::UintDiv(static_cast<FASTDIV_T>(index), m0, shift0);

// ❌ 错误：类型不匹配会导致编译错误
FASTDIV_T dim0Idx = Simt::UintDiv(index, m0, shift0);  // 如果 index 是 signed 类型
```

### 7. 示例

#### 原子操作转化
```cpp
// C++ 风格
AscendC::Simt::AtomicAdd<int32_t>(address, value);

// C 风格
asc_atomic_add(address, value);
```

#### Warp 操作转化
```cpp
// C++ 风格
int32_t result = AscendC::Simt::WarpShflSync<int32_t>(var, srcLane, width);

// C 风格
int32_t result = asc_shfl(var, srcLane, width);
```

#### 数学函数转化
```cpp
// C++ 风格
float result = AscendC::Simt::Abs<float>(x);

// C 风格
float result = fabsf(x);
```

## 注意事项

### ⚠️ 关键：使用 sed 工具进行字符串替换

**所有 API 替换必须使用 `sed` 工具，禁止使用 `edit` 工具！**

**原因**：`edit` 工具会自动重新格式化文件（缩进、空格、换行等），导致大量非 API 相关的格式修改，破坏代码审查和版本对比。

**正确做法**：
```bash
# 1. 添加头文件（在指定行后插入）
sed -i '23a #include "simt_api/asc_simt.h"' {file}

# 2. 替换简单 API
sed -i 's/Simt::IsNan/isnan/g' {file}
sed -i 's/Simt::Dim3/dim3/g' {file}
# Min/Max 替换（整数类型使用 min/max，float 类型需手动改为 fminf/fmaxf）
sed -i 's/Simt::Min(/min(/g' {file}
sed -i 's/Simt::Max(/max(/g' {file}

# 3. 替换函数调用（注意括号转义）
# GetThreadNum() 默认转为 blockDim.x，带模板参数时：
sed -i 's/Simt::GetThreadNum()/blockDim.x/g' {file}
sed -i 's/Simt::GetThreadNum<1>()/blockDim.y/g' {file}
sed -i 's/Simt::GetThreadNum<2>()/blockDim.z/g' {file}
# GetThreadIdx() 默认转为 threadIdx.x，带模板参数时：
sed -i 's/Simt::GetThreadIdx()/threadIdx.x/g' {file}
sed -i 's/Simt::GetThreadIdx<1>()/threadIdx.y/g' {file}
sed -i 's/Simt::GetThreadIdx<2>()/threadIdx.z/g' {file}
# GetBlockIdx() 和 GetBlockNum() 转换：
sed -i 's/Simt::GetBlockIdx()/blockIdx.x/g' {file}
sed -i 's/Simt::GetBlockNum()/gridDim.x/g' {file}
# Simt::UintDiv 保持原样，不转换

# 4. 替换模板函数
sed -i 's/Simt::VF_CALL</asc_vf_call</g' {file}
sed -i 's/Simt::VF_CALL<</asc_vf_call</g' {file}

# 5. 替换 bf16 类型转换（需要先添加 asc_bf16.h 头文件）
# bf16 → float
sed -i 's/Simt::Cast<bfloat16_t, float, RoundMode::CAST_EVEN>/__bfloat162float/g' {file}
# float → bf16 (RoundMode::CAST_EVEN 或 CAST_RINT → _rn)
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN>/__float2bfloat16_rn/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_RINT>/__float2bfloat16_rn/g' {file}
# float → bf16 (RoundMode::CAST_TRUNC → _rz)
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC>/__float2bfloat16_rz/g' {file}
# float → bf16 (RoundMode::CAST_FLOOR → _rd)
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR>/__float2bfloat16_rd/g' {file}
# float → bf16 (RoundMode::CAST_CEIL → _ru)
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL>/__float2bfloat16_ru/g' {file}
# float → bf16 (RoundMode::CAST_ROUND → _rna)
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND>/__float2bfloat16_rna/g' {file}
# float → bf16 + 饱和模式 (SatMode::SAT)
# CAST_EVEN + SAT
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_EVEN, SatMode::SAT>/__float2bfloat16_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_RINT, SatMode::SAT>/__float2bfloat16_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_EVEN, AscendC::Simt::SatMode::SAT>/__float2bfloat16_rn_sat/g' {file}
# CAST_TRUNC + SAT
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_TRUNC, SatMode::SAT>/__float2bfloat16_rz_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_TRUNC, AscendC::Simt::SatMode::SAT>/__float2bfloat16_rz_sat/g' {file}
# CAST_FLOOR + SAT
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_FLOOR, SatMode::SAT>/__float2bfloat16_rd_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_FLOOR, AscendC::Simt::SatMode::SAT>/__float2bfloat16_rd_sat/g' {file}
# CAST_CEIL + SAT
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_CEIL, SatMode::SAT>/__float2bfloat16_ru_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_CEIL, AscendC::Simt::SatMode::SAT>/__float2bfloat16_ru_sat/g' {file}
# CAST_ROUND + SAT
sed -i 's/Simt::Cast<float, bfloat16_t, RoundMode::CAST_ROUND, SatMode::SAT>/__float2bfloat16_rna_sat/g' {file}
sed -i 's/Simt::Cast<float, bfloat16_t, AscendC::Simt::RoundMode::CAST_ROUND, AscendC::Simt::SatMode::SAT>/__float2bfloat16_rna_sat/g' {file}
# 注意：替换 bf16 相关 API 前，必须先添加 #include "simt_api/asc_bf16.h"

# 6. 替换 fp16/half 类型转换（需要先添加 asc_fp16.h 头文件）
# half → float
sed -i 's/Simt::Cast<half, float, RoundMode::CAST_EVEN>/__half2float/g' {file}
# float → half (RoundMode::CAST_EVEN 或 CAST_RINT → _rn)
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_EVEN>/__float2half_rn/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_RINT>/__float2half_rn/g' {file}
# float → half (RoundMode::CAST_TRUNC → _rz)
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_TRUNC>/__float2half_rz/g' {file}
# float → half (RoundMode::CAST_FLOOR → _rd)
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_FLOOR>/__float2half_rd/g' {file}
# float → half (RoundMode::CAST_CEIL → _ru)
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_CEIL>/__float2half_ru/g' {file}
# float → half (RoundMode::CAST_ROUND → _rna)
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_ROUND>/__float2half_rna/g' {file}
# float → half + 饱和模式 (SatMode::SAT)
# CAST_EVEN + SAT
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_EVEN, SatMode::SAT>/__float2half_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_RINT, SatMode::SAT>/__float2half_rn_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_EVEN, AscendC::Simt::SatMode::SAT>/__float2half_rn_sat/g' {file}
# CAST_TRUNC + SAT
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_TRUNC, SatMode::SAT>/__float2half_rz_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_TRUNC, AscendC::Simt::SatMode::SAT>/__float2half_rz_sat/g' {file}
# CAST_FLOOR + SAT
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_FLOOR, SatMode::SAT>/__float2half_rd_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_FLOOR, AscendC::Simt::SatMode::SAT>/__float2half_rd_sat/g' {file}
# CAST_CEIL + SAT
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_CEIL, SatMode::SAT>/__float2half_ru_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_CEIL, AscendC::Simt::SatMode::SAT>/__float2half_ru_sat/g' {file}
# CAST_ROUND + SAT
sed -i 's/Simt::Cast<float, half, RoundMode::CAST_ROUND, SatMode::SAT>/__float2half_rna_sat/g' {file}
sed -i 's/Simt::Cast<float, half, AscendC::Simt::RoundMode::CAST_ROUND, AscendC::Simt::SatMode::SAT>/__float2half_rna_sat/g' {file}
# 注意：替换 half 相关 API 前，必须先添加 #include "simt_api/asc_fp16.h"

# 7. 替换 float32 ↔ int/uint 类型转换（需要先添加 device_functions.h 头文件）
# float → int (各 RoundMode)
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_EVEN>/__float2int_rn/g' {file}
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_RINT>/__float2int_rn/g' {file}
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_TRUNC>/__float2int_rz/g' {file}
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_FLOOR>/__float2int_rd/g' {file}
sed -i 's/Simt::Cast<float, int, RoundMode::CAST_CEIL>/__float2int_ru/g' {file}
# float → uint (各 RoundMode)
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_EVEN>/__float2uint_rn/g' {file}
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_RINT>/__float2uint_rn/g' {file}
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_TRUNC>/__float2uint_rz/g' {file}
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_FLOOR>/__float2uint_rd/g' {file}
sed -i 's/Simt::Cast<float, uint, RoundMode::CAST_CEIL>/__float2uint_ru/g' {file}
# int → float (各 RoundMode)
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_EVEN>/__int2float_rn/g' {file}
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_RINT>/__int2float_rn/g' {file}
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_TRUNC>/__int2float_rz/g' {file}
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_FLOOR>/__int2float_rd/g' {file}
sed -i 's/Simt::Cast<int, float, RoundMode::CAST_CEIL>/__int2float_ru/g' {file}
# uint → float (各 RoundMode)
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_EVEN>/__uint2float_rn/g' {file}
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_RINT>/__uint2float_rn/g' {file}
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_TRUNC>/__uint2float_rz/g' {file}
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_FLOOR>/__uint2float_rd/g' {file}
sed -i 's/Simt::Cast<uint, float, RoundMode::CAST_CEIL>/__uint2float_ru/g' {file}
# 注意：替换 float32 ↔ int/uint 相关 API 前，必须先添加 #include "simt_api/device_functions.h"

# 8. 替换 Atomic 操作（⚠️ 必须先添加三个头文件：device_atomic_functions.h + asc_fp16.h + asc_bf16.h）
# ⚠️⚠️⚠️ 重要：Atomic 操作必须同时添加三个头文件，缺一不可！
# Atomic 操作替换
sed -i 's/Simt::AtomicAdd/asc_atomic_add/g' {file}
sed -i 's/Simt::AtomicSub/asc_atomic_sub/g' {file}
sed -i 's/Simt::AtomicExch/asc_atomic_exch/g' {file}
sed -i 's/Simt::AtomicMax/asc_atomic_max/g' {file}
sed -i 's/Simt::AtomicMin/asc_atomic_min/g' {file}
sed -i 's/Simt::AtomicInc/asc_atomic_inc/g' {file}
sed -i 's/Simt::AtomicDec/asc_atomic_dec/g' {file}
sed -i 's/Simt::AtomicCas/asc_atomic_cas/g' {file}
sed -i 's/Simt::AtomicAnd/asc_atomic_and/g' {file}
sed -i 's/Simt::AtomicOr/asc_atomic_or/g' {file}
sed -i 's/Simt::AtomicXor/asc_atomic_xor/g' {file}
# ⚠️ 注意：替换 Atomic API 前，必须同时添加以下三个头文件：
# #include "simt_api/device_atomic_functions.h"
# #include "simt_api/asc_fp16.h"
# #include "simt_api/asc_bf16.h"
```

**错误做法**（会导致格式改变）：
```bash
# ❌ 禁止使用 edit 工具
edit(oldString="Simt::IsNan", newString="isnan")  # 会自动重新格式化整个文件！
```

**验证方法**：
```bash
# 替换后检查 diff，应该只看到 API 相关的改动
git diff {file}
```
**错误做法**（会导致格式改变）：
```bash
# ❌ 禁止使用 edit 工具
edit(oldString="Simt::IsNan", newString="isnan")  # 会自动重新格式化整个文件！
```

### 其他注意事项

### 其他注意事项

1. **类型安全**: C++ API 提供编译时类型检查，C API 需要确保类型匹配。
2. **内存空间**: 保持 `__gm__` 和 `__ubuf__` 内存空间修饰符。
3. **架构限制**: 某些函数仅支持特定架构（如 3510、5102）。
4. **返回值**: 注意返回值类型的一致性。
5. **默认参数**: C++ API 的默认参数在 C API 中需要显式指定。

### 常见编译错误及修复

| 错误信息 | 原因 | 修复方法 |
|---------|------|---------|
| `error: use of undeclared identifier 'asc_uint_div'` | `asc_uint_div` 不存在 | 使用 `Simt::UintDiv`（保持原样） |
| `error: call to [host] function from [aicore] function` | 辅助函数缺少 `__aicore__` 标记 | 添加 `__aicore__` 到函数声明 |

### blockIdx/gridDim 使用规范

转换 `Simt::GetBlockIdx()` 和 `Simt::GetBlockNum()` 时，使用 `.x` 属性：

```cpp
// ✅ 正确：使用 .x 属性
for (IDX_T index = blockIdx.x * blockDim.x + threadIdx.x; ...)
```

## 使用场景

- 将 CUDA 风格代码移植到 Ascend 平台
- 维护兼容 CUDA 的代码库
- 性能优化时选择合适的 API 风格
- 理解两种 API 风格的对应关系