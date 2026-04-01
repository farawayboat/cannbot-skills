# AddRmsNorm 测试设计文档

## 1. 测试范围

### 1.1 算子概述

AddRmsNorm 是一个融合算子，将残差连接（Add）和 RMS Normalization 合并为单个算子。

**数学公式**：
- Step 1: x = x1 + x2
- Step 2: rms = sqrt(sum(x^2) / H + epsilon)
- Step 3: y = (x / rms) * gamma

**输出**: y（归一化结果）和 x（残差和）

### 1.2 ACLNN 接口

```cpp
aclnnStatus aclnnAddRmsNormGetWorkspaceSize(
    const aclTensor *x1, const aclTensor *x2, const aclTensor *gamma,
    float epsilon, aclTensor *y, aclTensor *x,
    uint64_t *workspaceSize, aclOpExecutor **executor);

aclnnStatus aclnnAddRmsNorm(
    void *workspace, uint64_t workspaceSize,
    aclOpExecutor *executor, aclrtStream stream);
```

### 1.3 测试目标

| 目标 | 说明 |
|------|------|
| 功能正确性 | Add + RmsNorm 融合计算结果正确 |
| 双输出验证 | y（归一化结果）和 x（残差和）均正确 |
| 数据类型覆盖 | float16、bfloat16、float32 三种 dtype |
| 形状覆盖 | 2D/3D 输入，多种 hidden_size（含全载/分载阈值） |
| 边界场景 | hidden_size=1、大 hidden_size（>8192）、极端 epsilon 值 |

---

## 2. 参数规格

### 2.1 输入参数

| 参数 | 类型 | Shape | 约束 | dtype |
|------|------|-------|------|-------|
| x1 | aclTensor | [N, H] 或 [B, S, H] | 2D 或 3D | float16, bfloat16, float32 |
| x2 | aclTensor | 与 x1 相同 | shape/dtype 必须与 x1 一致 | 与 x1 一致 |
| gamma | aclTensor | [H] | 1D, shape=[x1.shape[-1]] | 与 x1 一致 |
| epsilon | float | 标量 | > 0, 典型值 1e-5 ~ 1e-6 | float32 |

### 2.2 输出参数

| 参数 | 类型 | Shape | dtype |
|------|------|-------|-------|
| y | aclTensor | 与 x1 相同 | 与 x1 一致 |
| x | aclTensor | 与 x1 相同 | 与 x1 一致 |

### 2.3 参数约束总结

| 约束编号 | 约束内容 | 类型 |
|----------|---------|------|
| C-TYPE-001 | x2.dtype = x1.dtype | 等值 |
| C-TYPE-002 | gamma.dtype = x1.dtype | 等值 |
| C-TYPE-003 | y.dtype = x1.dtype | 等值 |
| C-TYPE-004 | x.dtype = x1.dtype | 等值 |
| C-SHAPE-001 | x2.shape = x1.shape | 等值 |
| C-SHAPE-002 | y.shape = x1.shape | 等值 |
| C-SHAPE-003 | x.shape = x1.shape | 等值 |
| C-SHAPE-004 | gamma.shape = [x1.shape[-1]] | 计算 |
| C-DIM-001 | x2.dimensions = x1.dimensions | 等值 |
| C-DIM-002 | y.dimensions = x1.dimensions | 等值 |
| C-DIM-003 | x.dimensions = x1.dimensions | 等值 |

---

## 3. 测试因子分析

### 3.1 关键测试因子

| 因子 | 取值 | 说明 |
|------|------|------|
| x1.dtype | float16, bfloat16, float32 | 3 种数据类型 |
| x1.dimensions | 2, 3 | 2D 和 3D 输入 |
| x1.value_range | 25 个范围段（含特殊值） | 正常值 + inf/nan/零 |
| x2.value_range | 25 个范围段 | 与 x1 独立采样 |
| gamma.value_range | 25 个范围段 | 缩放权重取值 |
| epsilon.value_range | 6 个范围段 | 1e-8 ~ 1e-3 |

### 3.2 测试因子依赖图

```
Level 0 (锚点):
  x1.dtype, x1.dimensions, epsilon.dtype

Level 1 (一级推导):
  x2.dtype = x1.dtype
  gamma.dtype = x1.dtype
  y.dtype = x1.dtype
  x.dtype = x1.dtype
  x1.shape <- x1.dimensions
  x1.value_range <- x1.dtype

Level 2 (二级推导):
  x2.shape = x1.shape
  y.shape = x1.shape
  x.shape = x1.shape
  gamma.shape = [x1.shape[-1]]
  x2.value_range <- x2.dtype
  gamma.value_range <- gamma.dtype
```

---

## 4. 精度验收标准

### 4.1 精度比对方法

以 PyTorch CPU float32 计算结果作为 Golden 参考，对两个输出分别进行精度验证。

**CPU Golden 计算逻辑**：
```python
# Step 1: 残差连接
x = x1 + x2

# Step 2: RMS 归一化
rms = sqrt(mean(x^2, dim=-1, keepdim=True) + epsilon)
y = x / rms * gamma
```

### 4.2 精度标准

