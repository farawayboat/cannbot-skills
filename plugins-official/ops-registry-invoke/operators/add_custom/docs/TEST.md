# AddCustom 算子测试设计文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人 |
|------|---------|---------|--------|
| v1.0 | 初始测试设计 | 2026-05-28 | tester |

---

## 1. 测试概述

### 1.1 测试范围

本测试设计覆盖 add_custom 算子的功能正确性、精度验证、边界场景和异常场景。算子功能：`output = input1 + input2`（逐元素加法，支持 NumPy 广播）。

### 1.2 测试策略

| 测试级别 | 覆盖目标 | 用例规模 | 执行频率 |
|---------|---------|---------|---------|
| L0（门槛用例） | 核心功能直通：各 dtype 基础 shape + 无广播 | ≤ 30 | 每次提交 |
| L1（功能用例） | 广播场景、边界 shape、特殊值、精度验证 | ≤ 100 | 每日构建 |
| L2（异常/鲁棒性） | 空 tensor、dtype 异常、shape 不兼容、极值 | ≤ 20 | 版本发布 |

### 1.3 测试环境

| 项目 | 配置 |
|------|------|
| 芯片 | Ascend 910B |
| SocVersion | DAV_2201 |
| 服务器型号 | Atlas A2 训练系列 |
| 算子包形式 | registry-invoke (aclnn 接口) |
| 运行模式 | Real NPU / CPU Mock (Golden 比对) |

### 1.4 测试方式

- **C++ 原生测试（默认）**：用例硬编码在 `test_aclnn_add_custom.cpp` 中，支持 Mock/Real 模式切换
- **PyTorch 接入测试（可选）**：通过 `torch/test.py` 调度，`torch.add` 作为 golden 参考

---

## 2. 测试因子分析

### 2.1 参数定义

| 参数 | 类型 | 格式 | 维度范围 | 数据类型 | 输入/输出 |
|------|------|------|---------|---------|----------|
| input1 | aclTensor | ND | 0-8 | float16 / bfloat16 / float32 | 输入 |
| input2 | aclTensor | ND | 0-8 | float16 / bfloat16 / float32 | 输入 |
| output | aclTensor | ND | 0-8 (广播后) | float16 / bfloat16 / float32 | 输出 |

### 2.2 测试因子提取

| 因子类别 | 因子 | 取值范围 | 说明 |
|---------|------|---------|------|
| dtype | input1.dtype | float16, bfloat16, float32 | input1 数据类型 |
| dtype | input2.dtype | float16, bfloat16, float32 | 必须与 input1.dtype 一致 |
| dtype | output.dtype | float16, bfloat16, float32 | 由 input1.dtype 推导 |
| shape | input1.shape | 0-8 维, 参考 §2.3 | 输入1形状 |
| shape | input2.shape | 0-8 维, 参考 §2.3 | 输入2形状 |
| shape | output.shape | broadcast(input1.shape, input2.shape) | 广播后的输出形状 |
| broadcast | 广播方式 | 无广播/标量广播/1维广播/多维广播 | NumPy 广播规则 |
| value | input1.value | 各类 dtype 默认值范围(含NaN/Inf) | 输入数据值 |
| value | input2.value | 各类 dtype 默认值范围(含NaN/Inf) | 输入数据值 |
| dimension | input1.dim | 0-8 | 维度数 |
| dimension | input2.dim | 0-8 | 维度数 |

### 2.3 Shape 选取策略

| 类别 | Shape 取值 | 说明 |
|------|-----------|------|
| 基础 shape | [1], [8], [256], [1024] | 核心功能验证 |
| 中等 shape | [64, 64], [128, 256] | 2D 常规 |
| 高维 shape | [2, 4, 8, 16], [4, 8, 16, 32] | 4D+ 场景 |
| 广播 shape A | [1, 256] + [256, 256] | 1维广播 |
| 广播 shape B | [3, 1, 4] + [1, 5, 4] | 多维广播 |
| 广播 shape C | [] + [2, 3] | 标量广播 |
| 标量 | [] | rank=0 |
| 边界 shape | [0], [0, 3] | 含0元素dim |
| 极大 shape | [1, 1, 1, 1, 1, 1, 1, 1024] | 8维极限 |

### 2.4 约束分析

