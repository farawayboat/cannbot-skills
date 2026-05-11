# Add 算子需求文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本 | 2026-05-11 | claude |

## 1. 需求背景

- **需求来源**: Add 算子是深度学习框架中最基础的张量加法算子，用于实现逐元素加法运算。该算子是构建神经网络的基础组件，广泛应用于模型前向传播、反向传播以及各种融合场景中。
- **基线对齐**:
  - [x] 框架 API(如 PyTorch, 版本: 2.0+)
  - [ ] 论文公式(论文标题:)
  - [x] 用户给定公式(公式: y = x1 + x2)

### 模型结构分析(可选)

**适用场景**: 融合算子场景(涉及多个算子组合)
- **模型结构分析**: Add 算子作为基础算子，可与 BiasAdd、LayerNorm 等算子进行融合，形成融合核以提升性能。在 Transformer 架构中，Add 算子常用于残差连接(Residual Connection)和注意力机制(Attention)的输出融合。
- **设计演进趋势**: 随着 AI 芯片算力提升，算子实现从单核向多核并行发展，内存访问优化和指令级并行是主要优化方向。

## 2. 运行环境

- **服务器型号**: Ascend 910 系列
- **芯片号**: Ascend 910A/910B
- **编译宏架构**: DAVINCI_ARCH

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
- **算子名称**: Add
- **数学公式**: y = x1 + x2
- **仓规划**: ascendc-ops

### 4.2 输入输出规格

#### 输入
- x1: [shape], dtype - 第一个输入张量，支持任意 shape
- x2: [shape], dtype - 第二个输入张量，支持与 x1 相同 shape 或可广播的 shape

#### 输出
- y: [shape], dtype - 输出张量，shape 与输入广播后的 shape 一致

### 4.3 数据类型支持
- [x] fp16
- [x] fp32
- [x] bfloat16
- [ ] int8

### 4.4 精度要求
- fp16: 双千分之一
- fp32: 双万分之一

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
| x1 | const aclTensor* | 第一个输入张量 |
| x2 | const aclTensor* | 第二个输入张量 |
| alpha | const aclScalar* | 用于控制 x2 的缩放系数，默认为 1.0 |
| y | aclTensor* | 输出张量 |
| workspaceSize | uint64_t* | 所需的 workspace 大小 |
| executor | aclOpExecutor** | 算子执行器 |

### 5.3 约束与限制
- **类型推导规则**: 输出类型与输入类型保持一致，若输入类型不同，按照数据类型提升规则确定输出类型
- **shape 约束**: 输入 x1 和 x2 的 shape 需要满足广播规则，最终输出 shape 为两者广播后的 shape
- **广播规则**: 遵循 NumPy 广播规则，从右向左对比维度，维度为 1 或缺失的维度可以进行广播
- **边界情况处理**:
  - 空 tensor(0 元素): 返回空 tensor
  - 0-d tensor(标量): 视为标量参与广播
  - 非连续内存张量: 内部自动处理

## 6. 图模式 IR 定义(可选)

- **IR 算子名称**: Add
- **输入输出规格**: 
  - 输入: Tensor[] (支持两个输入)
  - 输出: Tensor
- **属性定义**:
  - alpha: float = 1.0 (可选的缩放因子)
- **动态 shape 支持**: 是

## 7. 性能要求(可选)

- **利用率**: AI Core 利用率 >= 85%
- **带宽**: 内存带宽利用率 >= 70%
- **延迟**: 单次算子执行时间 < 100us (典型场景 1024x1024)
- **性能基线**: 对标 PyTorch CPU 实现，NPU 加速比 >= 10x

## 8. 约束与要求

### 8.1 计算约束
- 计算结果需保证数值精度满足精度要求
- 中间计算结果不溢出(FP16 模式下需注意数值范围)

### 8.2 资源约束(可选)
- **内存使用限制**: workspace 大小不超过 64MB
- **AI Core 数量限制**: 无特殊限制
- **内存对齐要求**: 32 字节对齐
- **其他资源限制**: 无

### 8.2 确定性计算(可选)
**适用场景**: 含 Reduce 操作或矩阵运算时需要考虑
- **默认支持**: 是
- **累加顺序**: Add 为逐元素运算，不存在多元素累加问题
- **数值精度**: 确定性计算不影响精度
- **性能影响**: 无性能影响
- **实现策略**: 直接逐元素计算，无并行累加

### 8.3 特殊约束(可选)
- 输入张量必须为 Ascension NPU 支持的 dtype
- 不支持复数类型(complex64/complex128)
