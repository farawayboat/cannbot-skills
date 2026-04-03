# SamplePermute 需求分析文档

## 1. 需求背景

### 1.1 需求来源

自定义算子需求。将二维矩阵转置与一系列 Elementwise 操作（clamp、线性缩放、量化到 uint8）融合为单个算子，减少中间 tensor 的 Global Memory 读写，提升端到端性能。

### 1.2 基线对齐

- **用户给定公式**：见第 3 节数学公式定义
- **基线实现**：PyTorch CPU float32 计算结果作为 Golden 参考

### 1.3 典型计算流

```
x [m, n] (bf16/fp32)
    │
    ├─ Transpose ─→ x_t [n, m]
    ├─ Clamp(-1, 1)
    ├─ Linear: x * 0.5 + 0.5
    ├─ Scale: x * 255
    ├─ Round
    └─ Cast to uint8 ─→ y [n, m]
```

**融合收益**：
- 将 Transpose + 5 步 Elementwise + Cast 融合为一个 kernel，避免中间 tensor 多次写回 GM
- 减少 host-device 同步和 kernel launch 开销

---

## 2. 运行环境

| 项目 | 值 |
|------|-----|
| 芯片号 | Ascend910B |
| 编译宏架构 | DAV_2201 |
| 目录标识 | arch32 |

---

## 3. 算子规格

### 3.1 算子名称

SamplePermute（sample_permute）

### 3.2 数学公式

给定输入 x，shape 为 [m, n]，计算过程为：

**Step 1 - 转置**：
$$x_t = x^T$$
即 x_t[j][i] = x[i][j]，输出 shape 为 [n, m]。

**Step 2 - 下界截断**：
$$x_t = \max(x_t, -1)$$

**Step 3 - 上界截断**：
$$x_t = \min(x_t, 1)$$

**Step 4 - 线性缩放到 [0, 1]**：
$$x_t = x_t \times 0.5 + 0.5$$

**Step 5 - 缩放到 [0, 255]**：
$$x_t = x_t \times 255$$

**Step 6 - 四舍五入**：
$$x_t = \text{round}(x_t)$$

**Step 7 - 类型转换**：
$$y = \text{uint8}(x_t)$$

**输出**：
- y：uint8 量化结果，shape 为 [n, m]

### 3.3 输入规格

| 参数 | 类型 | Shape | 说明 |
|------|------|-------|------|
| x | aclTensor | [m, n] | 输入矩阵，2D，kernel 侧合轴后为二维 |

### 3.4 输出规格

| 参数 | 类型 | Shape | 说明 |
|------|------|-------|------|
| y | aclTensor | [n, m] | 量化后的 uint8 输出，shape 为输入转置后的形状 |

### 3.5 支持数据类型

| 输入 dtype | 计算 dtype | 输出 dtype | 说明 |
|-----------|-----------|-----------|------|
| float32 | float32 | uint8 | 全精度输入场景 |
| bfloat16 | float32 | uint8 | 大模型常用，中间用 fp32 防精度损失 |

**说明**：
- 当输入为 bfloat16 时，中间计算（clamp、缩放、round）提升到 float32 以保证精度
- 输出始终为 uint8

### 3.6 精度要求

输出为 uint8（整型），精度标准：

| 输出 dtype | 允许误差 | 说明 |
|-----------|---------|------|
| uint8 | 绝对误差 <= 1 | 允许四舍五入方向不同导致的 +/-1 差异 |

精度基线：以 PyTorch CPU float32 计算结果作为 Golden 参考。

---

## 4. 调用方式

| 调用方式 | 支持 | 说明 |
|---------|------|------|
| ACLNN 调用 | 是 | 默认支持 |
| torch_npu 单算子 | 否 | 不在本期范围 |
| torch.compile 入图 | 否 | 不在本期范围 |

---

## 5. ACLNN API 接口定义

### 5.1 接口名称

`aclnnSamplePermuteCustom`

### 5.2 第一段：GetWorkspaceSize

```cpp
aclnnStatus aclnnSamplePermuteCustomGetWorkspaceSize(
    const aclTensor *x,           // 输入：源矩阵
    const aclTensor *y,           // 输出：量化结果
    uint64_t *workspaceSize,      // 输出：workspace 大小
    aclOpExecutor **executor);    // 输出：执行器
```