| 约束 ID | 类型 | 描述 | 来源 |
|---------|------|------|------|
| C-001 | dtype 等值 | input1.dtype == input2.dtype | REQUIREMENTS.md §5.3 |
| C-002 | dtype 推导 | output.dtype = input1.dtype | spec.yaml dtype_rule |
| C-003 | shape 广播 | output.shape = broadcast(input1.shape, input2.shape) | spec.yaml shape_rule |
| C-004 | 维度约束 | rank(input1) ≤ 8, rank(input2) ≤ 8 | REQUIREMENTS.md §4.2 |
| C-005 | 广播规则 | 遵循 NumPy 广播规则 | REQUIREMENTS.md §5.3 |
| C-006 | 空tensor | shape 含 0 的维度视为合法空 tensor | REQUIREMENTS.md §5.3 |

### 2.5 L0/L1/L2 用例生成规则

| 级别 | 覆盖策略 | 因子组合方式 | 用例数上限 |
|------|---------|-------------|-----------|
| L0 | 单因子全覆盖（核心因子）+ 核心路径 | 每种 dtype × 1~2 个基础 shape × 无广播 | ≤ 30 |
| L1 | 两两组合（Pairwise）+ 典型边界 | 核心因子 × 广播方式 × 边界 shape | ≤ 100 |
| L2 | 异常场景单因子 | 每种异常场景 1 条用例 | ≤ 20 |

---

## 3. spec.yaml 测试映射

| spec 字段 | 测试设计用途 | 对应章节 |
|-----------|-------------|---------|
| `dtype_policy.supported_combinations` | dtype 矩阵与组合用例：3种dtype各配相同dtype输入 | §4.1 L0 dtype 覆盖 |
| `outputs[].shape_rule` / `broadcast` | 正常 shape、动态 shape、广播用例 | §4.2 L1 广播用例, §2.3 Shape 选取 |
| `boundary_conditions` (7条) | 边界用例：无广播/标量广播/[1,N]+[M,N]/空Tensor/rank=0/不合法广播 | §4.3 L1 边界用例 |
| `extreme_inputs` (3条) | NaN传播、+inf+-inf→NaN、fp16上溢 | §4.4 L1/L2 极端输入 |
| `math_semantics.reference_oracle` | golden/oracle 对拍来源：torch.add | §1.4 测试方式 |
| `numerical_tolerance.per_dtype` | 精度断言阈值：fp16(1e-3,1e-3), bf16(1e-2,1e-2), fp32(1e-4,1e-4) | §5 精度验收标准 |
| `determinism` | 确定性验证：重复执行结果一致 | §4.5 确定性测试 |
| `math_semantics.invariants` | 交换律、零元恒等验证 | §4.6 不变量测试 |

---

## 4. 测试用例设计

### 4.1 L0：核心门槛用例

**目标**：覆盖核心功能路径，确保各 dtype 基础加法正确

| 维度 | 覆盖项 | 用例数 |
|------|-------|-------|
| dtype | float16, bfloat16, float32 各 3+ 个 shape | 9-12 |
| shape | [1], [8], [256], [1024] | 4 |
| broadcast | 无广播（shape 完全相同） | 全部 |
| 精度 | 每个用例自动比对 golden | 全部 |

**构造方式**：
- input1.shape == input2.shape（无广播）
- 数据值均匀分布在正负范围内
- 每 dtype 至少覆盖 3 个代表性 shape

### 4.2 L1：功能/精度/边界用例

**目标**：广播场景全覆盖 + 边界 shape + 特殊数值

| 覆盖项 | 用例数 | 说明 |
|-------|-------|------|
| 标量广播 ([] + [M,N]) | 3种dtype × 1 | broadcast: scalar + tensor |
| 1维广播 ([1,N] + [M,N]) | 3种dtype × 1 | broadcast: 1-dim |
| 多维广播 ([A,1,C] + [1,B,C]) | 3种dtype × 1 | broadcast: multi-dim |
| 高维广播（不同axis） | 3种dtype × 1 | 高维场景 |
| 空 tensor ([0], [0,3]) | 3种dtype × 1 | boundary: empty tensor |
| rank=0 (标量+标量) | 3种dtype × 1 | boundary: scalar |
| 8维极限 shape | 3种dtype × 1 | boundary: max rank |
| NaN 输入 | 1~2 个dtype | extreme: nan propagation |
| +inf + -inf → NaN | 1~2 个dtype | extreme: inf handling |
| fp16 上溢边界 (60000+60000) | float16 | extreme: overflow |
| 精度判据验证 | 全部 | 逐 dtype 检查 atol/rtol |
| 确定性验证 | 1种dtype × 2次执行 | 重复运行结果一致 |
| 交换律验证 | 1种dtype | input1, input2 交换 |
| 零元恒等验证 | 1种dtype | input2=0 时 output=input1 |

