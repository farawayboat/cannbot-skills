# AddRmsNorm 需求分析文档

## 1. 需求背景

### 1.1 需求来源

融合算子需求，来源于 Transformer 模型推理/训练场景中的性能优化。在 Transformer Block 中，残差连接（Add）和 RMS Normalization 通常紧邻出现，将两者融合为单个算子可以减少一次 Global Memory 读写，降低带宽压力并提升端到端性能。

### 1.2 基线对齐

- **框架 API**：对标 PyTorch 中 `torch.nn.RMSNorm` + 残差加法的组合语义
- **用户给定公式**：见第 3 节数学公式定义

### 1.3 模型结构分析

**适用场景**：Transformer Block 中的 Pre-RMSNorm 残差结构（LLaMA、Qwen 等大语言模型）

典型计算流：
```
x1 (前一层输出) ──┐
                   ├─ Add ─→ x (残差和) ─→ RmsNorm ─→ y (归一化结果)
x2 (残差输入)   ──┘                │
                                    └─→ x (残差和，传递到下一层残差连接)
```

**融合收益**：
- 减少一次 x 的 GM 写+读（Add 结果直接在 UB 中供 RmsNorm 使用）
- 两个输出 y 和 x 可以在同一趟流水中完成写回

### 1.4 设计演进趋势

- 当前：Add + RmsNorm 二合一融合
- 未来可能扩展：Add + RmsNorm + Quant 三合一融合（量化推理场景）

---

## 2. 运行环境

| 项目 | 值 |
|------|-----|
| 服务器型号 | Atlas A2 训练/推理系列 |
| 芯片号 | Ascend910B (910B3) |
| 编译宏架构 | DAV_2201 |
| 目录标识 | arch32 |
| CANN 版本 | 9.0.0 |

---

## 3. 算子规格

### 3.1 算子名称

AddRmsNorm（add_rms_norm）

### 3.2 数学公式

给定输入 x1、x2（残差连接的两个分支）、gamma（缩放权重）、epsilon（防除零常数），计算过程为：

**Step 1 - 残差连接**：
$$x = x_1 + x_2$$

**Step 2 - RMS 计算**：
$$\text{rms} = \sqrt{\frac{1}{H} \sum_{i=1}^{H} x_i^2 + \varepsilon}$$

其中 H 为最后一个维度（hidden_size）的长度。

**Step 3 - 归一化 + 缩放**：
$$y = \frac{x}{\text{rms}} \cdot \gamma$$

**输出**：
- y：归一化结果，shape 与 x 相同
- x：残差和（x1 + x2），用于后续层的残差连接

### 3.3 输入规格

| 参数 | 类型 | Shape | 说明 |
|------|------|-------|------|
| x1 | aclTensor | [batch, seq_len, hidden_size] 或 [N, hidden_size] | 前一层输出（支持 2D/3D） |
| x2 | aclTensor | 与 x1 相同 | 残差输入，shape 必须与 x1 一致 |
| gamma | aclTensor | [hidden_size] | RmsNorm 缩放权重（1D） |
| epsilon | float | 标量 | 防除零常数，典型值 1e-5 或 1e-6 |

### 3.4 输出规格

| 参数 | 类型 | Shape | 说明 |
|------|------|-------|------|
| y | aclTensor | 与 x1 相同 | 归一化输出 |
| x | aclTensor | 与 x1 相同 | 残差和（x1 + x2） |

### 3.5 支持数据类型

| 输入 dtype | 计算 dtype | 输出 dtype | 说明 |
|-----------|-----------|-----------|------|
| float16 | float32 | float16 | 主要场景，中间用 fp32 防精度损失 |
| bfloat16 | float32 | bfloat16 | 大模型常用 |
| float32 | float32 | float32 | 全精度场景 |

**说明**：
- x1、x2 的 dtype 必须一致
- gamma 的 dtype 与 x1 一致
- y、x 的 dtype 与 x1 一致
- 当输入为 float16/bfloat16 时，中间计算（求平方、求均值、开方）提升到 float32 以保证精度

### 3.6 精度要求

依据 Ascend C 算子精度标准：

| 输出 dtype | atol | rtol |
|-----------|------|------|
| float16 | 0.001 | 0.001 |
| bfloat16 | 0.001 | 0.001 |
| float32 | 0.0001 | 0.0001 |

精度基线：以 PyTorch CPU float32 计算结果作为 Golden 参考。

---

## 4. 调用方式

| 调用方式 | 支持 | 说明 |
|---------|------|------|
| ACLNN 调用 | 是 | 默认支持 |
| torch_npu 单算子 | 否 | 不在本期范围 |
| torch.compile 入图 | 否 | 不在本期范围 |
| GE 图模式-静态 shape | 否 | 不在本期范围 |
| GE 图模式-动态 shape | 否 | 不在本期范围 |

---

## 5. ACLNN API 接口定义

### 5.1 接口名称

`aclnnAddRmsNorm`

### 5.2 第一段：GetWorkspaceSize