| 输出 dtype | atol | rtol | 说明 |
|-----------|------|------|------|
| float16 | 0.001 | 0.001 | 中间计算提升到 fp32 |
| bfloat16 | 0.001 | 0.001 | 中间计算提升到 fp32 |
| float32 | 0.0001 | 0.0001 | 全精度计算 |

### 4.3 双输出验证

每个测试用例需验证两个输出：
1. **y（归一化结果）**：使用上述精度标准
2. **x（残差和）**：x = x1 + x2 为简单加法，精度要求更严格
   - float16: atol=0.001, rtol=0.001
   - bfloat16: atol=0.001, rtol=0.001
   - float32: atol=0.0001, rtol=0.0001

---

## 5. 测试场景设计

### 5.1 L0 门槛用例（18 条）

**覆盖策略**: 单因子覆盖（每个因子值至少出现一次）

**覆盖目标**：
- 3 种 dtype 全覆盖
- 2D/3D shape 覆盖
- 全部 value_range 段覆盖
- 全部 epsilon 取值覆盖
- 覆盖率: 100%（83/83 因子值）

**典型场景**：

| 场景 | dtype | shape | 说明 |
|------|-------|-------|------|
| 基础 fp16 2D | float16 | [N, H] | 最常用场景 |
| 基础 fp16 3D | float16 | [B, S, H] | Transformer 典型 shape |
| 基础 bf16 | bfloat16 | [N, H] / [B, S, H] | 大模型常用 |
| 基础 fp32 | float32 | [N, H] / [B, S, H] | 全精度场景 |
| 小 hidden_size | any | [N, 4] | 全载模式 |
| 大 hidden_size | any | [N, 40874] | 分载模式 |
| 特殊 epsilon | any | any | 1e-8, 1e-3 等极端值 |

### 5.2 L1 功能用例（500 条）

**覆盖策略**: 两两组合覆盖

**覆盖目标**：
- dtype x dimensions 的所有组合
- dtype x value_range 的两两组合
- dtype x epsilon 的两两组合
- 多样化 shape（覆盖各种 hidden_size）

---

## 6. 边界场景

| 编号 | 场景 | 输入 | 预期行为 |
|------|------|------|---------|
| B-001 | hidden_size = 1 | shape=[N, 1] | 正常计算, rms=sqrt(x^2+eps) |
| B-002 | 大 hidden_size | shape=[N, 10000+] | 分载模式（分 chunk 处理） |
| B-003 | 单行输入 | shape=[1, H] | 单核处理 |
| B-004 | 全零输入 | x1=x2=0 | x=0, rms=sqrt(eps), y=0 |
| B-005 | epsilon 极小 | epsilon=1e-8 | 数值稳定性验证 |
| B-006 | epsilon 较大 | epsilon=1e-3 | 归一化效果减弱 |

---

## 7. 测试用例文件

### 7.1 文件位置

| 文件 | 路径 | 用例数 |
|------|------|--------|
| L0 门槛用例 | `tests/st/testcases/L0_test_cases.csv` | 18 条 |
| L1 功能用例 | `tests/st/testcases/L1_test_cases.csv` | 500 条 |
| L0 覆盖度报告 | `result/add_rms_norm/l0_coverage_report.yaml` | - |

### 7.2 中间产物

| 文件 | 路径 | 说明 |
|------|------|------|
| 参数定义 | `result/add_rms_norm/03_参数定义.yaml` | 算子参数规格 |
| 测试因子 | `result/add_rms_norm/04_测试因子.yaml` | 提取的测试因子及取值 |
| 约束定义 | `result/add_rms_norm/05_约束定义.yaml` | 参数间依赖关系（含隐式约束） |
| 求解配置 | `result/add_rms_norm/06_求解配置.yaml` | 拓扑排序求解层级 |
| 因子值 | `result/add_rms_norm/07_因子值.csv` | 10000 条满足约束的因子值组合 |

---

## 8. 迭代用例分配

根据设计文档的迭代规划，测试用例按迭代分配：

| 迭代 | 用例范围 | 筛选条件 |
|------|---------|---------|
| 迭代一（骨架） | L0 基础用例 | dtype=float16 的 L0 子集 |
| 迭代二（整合） | L0 + L1 多 shape | 全 L0 + L1 中不同 hidden_size 的用例 |
| 迭代三（全量） | L0 + L1 全量 | 全部 L0 + L1 用例（含全 dtype + 边界） |

---

## 9. 需求追溯

| 需求编号 | 需求描述 | 测试覆盖 |
|---------|---------|---------|
| REQ-01 | Add + RmsNorm 融合计算 | L0/L1 全部用例验证 y 和 x 输出 |
| REQ-02 | float16 支持 | L0 含 float16 用例, L1 约 1/3 为 float16 |
| REQ-03 | bfloat16 支持 | L0 含 bfloat16 用例, L1 约 1/3 为 bfloat16 |
| REQ-04 | float32 支持 | L0 含 float32 用例, L1 约 1/3 为 float32 |
| REQ-05 | 双输出 | 每条用例均验证 y 和 x 两个输出 |
| REQ-06 | ACLNN 接口 | ST 测试通过 aclnnAddRmsNorm 接口调用 |
| REQ-07 | 确定性计算 | 可通过重复执行同一用例验证 |
| REQ-08 | Ascend910B 运行 | ST 在 NPU 上执行 |
