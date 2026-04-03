# sample_permute 算子设计

## 概述

新增 Ascend C 自定义算子 `sample_permute`，实现 2D 矩阵转置 + 量化映射，将 fp32/bf16 输入映射为 uint8 输出。

## 接口

| 方向 | 名称 | dtype | shape | 说明 |
|------|------|-------|-------|------|
| Input | x | bf16 / fp32 | [m, n] | 输入矩阵，kernel 合轴为 2 维 |
| Output | y | uint8 | [n, m] | 转置 + 量化后输出 |

## 计算公式

```python
x_t = x.transpose(1, 0)        # [m,n] → [n,m]
x_t = clamp(x_t, -1, 1)        # max(-1), min(1)
x_t = x_t * 0.5 + 0.5          # 映射到 [0, 1]
x_t = x_t * 255                 # 映射到 [0, 255]
x_t = round(x_t)                # 四舍五入
y = x_t.to(uint8)               # 类型转换
```

等价变换：elementwise 操作与 transpose 可交换顺序，kernel 实现中先做 elementwise 再通过写入模式实现转置。

## 实现方案

### 核心思路：按输出行处理

每个 core 处理若干输出行（对应输入的列）：

1. **Stride 读取**：从 GM 按 stride=n 读取输入列 j 的 m 个元素到 UB
2. **Cast**（bf16 时）：bf16 → fp32
3. **Clamp**：`Maxs(x, -1.0f)` → `Mins(x, 1.0f)`
4. **Scale**：`Muls(x, 0.5f)` → `Adds(x, 0.5f)` → `Muls(x, 255.0f)`
5. **Round + Cast**：fp32 → uint8（RoundMode::ROUND）
6. **连续写出**：写到输出行 j 的连续 m 个 uint8 元素

选择此方案的原因：stride 读 fp32/bf16 比 stride 写 uint8 更可控，输出连续写对 uint8 对齐更友好。

### 多核分配

- 按输出行数 n 均分到各 core
- `rowsPerCore = n / blockDim`，尾核处理余量
- 每个 core 独立处理，无 core 间依赖

### UB 分块

当 m（每行元素数）超出 UB 容量时，按 chunkSize 分块：

- UB 需容纳：fp32 buffer（计算用）+ uint8 buffer（输出用）
- fp32: `chunkSize * 4` bytes，uint8: `chunkSize * 1` bytes
- 可用 UB ≈ 192KB，单行最大约 `192KB / 5 ≈ 38K` 元素（保守估计）
- 超出时启用 NEED_CHUNK=1 模式

### Tiling 数据结构

```cpp
struct SamplePermuteTilingData {
    int64_t m;              // 输入行数 = 输出列数
    int64_t n;              // 输入列数 = 输出行数
    int64_t rowsPerCore;    // 每个 core 处理的输出行数
    int64_t tailRows;       // 尾核行数
    int64_t chunkSize;      // 每次处理的 m 方向元素数
    int64_t chunkNum;       // 分块数
    int64_t tailChunkSize;  // 尾块大小
};
```

### TilingKey

- `D_T_X`：数据类型（fp32 / bf16）
- `NEED_CHUNK`：是否分块（0 = 全量加载，1 = 分块）

## 目录结构

```
ops/sample_permute/
├── CMakeLists.txt
├── docs/
│   ├── LOG.md
│   ├── REQUIREMENTS.md
│   ├── DESIGN.md
│   ├── TEST.md
│   └── PLAN.md
├── op_host/
│   ├── sample_permute_def.cpp
│   ├── sample_permute_infershape.cpp
│   └── arch32/
│       ├── sample_permute_tiling.cpp
│       └── sample_permute_tiling.h
├── op_kernel/
│   ├── sample_permute_arch32.cpp
│   └── arch32/
│       ├── sample_permute.h
│       ├── sample_permute_tiling_data.h
│       └── sample_permute_tiling_key.h
├── op_api/
│   ├── sample_permute.h
│   ├── sample_permute.cpp
│   ├── aclnn_sample_permute.h
│   └── aclnn_sample_permute.cpp
└── tests/
    ├── ut/
    ├── st/
    │   └── testcases/
    │       ├── L0_test_cases.csv
    │       └── L1_test_cases.csv
    └── reports/
```

## 迭代计划

| 迭代 | TilingKey | 测试 Shape | 目标 |
|------|-----------|-----------|------|
| Iter1 | fp32, NEED_CHUNK=0 | [64, 32] | 骨架实现，单 TilingKey |
| Iter1-Probe | fp32, NEED_CHUNK=1 | [1, 16384] | 大 m 分块验证 |
| Iter2-Probe1 | bf16, NEED_CHUNK=0 | [64, 32] | bf16 数据类型支持 |
| Iter2-Probe2 | bf16, NEED_CHUNK=1 | [1, 16384] | bf16 + 分块 |
| Iter3 | 全 dtype × chunk | 多 shape 覆盖 | 完整功能验证 |

## 精度标准

| 输入 dtype | 计算 dtype | 输出 dtype | 验证方式 |
|-----------|-----------|-----------|---------|
| fp32 | fp32 | uint8 | numpy 逐元素比对，误差 ≤ 1 |
| bf16 | fp32 | uint8 | numpy 逐元素比对，误差 ≤ 1 |

uint8 输出允许 ±1 的舍入差异（round-to-nearest 实现差异）。

## numpy 参考实现

```python
import numpy as np

def sample_permute_ref(x):
    """x: np.ndarray, shape [m, n], dtype float32 or bfloat16"""
    x_t = x.astype(np.float32).transpose(1, 0)  # [n, m]
    x_t = np.clip(x_t, -1.0, 1.0)
    x_t = x_t * 0.5 + 0.5
    x_t = x_t * 255.0
    x_t = np.round(x_t)
    return x_t.astype(np.uint8)
```