### 5.3 第二段：Execute

```cpp
aclnnStatus aclnnSamplePermuteCustom(
    void *workspace,
    uint64_t workspaceSize,
    aclOpExecutor *executor,
    aclrtStream stream);
```

### 5.4 参数约束

| 约束项 | 说明 |
|-------|------|
| x 维度 | x 必须为 2D tensor，shape 为 [m, n] |
| x dtype | 支持 float32、bfloat16 |
| y shape | y.shape == [n, m]，即输入转置后的 shape |
| y dtype | y.dtype == uint8 |
| 输入值范围 | 无严格限制，算子内部做 clamp(-1, 1) |

### 5.5 边界情况处理

| 边界情况 | 处理方式 |
|---------|---------|
| 空 tensor（元素数为 0） | 直接返回，不执行计算 |
| m = 1 或 n = 1 | 正常计算，退化为向量转置（即 copy） |
| 输入值全部在 [-1, 1] 内 | clamp 不改变值，正常计算 |
| 输入值全部超出 [-1, 1] | clamp 后全为 -1 或 1，最终输出为 0 或 255 |

---

## 6. 约束与要求

### 6.1 计算约束

| 约束 | 说明 |
|------|------|
| 中间精度提升 | bfloat16 输入必须提升到 float32 计算中间结果 |
| 对齐要求 | 32 字节对齐 |
| 转置实现 | 需要处理二维矩阵转置的非连续访存模式 |

### 6.2 资源约束

| 约束 | 说明 |
|------|------|
| AI Core 数量 | 使用 GetBlockDim() 动态获取，禁止写死核数 |
| UB 容量 | 192 KB（Ascend910B） |

---

## 7. 可行性评估

### 7.1 算子分类

**Elementwise + Transpose 类**（非归约算子）

计算流水线：
1. Transpose（二维矩阵转置）
2. Elementwise Clamp（截断到 [-1, 1]）
3. Elementwise Linear（x * 0.5 + 0.5）
4. Elementwise Scale（x * 255）
5. Elementwise Round（四舍五入）
6. Cast（float32 -> uint8）

### 7.2 难度评估

| 评估维度 | 结论 |
|---------|------|
| 推荐级别 | Level 3 - 含转置的 Elementwise 流水线 |
| 理由 | 包含二维转置（非连续访存）+ 多步 Elementwise + 类型转换 |
| 预计开发周期 | 3-5 天 |

### 7.3 技术风险

| 风险项 | 风险等级 | 说明 | 缓解措施 |
|--------|---------|------|---------|
| 转置访存效率 | 中 | 二维转置导致非连续内存访问，可能影响搬运效率 | 分 tile 处理，利用 UB 做局部转置 |
| UB 内存占用 | 低 | 需存放输入 tile + 转置 tile + 中间结果 | 合理划分 tile 大小 |
| bf16 精度 | 低 | bfloat16 精度有限 | 中间计算提升到 fp32 |
| round 行为 | 低 | 舍入模式需与 PyTorch 一致（round half to even） | 使用 Round API 确保一致性，允许 +/-1 误差 |

### 7.4 API 兼容性

以下 API 在 Ascend910B (DAV_2201) 上需确认可用：
- DataCopy（GM <-> UB 数据搬运）
- Mins、Maxs（逐元素 clamp）
- Muls、Adds（逐元素线性变换）
- Cast（精度转换 bf16 <-> fp32，fp32 -> uint8）
- Round（四舍五入）
- Transpose（二维转置，或手动实现）

---

## 8. 需求追溯矩阵

| 需求编号 | 需求描述 | 验收标准 |
|---------|---------|---------|
| REQ-01 | 支持二维矩阵转置 + Elementwise 量化融合计算 | 数学公式验证通过 |
| REQ-02 | 支持 float32 输入数据类型 | float32 输入，uint8 输出误差 <= 1 |
| REQ-03 | 支持 bfloat16 输入数据类型 | bfloat16 输入，uint8 输出误差 <= 1 |
| REQ-04 | 输出为 uint8 类型 | 输出值在 [0, 255] 范围内 |
| REQ-05 | ACLNN 接口可用 | aclnnSamplePermuteCustom 接口调用成功 |
| REQ-06 | 在 Ascend910B 上运行 | NPU 上编译、运行、精度均通过 |
