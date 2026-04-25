---
name: ascendc-simt-api-analyze
description: SIMT API 分析技能。用于分析SIMT kernel代码中使用的API（C++风格和C风格），生成详细的分析报告并落盘保存。支持自动识别API调用、统计使用频率、定位声明位置。
---

# SIMT API 分析技能

## 概述

本技能用于分析SIMT kernel代码中使用的API（C++风格和C风格），生成详细的分析报告并落盘保存。支持自动识别API调用、统计使用频率、定位声明位置。

## 使用场景

- 分析算子kernel中使用的SIMT API
- 评估API使用复杂度和依赖关系
- 生成技术文档和代码审查报告
- 对比不同kernel的API使用模式

---

## 分析流程

### 1. 识别目标文件

搜索模式：
```bash
**/*.h
```

### 2. 提取Cpp风格API

**命名空间**：`AscendC::Simt::`

**识别模式**：
- `Simt::FunctionName()` - 带命名空间调用
- `FunctionName()` - 使用 `using namespace` 后的直接调用
- `Simt::VF_CALL<>()` - 模板函数调用
- `Simt::Dim3` - 类型使用

**常见Cpp API列表**：

| API | 头文件 | 功能 |
|-----|--------|------|
| `GetThreadNum()` | `kernel_simt_common_intf.h` | 获取线程数 |
| `GetThreadIdx()` | `kernel_simt_common_intf.h` | 获取线程索引 |
| `GetBlockIdx()` | `kernel_simt_common_intf.h` | 获取块索引 |
| `GetBlockNum()` | `kernel_simt_common_intf.h` | 获取块数 |
| `GetWarpSize()` | `kernel_simt_common_intf.h` | 获取Warp大小 |
| `UintDiv()` | `kernel_simt_math_intf.h` | 无符号除法 |
| `Abs()` | `kernel_simt_math_intf.h` | 绝对值 |
| `Max()` | `kernel_simt_math_intf.h` | 最大值 |
| `Min()` | `kernel_simt_math_intf.h` | 最小值 |
| `IsNan()` | `kernel_simt_cmp_intf.h` | NaN检查 |
| `IsFinite()` | `kernel_simt_cmp_intf.h` | 有限数检查 |
| `IsInf()` | `kernel_simt_cmp_intf.h` | 无穷大检查 |
| `VF_CALL()` | `kernel_simt_utils.h` | 调用SIMT核函数 |
| `Dim3` | `kernel_simt_utils.h` | 三维维度类型 |
| `AtomicAdd()` | `kernel_simt_atomic_intf.h` | 原子加 |
| `WarpShflSync()` | `kernel_simt_warp_level_intf.h` | Warp数据交换 |

**头文件位置**：
```
asc-devkit/include/simt_api/cpp/kernel_simt_*.h
```

### 3. 提取C风格API

**命名规则**：
- `asc_` 前缀：原子操作、内存操作、同步函数
- `__` 前缀：类型转换函数
- 标准数学函数名：`sinf`, `cosf`, `fabsf` 等

**识别模式**：
- `asc_function_name()` - ASC函数
- `__function_name()` - 类型转换函数
- `function_name()` - 标准数学函数（需验证在simt_api中）

**常见C API列表**：

| API | 头文件 | 功能 |
|-----|--------|------|
| `asc_syncthreads()` | `device_sync_functions.h` | 线程同步 |
| `asc_threadfence()` | `device_sync_functions.h` | 内存栅栏 |
| `asc_atomic_add()` | `device_atomic_functions.h` | 原子加 |
| `asc_atomic_sub()` | `device_atomic_functions.h` | 原子减 |
| `asc_shfl()` | `device_warp_functions.h` | Warp shuffle |
| `asc_reduce_add()` | `device_warp_functions.h` | Warp归约 |
| `asc_ldcg()` | `device_functions.h` | 全局内存加载 |
| `asc_stcg()` | `device_functions.h` | 全局内存存储 |
| `__float2int_rn()` | `device_functions.h` | 浮点转整数 |
| `fabsf()` | `math_functions.h` | 绝对值 |
| `sinf()` | `math_functions.h` | 正弦函数 |
| `make_float2()` | `vector_functions.h` | 构造float2 |

**头文件位置**：
```
asc-devkit/include/simt_api/*.h
```

### 4. 查找API声明位置

**Cpp风格API声明文件**：
```
asc-devkit/include/simt_api/cpp/kernel_simt_*_intf.h
```

**C风格API声明文件**：
```
asc-devkit/include/simt_api/device_*.h
asc-devkit/include/simt_api/math_functions.h
asc-devkit/include/simt_api/vector_functions.h
```

**查找方法**：
1. 使用grep搜索API名称
2. 定位声明行号
3. 记录文件路径和行号

---

## 分析报告模板

### 报告文件命名

```
{kernel_name}_simt_api_analysis.md
```

例如：`max_pool3d_with_argmax_v2_simt_api_analysis.md`