```cpp
aclnnStatus aclnnAddRmsNormGetWorkspaceSize(
    const aclTensor *x1,          // 输入：前一层输出
    const aclTensor *x2,          // 输入：残差输入
    const aclTensor *gamma,       // 输入：RmsNorm 缩放权重
    float epsilon,                // 属性：防除零常数
    aclTensor *y,                 // 输出：归一化结果
    aclTensor *x,                 // 输出：残差和
    uint64_t *workspaceSize,      // 输出：workspace 大小
    aclOpExecutor **executor);    // 输出：执行器
```

### 5.3 第二段：Execute

```cpp
aclnnStatus aclnnAddRmsNorm(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);
```

### 5.4 参数约束

| 约束项 | 说明 |
|-------|------|
| x1、x2 shape 一致 | x1.shape == x2.shape，不支持广播 |
| x1、x2 dtype 一致 | x1.dtype == x2.dtype |
| gamma shape | gamma.shape == [x1.shape[-1]]，即 hidden_size |
| gamma dtype | gamma.dtype == x1.dtype |
| y shape/dtype | y.shape == x1.shape, y.dtype == x1.dtype |
| x shape/dtype | x.shape == x1.shape, x.dtype == x1.dtype |
| epsilon 范围 | epsilon > 0，典型值 1e-5 ~ 1e-6 |
| 输入维度 | x1/x2 至少为 1D，最后一维为 hidden_size |
| 支持 dtype | float16, bfloat16, float32 |

### 5.5 边界情况处理

| 边界情况 | 处理方式 |
|---------|---------|
| 空 tensor（元素数为 0） | 直接返回，不执行计算 |
| hidden_size = 1 | 正常计算，rms = sqrt(x^2 + eps) |
| 大 hidden_size（> 8192） | 需要 UB 内分 chunk 处理 |

---

## 6. 约束与要求

### 6.1 计算约束

| 约束 | 说明 |
|------|------|
| 中间精度提升 | float16/bfloat16 输入必须提升到 float32 计算中间结果 |
| Reduce 确定性 | 求均值为 Reduce 操作，需保证累加顺序一致，确保确定性计算 |
| 对齐要求 | 32 字节对齐 |

### 6.2 资源约束

| 约束 | 说明 |
|------|------|
| AI Core 数量 | 使用 GetBlockDim() 动态获取，禁止写死核数 |
| UB 容量 | 192 KB（Ascend910B） |

### 6.3 确定性计算

本算子包含 Reduce 操作（对 hidden_size 维度求平方均值），默认支持确定性计算。要求：
- 相同输入必须产生完全相同的输出
- 多核并行时，每个核内的 Reduce 累加顺序必须保持一致

---

## 7. 可行性评估

### 7.1 算子分类

**Reduction 归约类**（融合算子：Elementwise + Reduction + Elementwise）

计算流水线：
1. Elementwise Add（x1 + x2）
2. Reduction（对 hidden_size 维度求平方均值）
3. Elementwise（除以 rms 并乘以 gamma）

### 7.2 难度评估

| 评估维度 | 结论 |
|---------|------|
| 推荐级别 | Level 4 - 复杂计算流水线 |
| 理由 | 融合算子，含 Reduce 操作 + 多输出 + 中间精度提升 |
| 预计开发周期 | 5-8 天 |

### 7.3 技术风险

| 风险项 | 风险等级 | 说明 | 缓解措施 |
|--------|---------|------|---------|
| UB 内存不足 | 中 | 需同时存放 x1、x2、x、gamma、y 及中间结果 | 分 chunk 处理 hidden_size 维度 |
| float16 精度损失 | 低 | Reduce 操作中 fp16 累加可能溢出 | 中间计算提升到 fp32 |
| 多输出写回 | 低 | 需要写回 y 和 x 两个输出 | 合理规划 Buffer，双输出队列 |

### 7.4 API 兼容性

经确认，以下 API 在 Ascend910B (DAV_2201) 上均可用：
- DataCopy（GM <-> UB 数据搬运）
- Add、Mul、Div（逐元素计算）
- Cast（精度转换 fp16/bf16 <-> fp32）
- ReduceSum（归约求和）
- Sqrt、Reciprocal（开方、求倒数）

---

## 8. 需求追溯矩阵

| 需求编号 | 需求描述 | 验收标准 |
|---------|---------|---------|
| REQ-01 | 支持 Add + RmsNorm 融合计算 | 数学公式验证通过 |
| REQ-02 | 支持 float16 数据类型 | float16 精度达标（atol=0.001, rtol=0.001） |
| REQ-03 | 支持 bfloat16 数据类型 | bfloat16 精度达标（atol=0.001, rtol=0.001） |
| REQ-04 | 支持 float32 数据类型 | float32 精度达标（atol=0.0001, rtol=0.0001） |
| REQ-05 | 双输出（y 和 x） | 两个输出均正确 |
| REQ-06 | ACLNN 接口可用 | aclnnAddRmsNorm 接口调用成功 |
| REQ-07 | 确定性计算 | 相同输入多次执行结果一致 |
| REQ-08 | 在 Ascend910B 上运行 | NPU 上编译、运行、精度均通过 |
