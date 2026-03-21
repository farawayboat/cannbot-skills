# ReduceNansum 需求文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本 | 2026-03-18 | CANNBot |

## 1. 需求背景

- **需求来源**: 在深度学习训练和推理场景中，输入数据可能含有 NaN 值（如梯度爆炸后的残留、缺失值填充等），需要一种能够安全求和的归约算子，忽略 NaN 而不将整个输出也变成 NaN。
- **基线对齐**:
  - [x] 框架 API（PyTorch `torch.nansum`，语义等价于 `numpy.nansum`）
  - [ ] 论文公式
  - [ ] 用户给定公式

**语义说明**：
- 对输入张量中所有非 NaN 元素沿指定轴进行求和
- NaN 值被视为 0，不参与累加
- 等价于先将 NaN 替换为 0，再执行标准 ReduceSum

### 模型结构分析

不适用（单算子场景）。

---

## 2. 运行环境

- **服务器型号**: Atlas 800 训练系列 / Atlas A2 训练系列
- **芯片号**: Ascend910B（具体子型号：910B3，NPU 编号：4）
- **编译宏架构**: DAV_2201（__NPU_ARCH__ = 2201，对应 arch32 目录）
- **CANN 版本**: 9.0.0

---

## 3. 调用方式

| 调用方式 | 是否支持 |
|---------|---------|
| ACLNN 调用 | ✅ |
| torch_npu 单算子 | ❌ |
| torch.compile 入图 | ❌ |
| GE 图模式-静态 shape | ❌ |
| GE 图模式-动态 shape | ❌ |

---

## 4. 算子规格

### 4.1 基本信息

- **算子名称**: ReduceNansum
- **ACLNN 接口名**: aclnnReduceNansum
- **仓规划**: ops-math（自定义算子包 customize-nn）

**数学公式**：

设输入张量为 $x \in \mathbb{R}^{d_0 \times d_1 \times \cdots \times d_{n-1}}$，归约轴为 $axis$，则：

$$y[\ldots, :, \ldots] = \sum_{i \in \text{axis}} \tilde{x}[\ldots, i, \ldots]$$

其中 $\tilde{x}$ 为将 $x$ 中所有 NaN 替换为 0 后的张量：

$$\tilde{x}[i] = \begin{cases} 0 & \text{if } x[i] = \text{NaN} \\ x[i] & \text{otherwise} \end{cases}$$

**等价实现**（用于参考和精度对比）：

```python
# numpy.nansum 语义
import numpy as np
y = np.nansum(x, axis=axis, keepdims=keepdims)

# 等价于
x_masked = np.where(np.isnan(x), 0.0, x)
y = np.sum(x_masked, axis=axis, keepdims=keepdims)
```

### 4.2 输入输出规格

#### 输入

| 参数名 | 类型 | Shape | 说明 |
|-------|------|-------|------|
| x | const aclTensor* | $(d_0, d_1, \ldots, d_{n-1})$，最高支持 8 维 | 输入张量，可含 NaN 值 |
| dim | const aclIntArray* | 可为空（None）或指定若干轴 | 归约轴列表；为空时对全部元素归约 |
| keepdim | bool | - | 是否保留归约后的维度（用 1 填充） |
| dtype | aclDataType | - | 输出数据类型，可为 ACL_NONE（与输入相同） |

#### 输出

| 参数名 | 类型 | Shape | 说明 |
|-------|------|-------|------|
| out | aclTensor* | 由 `dim` 和 `keepdim` 决定 | 归约结果 |

**输出 shape 规则**：
- `keepdim=false`：去掉归约轴，其余维度保留
- `keepdim=true`：归约轴替换为 1，其余维度保留
- `dim=None`（全量归约）：`keepdim=false` 时输出为 scalar；`keepdim=true` 时输出 shape 为 $(1, 1, \ldots, 1)$（与输入同维数）

**示例**：

| 输入 shape | dim | keepdim | 输出 shape |
|-----------|-----|---------|-----------|
| (3, 4, 5) | [1] | false | (3, 5) |
| (3, 4, 5) | [1] | true | (3, 1, 5) |
| (3, 4, 5) | [0, 2] | false | (4,) |
| (3, 4, 5) | None | false | () scalar |
| (3, 4, 5) | None | true | (1, 1, 1) |

### 4.3 数据类型支持

| 输入 dtype | 输出 dtype（dtype 参数为 ACL_NONE 时） | 备注 |
|-----------|--------------------------------------|------|
| float16 (fp16) | float16 | 中间计算提升为 float32，结果转回 fp16 |
| float32 (fp32) | float32 | 直接 fp32 计算 |
| bfloat16 (bf16) | bfloat16 | 中间计算提升为 float32，结果转回 bf16 |