### 报告结构模板

```markdown
# {Kernel名称} SIMT API 分析报告

**分析日期**：{YYYY-MM-DD}
**分析文件**：{文件路径}
**代码总行数**：{N}行

---

## 1. 文件概览

| 指标 | 值 |
|------|-----|
| 文件路径 | {path} |
| 代码行数 | {N} |
| C++ API调用次数 | {N} |
| C API调用次数 | {N} |
| API总调用次数 | {N} |

---

## 2. C++风格API使用详情

### 2.1 API列表

| API | 使用行号 | 次数 | 声明文件 | 声明行号 |
|-----|---------|------|---------|---------|
| `Simt::GetThreadNum()` | 91, 140 | 2 | kernel_simt_common_intf.h | 31 |
| ... | ... | ... | ... | ... |

### 2.2 按功能分类

**线程/块管理**：
- `GetThreadNum()` - {N}次
- `GetThreadIdx()` - {N}次
- `GetBlockIdx()` - {N}次
- `GetBlockNum()` - {N}次

**数学运算**：
- `UintDiv()` - {N}次
- ...

**核函数调用**：
- `VF_CALL()` - {N}次
- `Dim3` - {N}次

**比较函数**：
- `IsNan()` - {N}次
- ...

---

## 3. C风格API使用详情

### 3.1 API列表

| API | 使用行号 | 次数 | 声明文件 | 声明行号 |
|-----|---------|------|---------|---------|
| `asc_syncthreads()` | 45 | 1 | device_sync_functions.h | 20 |
| ... | ... | ... | ... | ... |

### 3.2 按功能分类

**同步函数**：
- `asc_syncthreads()` - {N}次
- ...

**原子操作**：
- `asc_atomic_add()` - {N}次
- ...

**内存操作**：
- `asc_ldcg()` - {N}次
- `asc_stcg()` - {N}次
- ...

---

## 4. API使用频率统计

### 4.1 Top 5 最常用API

| 排名 | API | 次数 | 类型 |
|------|-----|------|------|
| 1 | `Simt::UintDiv()` | 17 | C++ |
| 2 | `Simt::VF_CALL()` | 6 | C++ |
| 3 | ... | ... | ... |

### 4.2 按类型统计

| API类型 | 调用次数 | 占比 |
|---------|---------|------|
| C++风格API | {N} | {X%} |
| C风格API | {N} | {X%} |

---

## 5. 依赖的头文件

### 5.1 C++风格头文件

```
#include "simt_api/cpp/kernel_simt_common_intf.h"
#include "simt_api/cpp/kernel_simt_math_intf.h"
#include "simt_api/cpp/kernel_simt_utils.h"
#include "simt_api/cpp/kernel_simt_cmp_intf.h"
```

### 5.2 C风格头文件

```
#include "simt_api/asc_simt.h"
```

---

## 6. 备注

- 特殊API使用说明
- 性能相关注意事项
- 兼容性说明
```

---

## 执行步骤

### Step 1: 读取目标文件
```bash
# 使用read工具读取kernel文件
read {kernel_file_path}
```

### Step 2: 提取Cpp风格API
```bash
# 使用grep搜索Simt::前缀的API
grep "Simt::" {file}
# 搜索using namespace后的直接调用
grep "GetThreadNum\|GetThreadIdx\|GetBlockIdx\|GetBlockNum\|UintDiv" {file}
```

### Step 3: 提取C风格API
```bash
# 搜索asc_前缀的API
grep "asc_" {file}
# 搜索__前缀的类型转换函数
grep "__float\|__int\|__uint" {file}
# 搜索标准数学函数
grep "fabsf\|sinf\|cosf\|expf\|logf" {file}
```

### Step 4: 查找API声明
```bash
# 在include/simt_api目录中搜索API声明
grep -n "API_NAME" asc-devkit/include/simt_api/**/*.h
```

### Step 5: 生成报告
```bash
# 按照模板生成markdown报告
write {kernel_name}_simt_api_analysis.md
```

### Step 6: 落盘保存
- 报告文件保存在kernel文件同级目录
- 文件名格式：`{kernel_name}_simt_api_analysis.md`

---

## 注意事项

1. **API识别准确性**：需区分SIMT API和普通C++函数
2. **命名空间处理**：注意`using namespace`后的API调用
3. **模板函数**：`VF_CALL<Function>`需特殊处理
4. **条件编译**：`#ifdef`内的API需单独统计
5. **注释排除**：排除注释中的API调用

---

## 扩展能力

### 支持的文件类型
- `*_simt.h` - SIMT实现文件
- `*_simt.cuh` - CUDA风格SIMT文件
- `*simt*.cpp` - SIMT C++实现

### 输出格式
- Markdown报告（默认）
- JSON格式（可选）
- CSV表格（可选）

### 批量分析
```bash
# 分析目录下所有SIMT文件
for file in **/*simt*.h; do
    analyze_simt_api $file
done
```