### 4.3 L1：spec boundary_conditions 用例映射

| spec boundary case | 测试用例描述 | shape 组合 |
|-------------------|-------------|-----------|
| shape 完全相同（无广播） | L0 已覆盖 | [2,3] + [2,3] |
| 广播：标量 + tensor | 标量广播 | [] + [2,3] |
| 广播：[1,N] + [M,N] | 1维广播 | [1,4] + [3,4] |
| 空 Tensor | 空tensor加法 | [0,3] + [0,3] |
| rank=0 标量输入 | 标量+标量 | [] + [] |
| 广播不合法 → 报错 | shape不兼容 | [2,3] + [2,4] |

### 4.4 L1：spec extreme_inputs 用例映射

| spec extreme case | 测试用例描述 | 验证方式 |
|------------------|-------------|---------|
| x 含 NaN，输出该位置应为 NaN | input1 注入单个 NaN | 结果对应位置为 NaN |
| +inf + -inf → NaN | input1=+inf, input2=-inf | 结果为 NaN |
| fp16 上溢边界 | input1=60000.0, input2=60000.0, dtype=fp16 | 精度比对 (matches_oracle) |

### 4.5 确定性测试

**策略**：同一组输入（固定 dtype + shape + 随机种子）连续执行 2 次，比对 2 次输出是否 bitwise 一致。

- L1 中包含一条确定性用例
- spec.yaml determinism: bitwise_reproducible: true → 预期为严格一致

### 4.6 不变量测试 (Invariants)

| 不变量 | 验证方式 | 期望结果 |
|--------|---------|---------|
| 交换律 (commutativity) | add_custom(a, b) vs add_custom(b, a) | 结果一致 |
| 零元恒等 (identity_zero) | add_custom(a, 0) vs a | 结果等于 a |

---

## 5. 精度验收标准

### 5.1 容差定义（来源：spec.yaml numerical_tolerance.per_dtype）

| dtype | rtol | atol | metric |
|-------|------|------|--------|
| float16 | 1e-3 | 1e-3 | max_relative |
| bfloat16 | 1e-2 | 1e-2 | max_relative |
| float32 | 1e-4 | 1e-4 | max_relative |

### 5.2 Golden 参考

- **框架**：PyTorch (`torch.add`)
- **可用数据类型**：float16, bfloat16, float32
- **比对方式**：CPU Mock 模式调用 torch.add 作为 golden，NPU Real 模式执行结果与 golden 比对

### 5.3 通过条件

- L0: 100% 通过，所有用例精度在容差范围内
- L1: 100% 通过（异常/错误场景预期行为正确）
- L2: 100% 通过（异常场景正确拒绝或报错）

---

## 6. 测试工程结构

```
operators/add_custom/tests/st/
├── testcases/                  # 最终测试用例（下游直接消费）
│   ├── add_custom_L0_test_cases.csv
│   ├── add_custom_L1_test_cases.csv
│   └── add_custom_L2_test_cases.csv
├── design/                     # 测试设计中间产物
│   ├── 03_参数定义.yaml
│   ├── 04_测试因子.yaml
│   ├── 05_约束定义.yaml
│   ├── 06_求解配置.yaml
│   └── 07_因子值.csv
└── README.md                   # 测试目录说明
```

---

## 7. 风险与缓解

| 风险项 | 影响 | 缓解措施 |
|-------|------|---------|
| bfloat16 精度较低 (atol=1e-2) | 精度误判 | 确认 spec 中 per_dtype 阈值正确；使用 max_relative metric |
| 广播场景多样性高 | 用例数量膨胀 | L1 用 pairwise 策略控制用例数至 ≤100 |
| NaN/Inf 处理在不同精度下行为差异 | 漏测 | extreme_inputs 用例覆盖全部 dtype |
| 空 tensor 边界行为 | 实现差异 | boundary_conditions 明确声明 returns_empty 预期 |
