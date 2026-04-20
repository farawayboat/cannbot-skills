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
   - 编译原始代码（C++ 风格）：`bash build.sh --opkernel --soc=ascend950 --ops={op_name}`
   - 备份 .o 文件到 `before_o/` 目录
   - 输出备份位置

3. **第三步：生成转化方案**
   - 列出所有待转化的 API 及其目标映射
   - **使用 `question` 工具将完整方案提交用户确认**
   - 等待用户确认后才能执行修改

4. **第四步：执行转化**
   - **添加头文件** `#include "simt_api/asc_simt.h"`（⚠️ 必须放在 namespace 外部）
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
| before_o 目录路径 | 转换前编译产物存放位置 |
| after_o 目录路径 | 转换后编译产物存放位置 |
| 文件大小对比表 | before vs after 每个文件的大小对比 |
| 编译命令 | 记录具体的编译命令 |

**报告模板示例**：

```markdown
## 编译产物对比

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

**确认示例**：
```
发现以下 C++ API 需要转化：

1. Simt::IsNan → isnan (1处)
2. Simt::GetThreadNum() → blockDim.x (4处)
3. Simt::GetThreadIdx() → threadIdx.x (2处)
4. Simt::UintDiv → 请选择：保持原样 或 使用 __umulhi 实现 (7处)
5. Simt::VF_CALL → asc_vf_call (4处)
6. Simt::Dim3 → dim3 (4处)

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

### 2. 巻加头文件的方法

使用 `sed` 工具在 `#include` 列后插入：

```bash
# 在 kernel_operator.h 和 kernel_tiling/kernel_tiling.h 之后插入
sed -i '20a #include "simt_api/asc_simt.h"' masked_scatter_with_position.h

```

**注意**： 根据文件结构调整行号，常见的位置是：
- 在 `#include "kernel_tiling/kernel_tiling.h"` 之后
- 在自定义 tiling struct 头文件之后
- 在 `#include` 其他头文件的最后一行之后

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
| C++ API | C API |
|---------|-------|
| `Cast<RoundMode, T>(T)` | `__float2int_rn(float)` / `__float2uint_rn(float)` / `__int2float_rn(int)` 等 |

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