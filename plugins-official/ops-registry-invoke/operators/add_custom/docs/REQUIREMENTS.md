# AddCustom 需求文档

## 修订记录

| 版本 | 修订内容 | 修订时间 | 修订人(gitId) |
|-----|---------|---------|-------|
| v1.0 | 初始版本 | 2026-05-28 | architect |

## 1. 需求背景

- **需求来源**: 生成一个 AddCustom 算子，适配 Ascend 910B 芯片架构
- **基线对齐**:
  - [x] 框架 API(PyTorch, torch.add)
  - [ ] 论文公式
  - [ ] 用户给定公式

### 算子扩展场景

**适用场景**: 基于已有算子扩展（提供自定义 add 实现）
- **源算子信息**: 标准 add 算子
- **扩展内容**: 自定义实现，适配 Ascend 910B
- **扩展原因**: 提供规范化算子工程模板和开发流程验证

## 2. 运行环境

- **服务器型号**: Atlas A2 训练系列
- **芯片号**: Ascend910B
- **编译宏架构**: DAV_2201

## 3. 调用方式

| 调用方式 | 是否支持 |
|---------|---------|
| ACLNN 调用 | ✅ |
| torch_npu 单算子 | ❌ |
| torch.compile 入图 | ❌ |
| GE 图模式-静态 shape | ✅ |
| GE 图模式-动态 shape | ❌ |

## 4. 算子规格

### 4.1 基本信息
- **算子名称**: add_custom
- **数学公式**: output = input1 + input2 (element-wise add, with broadcast)
- **仓规划**: operators/add_custom

### 4.2 输入输出规格

#### 输入
- input1: [0-8维], float16 / bfloat16 / float32
- input2: [0-8维], float16 / bfloat16 / float32

#### 输出
- output: [0-8维, broadcast结果], float16 / bfloat16 / float32（与输入同dtype）

### 4.3 数据类型支持
- [x] float16
- [x] float32
- [x] bfloat16

### 4.4 精度要求
- float16: atol=1e-3, rtol=1e-3
- bfloat16: atol=1e-2, rtol=1e-2
- float32: atol=1e-4, rtol=1e-4

## 5. ACLNN API 接口定义

### 5.1 接口声明
```cpp
// GetWorkspaceSize
aclnnStatus aclnnAddCustomGetWorkspaceSize(
    const aclTensor* input1, const aclTensor* input2,
    aclTensor* output,
    uint64_t* workspaceSize, aclOpExecutor** executor);

// 执行接口
aclnnStatus aclnnAddCustom(
    void* workspace, uint64_t workspaceSize,
    aclOpExecutor* executor, aclrtStream stream);
```

### 5.2 参数说明
| 参数名 | 类型 | 说明 |
|-------|------|------|
| input1 | const aclTensor* | 第一个输入张量 |
| input2 | const aclTensor* | 第二个输入张量 |
| output | aclTensor* | 输出张量 |

### 5.3 约束与限制
- 类型推导规则: 输出 dtype 与输入 dtype 相同，两输入 dtype 必须一致
- shape 约束: 0-8维，支持 broadcast
- 广播规则: 遵循 numpy 广播规则
- 边界情况处理: 空 tensor 支持（shape 含 0 维度）

## 6. 图模式 IR 定义

- **IR 算子名称**: AddCustom
- **输入输出规格**: input1(float16/bf16/fp32), input2(float16/bf16/fp32) → output
- **属性定义**: 无
- **动态 shape 支持**: 否

## 7. 性能要求

- **利用率**: 无特殊要求
- **带宽**: 无特殊要求
- **延迟**: 无特殊要求
- **性能基线**: 无特殊要求

## 8. 约束与要求

### 8.1 计算约束
- 无特殊计算约束

### 8.2 资源约束
- 无特殊资源约束

### 8.3 确定性计算
- **默认支持**: 是
- **累加顺序**: 不需要保证（element-wise 操作无累加依赖）
- **实现策略**: 并行计算直接输出

### 8.4 特殊约束
- 无
