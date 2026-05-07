# Add 需求文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本 | 2026-05-07 | test-agent |

## 1. 需求背景

- **需求来源**: Add 算子是深度学习中最基础且最常用的算子之一，广泛应用于神经网络中的残差连接、偏置添加、特征融合等场景。作为 Ascend C 算子库的基础算子，需要提供高性能的 Element-wise 加法实现。
- **基线对齐**:
  - [x] 框架 API(如 PyTorch, 版本: 2.x) - torch.add
  - [ ] 论文公式(论文标题:)
  - [ ] 用户给定公式(公式:)

### 模型结构分析(可选)

**适用场景**: 融合算子场景(涉及多个算子组合)

- **模型结构分析**: Add 算子广泛存在于各类深度学习模型中，包括：
  - ResNet 中的残差连接 (Residual Connection)
  - Transformer 中的 Skip Connection
  - BERT/GPT 等模型中的 Feed Forward 残差
  - 各种特征融合场景
- **设计演进趋势**: 随着 AI 芯片的发展，Add 算子的优化方向包括：
  - 向量化加载与存储优化
  - 多核并行计算
  - 内存访问模式优化

## 2. 运行环境

- **服务器型号**: Ascend 910 系列
- **芯片号**: Ascend 910A/910B
- **编译宏架构**: DAV_INSTRUCTION_SET_VERSION_2

## 3. 调用方式

| 调用方式 | 是否支持 |
|---------|---------|
| ACLNN 调用 | [x] |
| torch_npu 单算子 | [x] |
| torch.compile 入图 | [x] |
| GE 图模式-静态 shape | [x] |
| GE 图模式-动态 shape | [x] |

## 4. 算子规格

### 4.1 基本信息

- **算子名称**: Add (Element-wise Add)
- **数学公式**: y = x1 + x2
- **仓规划**: cann-ops/ascendc-ops

### 4.2 输入输出规格

#### 输入

- x1: shape [\*], dtype (fp16/fp32/bfloat16/int32)
- x2: shape [\*], dtype (与 x1 相同或可广播)

#### 输出

- y: shape [广播后的 shape], dtype (与输入 dtype 相同)

### 4.3 数据类型支持

- [x] fp16
- [x] fp32
- [x] bfloat16
- [ ] int8
- [x] int32

### 4.4 精度要求

- fp16: 双千分之一 (相对误差 ≤ 0.1%)
- fp32: 双万分之一 (相对误差 ≤ 0.01%)
- bfloat16: 与 fp32 对齐，保持相同精度标准

## 5. ACLNN API 接口定义

### 5.1 接口声明

```cpp
// GetWorkspaceSize
aclnnStatus aclnnAddGetWorkspaceSize(
    const aclTensor* x1,
    const aclTensor* x2,
    const aclScalar* alpha,
    aclTensor* y,
    uint64_t* workspaceSize,
    aclOpExecutor** executor);

// 执行接口
aclnnStatus aclnnAdd(
    void* workspace,
    uint64_t workspaceSize,
    aclOpExecutor* executor,
    aclrtStream stream);
```

### 5.2 参数说明

| 参数名 | 类型 | 说明 |
|-------|------|------|
| x1 | const aclTensor* | 第一个输入 Tensor |
| x2 | const aclTensor* | 第二个输入 Tensor，支持与 x1 广播 |
| alpha | const aclScalar* | 缩放因子，x2 的乘数，默认为 1.0 |
| y | aclTensor* | 输出 Tensor |
| workspaceSize | uint64_t* | 所需 workspace 大小 |
| executor | aclOpExecutor** | 算子执行器句柄 |
| workspace | void* | workspace 内存指针 |
| stream | aclrtStream | 异步 Stream 句柄 |

### 5.3 约束与限制

#### 类型推导规则

- 输出 dtype 与输入 dtype 保持一致
- 当 x1 和 x2 dtype 不同时，按照 PyTorch 广播规则进行类型提升

#### shape 约束

- 支持任意 shape 的输入
- 支持 NCHW、NHWC、ND 等常见数据格式
- 广播规则遵循 NumPy 广播标准：
  - 从右向左对齐维度
  - 维度相等或其中一个为 1 时可以广播

#### 广播规则

- 例如：x1 shape [4, 1, 3], x2 shape [1, 5, 1] -> output shape [4, 5, 3]
- 标量 (scalar) 可以与任意 shape 广播

#### 边界情况处理

- 空 tensor (shape 包含 0): 返回空 tensor
- 0 元素 tensor: 正常处理，返回 0 元素输出
- NaN/Inf: 正常传播，保持 IEEE 754 语义

## 6. 图模式 IR 定义(可选)

- **IR 算子名称**: Add
- **输入输出规格**:
  - input[0]: Tensor
  - input[1]: Tensor
  - output[0]: Tensor
- **属性定义**:
  - alpha: float (default=1.0)
- **动态 shape 支持**: 是

## 7. 性能要求(可选)

- **利用率**: AI Core 利用率 ≥ 80%
- **带宽**: 内存带宽利用率 ≥ 70%
- **延迟**: 单核 1024x1024 fp32 加法 < 10us
- **性能基线**: 对标 PyTorch on CPU，期望达到 2x 加速

## 8. 约束与要求

### 8.1 计算约束

- 加法结果不能溢出：对于整数类型，需要考虑 INT_MAX 边界
- fp16/fp32 遵循 IEEE 754 标准

### 8.2 资源约束(可选)

- **内存使用限制**: workspace 大小不超过 64MB
- **AI Core 数量限制**: 无特殊限制，支持多核并行
- **内存对齐要求**: 输入输出地址按 64 字节对齐
- **其他资源限制**: 无

### 8.3 确定性计算(可选)

**适用场景**: 含 Reduce 操作或矩阵运算时需要考虑

- **默认支持**: 是
- **累加顺序**: Add 为 Element-wise 操作，不存在多元素累加，无需保证顺序
- **数值精度**: 确定性计算对精度无影响
- **性能影响**: 无影响
- **实现策略**: 直接并行计算，无额外同步开销

### 8.4 特殊约束(可选)

- 当 alpha=0 时，等价于 copy(x1)，应直接返回 x1 而非执行加法
- 支持 in-place 模式：当 y 与 x1 或 x2 内存重叠时，需正确处理

---

*文档状态: 草稿*