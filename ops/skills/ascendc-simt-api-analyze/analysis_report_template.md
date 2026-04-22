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
| `Simt::GetThreadIdx()` | 91, 140 | 2 | kernel_simt_common_intf.h | 34 |
| `Simt::GetBlockIdx()` | 52 | 1 | kernel_simt_common_intf.h | 36 |
| `Simt::GetBlockNum()` | 52 | 1 | kernel_simt_common_intf.h | 38 |
| `Simt::UintDiv()` | 93, 95, 97 | 3 | kernel_simt_math_intf.h | 19 |
| `Simt::VF_CALL<>()` | 221, 233 | 2 | kernel_simt_utils.h | 24 |
| `Simt::Dim3` | 221, 233 | 2 | kernel_simt_utils.h | 21 |
| `Simt::IsNan()` | 41 | 1 | kernel_simt_cmp_intf.h | 20 |

### 2.2 按功能分类

**线程/块管理**：
- `GetThreadNum()` - 2次
- `GetThreadIdx()` - 2次
- `GetBlockIdx()` - 1次
- `GetBlockNum()` - 1次

**数学运算**：
- `UintDiv()` - 3次

**核函数调用**：
- `VF_CALL()` - 2次
- `Dim3` - 2次

**比较函数**：
- `IsNan()` - 1次

---

## 3. C风格API使用详情

### 3.1 API列表

| API | 使用行号 | 次数 | 声明文件 | 声明行号 |
|-----|---------|------|---------|---------|
| `asc_syncthreads()` | - | 0 | device_sync_functions.h | 20 |
| `asc_ldcg()` | - | 0 | device_functions.h | 305 |
| `fabsf()` | - | 0 | math_functions.h | 52 |

### 3.2 按功能分类

**同步函数**：
- 暂无使用

**内存操作**：
- 暂无使用

**数学函数**：
- 暂无使用

---

## 4. API使用频率统计

### 4.1 Top 5 最常用API

| 排名 | API | 次数 | 类型 |
|------|-----|------|------|
| 1 | `Simt::UintDiv()` | 3 | C++ |
| 2 | `Simt::GetThreadNum()` | 2 | C++ |
| 3 | `Simt::GetThreadIdx()` | 2 | C++ |
| 4 | `Simt::VF_CALL()` | 2 | C++ |
| 5 | `Simt::Dim3` | 2 | C++ |

### 4.2 按类型统计

| API类型 | 调用次数 | 占比 |
|---------|---------|------|
| C++风格API | 13 | 100% |
| C风格API | 0 | 0% |

---

## 5. 依赖的头文件

### 5.1 C++风格头文件

```cpp
#include "simt_api/cpp/kernel_simt_common_intf.h"
#include "simt_api/cpp/kernel_simt_math_intf.h"
#include "simt_api/cpp/kernel_simt_utils.h"
#include "simt_api/cpp/kernel_simt_cmp_intf.h"
```

### 5.2 C风格头文件

```cpp
// 当前未使用C风格API
// #include "simt_api/asc_simt.h"
```

---

## 6. 备注

### API使用特点
1. **SIMT并行模式**：使用`GetBlockIdx()`、`GetThreadIdx()`进行任务分配
2. **快速除法**：大量使用`UintDiv()`进行整数除法优化
3. **核函数调用**：通过`VF_CALL`启动SIMT核函数
4. **数值检查**：使用`IsNan()`进行有效性验证

### 性能注意事项
- `UintDiv()`使用魔数优化，避免昂贵的除法操作
- `VF_CALL`在arch35上支持SIMT并行
- 线程块大小固定为256或1024

### 兼容性说明
- 仅支持arch35（3510/5102）
- 需要SIMT编译器支持