- [x] fp16
- [x] fp32
- [x] bfloat16
- [ ] int8

**不支持整型输入**（当前版本）。

### 4.4 精度要求

精度对比基准：CPU float32 参考实现（`numpy.nansum`）。

| 输入 dtype | atol | rtol | 说明 |
|-----------|------|------|------|
| float32 | 1e-4 | 1e-4 | 双万分之一 |
| float16 | 1e-3 | 1e-3 | 双千分之一 |
| bfloat16 | 1e-2 | 1e-2 | bf16 精度较低，放宽容忍度 |

> **说明**：对于含有 NaN 的位置，标准验证方法是先将参考结果和 NPU 结果中对应 NaN 置 0 后再计算误差，输出中不应出现 NaN。

---

## 5. ACLNN API 接口定义

### 5.1 接口声明

```cpp
// 第一段：计算 workspace 大小
aclnnStatus aclnnReduceNansumGetWorkspaceSize(
    const aclTensor* self,
    const aclIntArray* dim,
    bool keepdim,
    aclDataType dtype,
    aclTensor* out,
    uint64_t* workspaceSize,
    aclOpExecutor** executor);

// 第二段：执行计算
aclnnStatus aclnnReduceNansum(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream);
```

### 5.2 参数说明

| 参数名 | 类型 | 方向 | 说明 |
|-------|------|------|------|
| self | const aclTensor* | 输入 | 待归约的输入张量，可含 NaN |
| dim | const aclIntArray* | 输入 | 归约轴列表；传 nullptr 或空数组表示对全部元素归约 |
| keepdim | bool | 输入 | 是否保留归约后的维度 |
| dtype | aclDataType | 输入 | 指定输出数据类型；ACL_NONE 表示与输入相同 |
| out | aclTensor* | 输出 | 预分配的输出 tensor，shape 和 dtype 须与上述规则一致 |
| workspaceSize | uint64_t* | 输出 | 所需 workspace 字节数 |
| executor | aclOpExecutor** | 输出 | 算子执行器句柄 |
| workspace | void* | 输入 | 已分配的 workspace 内存（可为 nullptr，当 workspaceSize=0 时） |
| stream | aclrtStream | 输入 | 执行流 |

### 5.3 约束与限制

**类型推导规则**：
- 当 `dtype=ACL_NONE` 时，输出 dtype 与输入 `self` 的 dtype 相同
- 当 `dtype` 指定时，输出 dtype 以指定值为准（须为支持的类型）

**shape 约束**：
- 输入张量维度：1 ~ 8 维
- `dim` 中的轴值范围：$[-n, n-1]$（支持负数索引，$n$ 为输入维度数）
- `dim` 中不允许有重复轴
- 输出 tensor 的 shape 必须与 `keepdim` 和 `dim` 推导的结果一致

**广播规则**：不适用（ReduceNansum 为归约算子，无广播语义）

**边界情况处理**：
- 输入中无 NaN：等价于标准 ReduceSum，结果与 `aclnnReduceSum` 一致
- 输入中全为 NaN：归约结果为 0（而非 NaN），此为 nansum 的核心语义
- 输入为空 tensor（某维度为 0）：输出为 0（与 numpy.nansum 保持一致）
- `dim=None`（全量归约）：等价于所有轴依次归约，输出为标量

---

## 6. 图模式 IR 定义（可选）

本版本不支持图模式，跳过。

---

## 7. 性能要求（可选）

本版本无明确性能指标要求，以精度正确为首要目标。后续版本可参考：
- AI Core 利用率 > 60%（归约算子受带宽限制）
- 带宽利用率 > 50%

---

## 8. 约束与要求

### 8.1 计算约束

- NaN 检测与掩码（IsNaN 或 IsFinite）需在 UB 上完成，不能依赖特殊硬件 NaN 传播行为
- 中间累加在 float32 精度下进行，避免 fp16/bf16 累加溢出或精度损失
- 归约轴为最后一维（A0=1，AR 模板）时，使用 `AscendC::ReduceSum<T>` 简化形式
- 归约轴不为最后一维（A0>1，ARA 模板）时，使用 `AscendC::ReduceSum<T, Pattern::RA>` Pattern 接口

### 8.2 资源约束

- workspace 大小：不超过 16 MB（视实际 Tiling 分块需求确定）
- AI Core 数量：动态获取，使用 `GetBlockDim()` 而非写死核数
- 内存对齐：UB 上 buffer 需 32 字节对齐；非对齐数据通过 `DataCopyPad` 处理

### 8.3 确定性计算

**适用场景**：含 ReduceSum 操作（本算子核心操作）

