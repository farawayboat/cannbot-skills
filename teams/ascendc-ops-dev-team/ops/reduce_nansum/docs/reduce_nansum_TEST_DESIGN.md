# ReduceNansum 测试设计文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本 | 2026-03-18 | CANNBot |

---

## 目录

- [1. 测试概述](#1-测试概述)
- [2. 测试范围](#2-测试范围)
- [3. 测试策略](#3-测试策略)
- [4. 精度标准](#4-精度标准)
- [5. 测试场景设计](#5-测试场景设计)
- [6. 用例分级说明](#6-用例分级说明)
- [7. 迭代分配](#7-迭代分配)
- [8. 需求追溯矩阵](#8-需求追溯矩阵)

---

## 1. 测试概述

### 1.1 测试目标

验证 ReduceNansum 算子在 Ascend910B (910B3) 平台上的功能正确性和精度达标性，覆盖以下维度：

1. **功能正确性**：NaN 替换为 0 后求和语义正确，与 `numpy.nansum` 对齐
2. **精度达标**：各 dtype 下 NPU 计算结果与 CPU fp32 参考值的误差在容忍度范围内
3. **分支覆盖**：4 个 TilingKey 分支（AR-Fullload, AR-ColSplit, ARA-Fullload, ARA-RowSplit）均被覆盖
4. **边界正确性**：特殊输入（全 NaN、无 NaN、空 tensor、单元素）行为符合预期
5. **参数组合覆盖**：dtype x dim x keepdim x shape 的关键组合均被测试

### 1.2 测试对象

| 项目 | 说明 |
|------|------|
| 算子名称 | ReduceNansum |
| ACLNN 接口 | `aclnnReduceNansum(self, dim, keepdim, dtype, out)` |
| 目标平台 | Ascend910B (910B3), NPU 编号 4 |
| CANN 版本 | 9.0.0 |

### 1.3 参考基线

- **Golden 实现**：`numpy.nansum(x, axis=dim, keepdims=keepdim)`
- **等价语义**：`np.where(np.isnan(x), 0.0, x).sum(axis=dim, keepdims=keepdim)`

---

## 2. 测试范围

### 2.1 支持的数据类型

| 输入 dtype | 计算精度 | 输出 dtype | 测试优先级 |
|-----------|---------|-----------|-----------|
| float32 | float32 | float32 | P0 |
| float16 | float32 (提升) | float16 | P0 |
| bfloat16 | float32 (提升) | bfloat16 | P1 |

### 2.2 参数空间

| 参数 | 取值范围 | 关键值 |
|------|---------|--------|
| dim | None, 单轴 [0..n-1], 多轴 [0,2], 负索引 [-1] | None, [0], [-1], [0,2] |
| keepdim | true, false | 两者均测试 |
| dtype | ACL_NONE (与输入相同) | ACL_NONE |
| 输入维度 | 1D ~ 4D (主要), 5D ~ 8D (补充) | 1D, 2D, 3D, 4D |

### 2.3 TilingKey 分支

| TilingKey | ID | 触发条件 | 测试方法 |
|-----------|-----|---------|---------|
| AR-Fullload | 0 | A0=1, R <= ~12000 (fp32) | 小规格 shape + axis=-1 或 dim=None |
| AR-ColSplit | 1 | A0=1, R > ~12000 (fp32) | 大 R 值 + axis=-1 或 dim=None |
| ARA-Fullload | 2 | A0>1, R <= ~74 (fp32) | 小 R + axis!=最后一维 |
| ARA-RowSplit | 3 | A0>1, R > ~74 (fp32) | 大 R + axis!=最后一维 |

### 2.4 不在范围内

- 图模式调用（本版本不支持）
- torch_npu 单算子调用
- 整型输入（不支持）
- 性能测试（本版本无性能指标，不在 ST 范围）

---

## 3. 测试策略

### 3.1 测试类型

| 测试类型 | 级别 | 说明 |
|---------|------|------|
| 功能测试 | L0/L1 | 验证基本功能和参数组合 |
| 边界测试 | L0/L1 | 特殊输入和边界条件 |
| NaN 分布测试 | L0/L1 | 不同 NaN 分布模式 |
| TilingKey 分支覆盖 | L0/L1 | 触发 4 个分支的用例 |
| 多轴归约测试 | L1 | dim 含多个轴 |
| 大规格测试 | L1 | 验证分载路径和多核场景 |

### 3.2 用例生成方法

1. **Golden 数据生成**：使用 Python `numpy.nansum` 生成参考结果
2. **NaN 注入方式**：
   - `nan_mode=none`：不注入 NaN
   - `nan_mode=all`：所有元素设为 NaN
   - `nan_mode=first`：第一个元素设为 NaN
   - `nan_mode=last`：最后一个元素设为 NaN
   - `nan_mode=random_50pct`：随机 50% 元素设为 NaN
   - `nan_mode=random_10pct`：随机 10% 元素设为 NaN
   - `nan_mode=scattered`：间隔均匀分布 NaN

### 3.3 验证方法

对于每个测试用例：
1. 在 CPU 上使用 numpy 计算 Golden 结果
2. 在 NPU 上执行 `aclnnReduceNansum`
3. 比较 NPU 结果与 Golden：
   - 使用 `np.allclose(npu_result, golden, atol=atol, rtol=rtol)`
   - 输出不应包含 NaN（即使输入全为 NaN，输出应为 0）

---

## 4. 精度标准

### 4.1 精度容忍度

| 输入 dtype | atol | rtol | 说明 |
|-----------|------|------|------|
| float32 | 1e-4 | 1e-4 | 双万分之一 |
| float16 | 1e-3 | 1e-3 | 双千分之一 |
| bfloat16 | 1e-2 | 1e-2 | bf16 精度较低，放宽容忍度 |

### 4.2 特殊结果验证

| 场景 | 预期输出 | 验证方法 |
|------|---------|---------|
| 全 NaN 输入 | 0.0 | 直接比对值为 0 |
| 无 NaN 输入 | 等价于 ReduceSum 结果 | 与 np.sum 结果比对 |
| 空 tensor (某维度为0) | 0.0 | 直接比对值为 0 |
| 输出中不应有 NaN | 所有输出元素均为有限值 | `np.all(np.isfinite(output))` |

---

## 5. 测试场景设计

### 5.1 场景一：基础功能测试

**目标**：验证核心功能正确性——各 dtype、各 dim 配置、keepdim 参数

| 子场景 | shape | dim | keepdim | dtype | nan_mode | 目标 TilingKey |
|--------|-------|-----|---------|-------|----------|---------------|
| S1.1 全量归约 1D | (128,) | None | false | fp32 | random_50pct | AR-Fullload(0) |
| S1.2 全量归约 2D | (4, 32) | None | false | fp32 | random_50pct | AR-Fullload(0) |
| S1.3 全量归约 keepdim | (4, 32) | None | true | fp32 | random_50pct | AR-Fullload(0) |
| S1.4 最后轴归约 | (8, 64) | [-1] | false | fp32 | random_50pct | AR-Fullload(0) |
| S1.5 最后轴归约 keepdim | (8, 64) | [-1] | true | fp32 | random_50pct | AR-Fullload(0) |
| S1.6 第 0 轴归约 | (16, 32) | [0] | false | fp32 | random_50pct | ARA-Fullload(2) |
| S1.7 中间轴归约 | (4, 8, 16) | [1] | false | fp32 | random_50pct | ARA-Fullload(2) |
| S1.8 fp16 基础 | (8, 64) | [-1] | false | fp16 | random_50pct | AR-Fullload(0) |
| S1.9 bf16 基础 | (8, 64) | [-1] | false | bf16 | random_50pct | AR-Fullload(0) |

### 5.2 场景二：NaN 分布测试

**目标**：验证各种 NaN 分布模式下的正确性

| 子场景 | shape | dim | nan_mode | 预期行为 |
|--------|-------|-----|----------|---------|
| S2.1 无 NaN | (8, 64) | [-1] | none | 等价于 ReduceSum |
| S2.2 全 NaN | (8, 64) | [-1] | all | 输出全为 0 |
| S2.3 首元素 NaN | (8, 64) | [-1] | first | 仅第一个元素被忽略 |
| S2.4 末元素 NaN | (8, 64) | [-1] | last | 仅最后一个元素被忽略 |
| S2.5 随机 50% NaN | (8, 64) | [-1] | random_50pct | 约一半元素参与求和 |
| S2.6 随机 10% NaN | (8, 64) | [-1] | random_10pct | 大部分元素参与求和 |
| S2.7 单元素 NaN | (1,) | None | all | 输出 0 |
| S2.8 单元素非 NaN | (1,) | None | none | 输出等于输入 |

### 5.3 场景三：TilingKey 分支覆盖

**目标**：确保 4 个 TilingKey 分支均被充分测试

#### TilingKey 0：AR-Fullload

| 子场景 | shape | dim | 说明 |
|--------|-------|-----|------|
| S3.1 | (128,) | None | 1D 全量归约，小 R |
| S3.2 | (4, 256) | [-1] | 2D 最后轴，R=256 |
| S3.3 | (2, 3, 128) | None | 3D 全量，R=768 |
| S3.4 | (16, 1024) | [-1] | R=1024，仍在全载范围 |

#### TilingKey 1：AR-ColSplit

| 子场景 | shape | dim | 说明 |
|--------|-------|-----|------|
| S3.5 | (2, 20000) | [-1] | R=20000，超过全载阈值 |
| S3.6 | (1, 50000) | [-1] | 大 R 单行 |
| S3.7 | (100000,) | None | 1D 全量归约大规格 |
| S3.8 | (4, 15000) | [-1] | R=15000，临界区域 |

#### TilingKey 2：ARA-Fullload

| 子场景 | shape | dim | 说明 |
|--------|-------|-----|------|
| S3.9 | (8, 32) | [0] | 第 0 轴，R=8, A0=32 |
| S3.10 | (4, 16, 64) | [1] | 中间轴，R=16, A0=64 |
| S3.11 | (32, 64) | [0] | R=32, A0=64 |
| S3.12 | (3, 64, 128) | [1] | R=64, A0=128 |

#### TilingKey 3：ARA-RowSplit

| 子场景 | shape | dim | 说明 |
|--------|-------|-----|------|
| S3.13 | (256, 64) | [0] | R=256 > R_max(~74), A0=64 |
| S3.14 | (512, 128) | [0] | 大 R，大 A0 |
| S3.15 | (4, 200, 64) | [1] | 中间轴，R=200 |
| S3.16 | (1000, 32) | [0] | R=1000，分块较多 |

### 5.4 场景四：边界条件测试

**目标**：覆盖各类边界场景

| 子场景 | shape | dim | keepdim | nan_mode | 说明 |
|--------|-------|-----|---------|----------|------|
| S4.1 单元素 | (1,) | None | false | none | 最小输入 |
| S4.2 单元素全 NaN | (1,) | None | false | all | 输出应为 0 |
| S4.3 空 tensor | (0,) | None | false | none | 输出应为 0 |
| S4.4 含零维度 | (3, 0, 4) | [1] | false | none | 归约空维度 |
| S4.5 非对齐 R (AR) | (8, 33) | [-1] | false | random_50pct | R=33，非 8 对齐 |
| S4.6 非对齐 A0 (ARA) | (16, 33) | [0] | false | random_50pct | A0=33，非 8 对齐 |
| S4.7 维度为 1 的归约 | (8, 1, 16) | [1] | false | none | R=1，退化为拷贝 |
| S4.8 极大值 | (4, 64) | [-1] | false | none | 输入含 float32 极大值 |
| S4.9 极小值 | (4, 64) | [-1] | false | none | 输入含 float32 极小值 (接近0) |
| S4.10 正负无穷 | (4, 64) | [-1] | false | none | 输入含 +inf/-inf |
| S4.11 8D 输入 | (2,2,2,2,2,2,2,2) | [-1] | false | random_50pct | 最高支持维度 |
| S4.12 dim=None keepdim=true 8D | (2,2,2,2,2,2,2,2) | None | true | none | 输出为全 1 shape |

### 5.5 场景五：多轴归约测试

**目标**：验证多轴同时归约的正确性

| 子场景 | shape | dim | keepdim | 说明 |
|--------|-------|-----|---------|------|
| S5.1 | (3, 4, 5) | [0, 2] | false | 非连续多轴 |
| S5.2 | (3, 4, 5) | [0, 2] | true | 非连续多轴 + keepdim |
| S5.3 | (3, 4, 5) | [0, 1] | false | 连续多轴 |
| S5.4 | (2, 3, 4, 5) | [1, 3] | false | 4D 非连续多轴 |
| S5.5 | (2, 3, 4, 5) | [0, 1, 2, 3] | false | 全轴归约（等价 dim=None） |
| S5.6 | (3, 4, 5) | [-1, -3] | false | 负索引多轴 |

### 5.6 场景六：dtype x TilingKey 交叉测试

**目标**：确保每个 dtype 在每个 TilingKey 分支下均正确

| 子场景 | dtype | TilingKey | shape | dim |
|--------|-------|-----------|-------|-----|
| S6.1 | fp16 | AR-Fullload(0) | (8, 64) | [-1] |
| S6.2 | fp16 | AR-ColSplit(1) | (2, 20000) | [-1] |
| S6.3 | fp16 | ARA-Fullload(2) | (16, 32) | [0] |
| S6.4 | fp16 | ARA-RowSplit(3) | (256, 64) | [0] |
| S6.5 | bf16 | AR-Fullload(0) | (8, 64) | [-1] |
| S6.6 | bf16 | AR-ColSplit(1) | (2, 20000) | [-1] |
| S6.7 | bf16 | ARA-Fullload(2) | (16, 32) | [0] |
| S6.8 | bf16 | ARA-RowSplit(3) | (256, 64) | [0] |

---

## 6. 用例分级说明

### 6.1 L0 级别：门槛用例

**定位**：基础功能验证，确保算子核心路径可用。

**覆盖原则**：
- 每个 TilingKey 分支至少 1 个用例
- 每个 dtype 至少 1 个用例
- dim=None 和指定 dim 各至少 1 个用例
- keepdim=true 和 false 各至少 1 个用例
- 至少包含无 NaN、全 NaN、随机 NaN 三种模式

**用例数量**：约 30~40 个

**迭代分配**：
- 迭代一：fp32 + AR-Fullload + dim=None/[-1] 子集
- 迭代二：fp32 + 全部 TilingKey + 多 shape
- 迭代三：全 dtype + 边界

### 6.2 L1 级别：全面功能用例

**定位**：全面覆盖功能、边界、精度。

**覆盖原则**：
- dtype x TilingKey 全交叉
- 多轴归约全覆盖
- 边界条件全覆盖
- NaN 分布模式全覆盖
- 非对齐 shape 覆盖
- 大规格用例
- 高维输入 (5D~8D)

**用例数量**：约 100~150 个

**详细用例见**：`tests/st/testcases/L0_test_cases.csv` 和 `L1_test_cases.csv`

---

## 7. 迭代分配

### 7.1 迭代一：骨架搭建

**使用 L0 用例子集**：

| 范围 | 说明 |
|------|------|
| dtype | 仅 fp32 |
| TilingKey | 仅 AR-Fullload (0) |
| dim | None（全量归约） |
| shape | (128,), (4, 32), (2, 3, 4) |
| keepdim | false 和 true |
| nan_mode | none, all, random_50pct |

**预计用例数**：~10 个

### 7.2 迭代二：策略完善

**使用 L0 完整用例集**：

| 范围 | 说明 |
|------|------|
| dtype | 仅 fp32 |
| TilingKey | 全部 4 个 |
| dim | None, [0], [-1], [1], [0,2] |
| shape | 覆盖各 TilingKey 触发条件 |
| keepdim | false 和 true |
| nan_mode | none, all, random_50pct, first, last |

**预计用例数**：~30 个

### 7.3 迭代三：规格完整

**使用 L0 + L1 全量用例**：

| 范围 | 说明 |
|------|------|
| dtype | fp32, fp16, bf16 |
| TilingKey | 全部 4 个 |
| dim | 全覆盖（含多轴、负索引） |
| shape | 含边界、非对齐、大规格、高维 |
| keepdim | false 和 true |
| nan_mode | 全覆盖 |

**预计用例数**：L0(~40) + L1(~130)

---

## 8. 需求追溯矩阵

| 需求编号 | 需求描述 | 测试场景 | L0 用例 | L1 用例 |
|---------|---------|---------|---------|---------|
| REQ-01 | NaN 替换为 0 后求和 | S1, S2 | 有 | 有 |
| REQ-02 | dim=None 全量归约 | S1.1~S1.3, S3.1~S3.3 | 有 | 有 |
| REQ-03 | 指定轴归约 (axis=-1) | S1.4~S1.5, S3.4 | 有 | 有 |
| REQ-04 | 非最后轴归约 | S1.6~S1.7, S3.9~S3.12 | 有 | 有 |
| REQ-05 | keepdim 参数 | S1.3, S1.5, S4.12 | 有 | 有 |
| REQ-06 | float32 支持 | S1.1~S1.7, S3 | 有 | 有 |
| REQ-07 | float16 支持 | S1.8, S6.1~S6.4 | 有 | 有 |
| REQ-08 | bfloat16 支持 | S1.9, S6.5~S6.8 | 有 | 有 |
| REQ-09 | 全 NaN 输出为 0 | S2.2, S2.7 | 有 | 有 |
| REQ-10 | 无 NaN 等价 ReduceSum | S2.1, S2.8 | 有 | 有 |
| REQ-11 | 空 tensor 输出为 0 | S4.3, S4.4 | - | 有 |
| REQ-12 | 多轴归约 | S5.1~S5.6 | 有(部分) | 有 |
| REQ-13 | 负索引 dim 支持 | S5.6, 各场景 [-1] | 有 | 有 |
| REQ-14 | 1~8 维输入 | S4.11, S4.12 | - | 有 |
| REQ-15 | 精度达标 (fp32: 1e-4) | 所有 fp32 用例 | 有 | 有 |
| REQ-16 | 精度达标 (fp16: 1e-3) | 所有 fp16 用例 | 有 | 有 |
| REQ-17 | 精度达标 (bf16: 1e-2) | 所有 bf16 用例 | 有 | 有 |
| DES-01 | AR-Fullload 分支 | S3.1~S3.4 | 有 | 有 |
| DES-02 | AR-ColSplit 分支 | S3.5~S3.8 | 有 | 有 |
| DES-03 | ARA-Fullload 分支 | S3.9~S3.12 | 有 | 有 |
| DES-04 | ARA-RowSplit 分支 | S3.13~S3.16 | 有 | 有 |

---

## 附录 A：CSV 用例格式说明

测试用例 CSV 文件格式：

```
case_id,shape,dim,keepdim,dtype,nan_mode,expected_tiling_key,atol,rtol,description
```

| 字段 | 类型 | 说明 |
|------|------|------|
| case_id | string | 用例编号，格式 L{level}_{场景}_{序号} |
| shape | string | 输入 shape，如 "(8, 64)" |
| dim | string | 归约轴，如 "None", "[-1]", "[0, 2]" |
| keepdim | string | "true" 或 "false" |
| dtype | string | "float32", "float16", "bfloat16" |
| nan_mode | string | NaN 注入模式 |
| expected_tiling_key | int | 预期 TilingKey ID (0/1/2/3) |
| atol | float | 绝对误差容忍度 |
| rtol | float | 相对误差容忍度 |
| description | string | 用例描述 |

## 附录 B：NaN 模式定义

| nan_mode | 说明 | 实现方式 |
|----------|------|---------|
| none | 不注入 NaN | 正常随机数据 |
| all | 全部为 NaN | 所有元素设为 float('nan') |
| first | 首元素 NaN | 仅 index 0 设为 NaN |
| last | 末元素 NaN | 仅最后一个元素设为 NaN |
| random_50pct | 随机 50% NaN | 随机选 50% 元素设为 NaN |
| random_10pct | 随机 10% NaN | 随机选 10% 元素设为 NaN |
| scattered | 均匀分散 NaN | 每隔固定间隔设一个 NaN |