- **默认支持**：是
- **累加顺序**：同一核内按 Tiling 顺序串行累加，多核间通过 atomic add（或分核后 host 端合并）保证确定性
- **数值精度**：确定性计算要求固定累加顺序，可能影响极端场景下的精度（在容忍度范围内）
- **性能影响**：轻微（确定性计算不引入额外 kernel launch）
- **实现策略**：每核独立处理不重叠的数据分片，无需跨核同步累加

### 8.4 特殊约束

- 禁止使用废弃宏 `BEGIN_TILING_DATA_DEF`，TilingData 使用标准 C++ struct
- 禁止使用废弃宏 `TILING_KEY_IS`，TilingKey 分支使用模板编程 + `if constexpr`
- 禁止写死核数，使用 `GetBlockDim()` 动态获取
- 禁止使用 `WholeReduce*`、`BlockReduce*`、`PairReduce*`、`RepeatReduce*` 等废弃 Reduce API

---

## 9. 可行性评估

### 9.1 关键技术点

| 技术点 | 方案 | 风险 | 解决思路 |
|-------|------|------|---------|
| NaN 检测 | 使用 `IsNan` API（若可用）或逐元素比较 `x != x`（NaN 的自比较特性）| 低 | 先验证 IsNan API 在 Ascend910B 上的可用性 |
| NaN 替换为 0 | 使用 `Select` 或 `Muls` + mask | 低 | `Select(out, mask, src, 0)` 将 NaN 位置清零 |
| 任意轴归约 | 3D 抽象 (A1, R, A0)，分 AR / ARA 两个模板 | 中 | 参考 ascendc-operator-kernel-design reduction 设计模式 |
| fp16/bf16 精度 | 中间计算提升为 float32（Cast → ReduceSum → Cast） | 低 | 参考 api-precision.md 混合精度模式 |
| dim=None 全量归约 | 转化为对所有轴的 AR 归约，或 flatten 后单轴归约 | 低 | 在 Tiling 阶段将 dim=None 等价为 dim=[0,1,...,n-1] |
| keepdim 输出 shape | 在 Tiling / Host 侧计算输出 shape 并填充 | 低 | 标准归约 shape 推导逻辑 |
| 多 dtype | 模板编程，`if constexpr` 按 dtype 分支 | 低 | 参考 ascendc-custom-op-enhance advanced-guide |

### 9.2 风险分析

| 风险 | 概率 | 影响 | 缓解措施 |
|-----|------|------|---------|
| IsNan API 在目标芯片不可用 | 低 | 中 | 使用 `x != x` 逻辑替代，或通过 `IsFinite` 取反 |
| ARA 模板（非最后轴归约）精度达标困难 | 中 | 高 | 强制中间计算使用 fp32，充分测试 bf16 路径 |
| 全量归约（dim=None）时 UB 容量不足 | 中 | 中 | 分多次 tile 处理，在 Tiling 中计算最大安全 tile 大小 |
| bfloat16 精度容忍度较宽（1e-2） | 低 | 低 | 已在精度要求中放宽，与框架实现对齐 |

### 9.3 复杂度评估

- **开发难度**：Level 2（归约类算子，多 dtype，支持任意轴）
- **预估开发周期**：3 天（含 UT + ST 测试）
- **参考算子**：ReduceSum（标准归约），可复用 Tiling 框架和测试结构

### 9.4 依赖分析

| 依赖项 | 类型 | 说明 |
|-------|------|------|
| `AscendC::ReduceSum` | Ascend C API | 核心归约操作 |
| `AscendC::IsNan` 或逻辑等价 | Ascend C API | NaN 检测 |
| `AscendC::Select` | Ascend C API | NaN 位置清零（conditional select） |
| `AscendC::Cast` | Ascend C API | fp16/bf16 ↔ fp32 类型转换 |
| `AscendC::DataCopyPad` | Ascend C API | 非对齐数据搬运 |

**不依赖其他自定义算子**，所有依赖均为 Ascend C 标准库 API。

---

## 10. 开放问题（待确认）

| 编号 | 问题 | 优先级 | 决策影响 |
|-----|------|-------|---------|
| Q1 | `dim` 参数是否支持多轴同时归约（如 dim=[0,2]）？ | 高 | 影响 Tiling 设计复杂度 |
| Q2 | 是否需要支持 `dtype` 参数指定输出类型（如 fp16 输入 → fp32 输出）？ | 中 | 影响接口定义和类型推导逻辑 |
| Q3 | 全量归约时（dim=None）是否需要返回 0 维 scalar tensor，还是 1 元素 1 维 tensor？ | 中 | 影响输出 shape 推导 |

> **说明**：以上问题在本次需求分析中按最通用方案进行预设，具体确认后更新设计文档。
